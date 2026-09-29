"""Bounded Paddle Billing adapter. No network call occurs at import or in mock mode.

Contracts: developer.paddle.com/webhooks/about/signature-verification/,
api-reference/prices/get-price/, api-reference/transactions/create-transaction/.
"""

import hashlib
import hmac
import json
import re
import time
from typing import Literal
from urllib.parse import parse_qs, urlsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.billing.schemas import PaddleEvent


class BillingUnavailable(RuntimeError):
    pass


class UnknownPaymentOutcome(RuntimeError):
    """A write may have reached Paddle. Only provider reconciliation permits retry."""


class ProviderModel(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)


class Cycle(ProviderModel):
    interval: Literal["month"]
    frequency: Literal[1]


class PriceMoney(ProviderModel):
    amount: Literal["4900"]
    currency_code: Literal["USD"]


class CatalogPrice(ProviderModel):
    id: str = Field(pattern=r"^pri_[a-z0-9]{26}$")
    status: Literal["active"]
    type: Literal["standard"]
    billing_cycle: Cycle
    unit_price: PriceMoney
    trial_period: None
    unit_price_overrides: list = Field(max_length=0)


def verify_signature(
    raw: bytes, signature: str | None, secret: str, *, now: float | None = None
) -> PaddleEvent:
    """Verify the exact bytes before decoding; five-second, future-safe replay window."""
    if not signature or len(signature) > 1024 or len(raw) > 262144 or len(secret) < 20:
        raise ValueError("Invalid webhook signature")
    parts = signature.split(";")
    stamps = [part[3:] for part in parts if part.startswith("ts=")]
    hashes = [part[3:] for part in parts if part.startswith("h1=")]
    if (
        len(stamps) != 1
        or not re.fullmatch(r"[0-9]{1,12}", stamps[0])
        or not hashes
        or any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in hashes)
    ):
        raise ValueError("Invalid webhook signature")
    timestamp = int(stamps[0])
    if abs((time.time() if now is None else now) - timestamp) > 5:
        raise ValueError("Expired webhook signature")
    expected = hmac.new(
        secret.encode(), stamps[0].encode() + b":" + raw, hashlib.sha256
    ).hexdigest()
    if not any(hmac.compare_digest(value, expected) for value in hashes):
        raise ValueError("Invalid webhook signature")
    event = PaddleEvent.model_validate_json(raw)
    if event.occurred_at.utcoffset() is None:
        raise ValueError("Provider event timestamp must include a timezone")
    return event


class PaddleAdapter:
    def __init__(
        self,
        *,
        enabled: bool,
        environment: Literal["sandbox", "live"],
        api_key: SecretStr | None,
        price_id: str | None,
        checkout_origin: str,
        transport: httpx.BaseTransport | None = None,
    ):
        self.enabled = enabled
        self.environment = environment
        self.api_key = api_key
        self.price_id = price_id
        self.checkout_origin = checkout_origin
        self.transport = transport

    def _ready(self):
        if (
            not self.enabled
            or self.environment not in {"sandbox", "live"}
            or not self.api_key
            or not self.api_key.get_secret_value()
            or not self.price_id
            or not re.fullmatch(r"pri_[a-z0-9]{26}", self.price_id)
        ):
            raise BillingUnavailable("Checkout requires verified Paddle configuration")
        key = self.api_key.get_secret_value()
        if not key.startswith(f"pdl_{'sdbx' if self.environment == 'sandbox' else 'live'}_apikey_"):
            raise BillingUnavailable("Paddle key does not match configured environment")
        origin = urlsplit(self.checkout_origin)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.path
            or origin.query
            or origin.fragment
            or origin.username
        ):
            raise BillingUnavailable("Checkout requires an approved HTTPS origin")

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        self._ready()
        assert self.api_key is not None
        base = (
            "https://sandbox-api.paddle.com"
            if self.environment == "sandbox"
            else "https://api.paddle.com"
        )
        with httpx.Client(
            base_url=base,
            timeout=httpx.Timeout(20, connect=5),
            follow_redirects=False,
            trust_env=False,
            transport=self.transport,
            headers={
                "Authorization": "Bearer " + self.api_key.get_secret_value(),
                "Paddle-Version": "1",
                "User-Agent": "MediaOS-Billing/1.0",
            },
        ) as client:
            # No automatic write retries. Never include provider bodies in errors/logs.
            with client.stream(method, path, json=payload) as response:
                if response.status_code != 200 and not (
                    method == "POST" and response.status_code == 201
                ):
                    raise BillingUnavailable("Paddle request did not succeed")
                raw = bytearray()
                for chunk in response.iter_bytes():
                    raw.extend(chunk)
                    if len(raw) > 262144:
                        raise BillingUnavailable("Paddle response exceeds size limit")
        result = json.loads(raw)
        if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
            raise BillingUnavailable("Invalid Paddle response")
        return result["data"]

    def verify_catalog(self) -> CatalogPrice:
        self._ready()
        price = CatalogPrice.model_validate(self._request("GET", f"/prices/{self.price_id}"))
        if price.id != self.price_id:
            raise BillingUnavailable("Unexpected Paddle price")
        return price

    def create_checkout(self, *, customer_id: str, checkout_id: str) -> tuple[str, str]:
        self._ready()
        if not re.fullmatch(r"ctm_[a-z0-9]{26}", customer_id):
            raise BillingUnavailable("Verified billing customer required")
        self.verify_catalog()
        try:
            data = self._request(
                "POST",
                "/transactions",
                {
                    "items": [{"price_id": self.price_id, "quantity": 1}],
                    "customer_id": customer_id,
                    "currency_code": "USD",
                    "collection_mode": "automatic",
                    "custom_data": {"mediaos_checkout_id": checkout_id},
                    "checkout": {"url": self.checkout_origin + "/"},
                },
            )
            transaction_id = data["id"]
            url = data["checkout"]["url"]
            parsed = urlsplit(url)
            totals = data["details"]["totals"]
            items = data["items"]
            if (
                not re.fullmatch(r"txn_[a-z0-9]{26}", transaction_id)
                or data.get("customer_id") != customer_id
                or data.get("currency_code") != "USD"
                or data.get("collection_mode") != "automatic"
                or data.get("status") not in {"draft", "ready"}
                or data.get("discount_id") is not None
                or len(items) != 1
                or items[0].get("quantity") != 1
                or items[0].get("price", {}).get("id") != self.price_id
                or totals.get("subtotal") != "4900"
                or totals.get("discount") != "0"
                or totals.get("currency_code") != "USD"
                or not re.fullmatch(r"[0-9]+", totals.get("tax", ""))
                or int(totals["total"]) != 4900 + int(totals["tax"])
                or f"{parsed.scheme}://{parsed.netloc}" != self.checkout_origin
                or parsed.path != "/"
                or parsed.fragment
                or parse_qs(parsed.query) != {"_ptxn": [transaction_id]}
            ):
                raise ValueError("Unexpected checkout contract")
            return transaction_id, url
        except Exception as exc:
            raise UnknownPaymentOutcome("Checkout needs provider reconciliation") from exc
