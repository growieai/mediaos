"""Recorded provider-shaped contracts only; no payment or external request."""

import hashlib
import hmac
import json

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.billing.paddle import (
    BillingUnavailable,
    PaddleAdapter,
    UnknownPaymentOutcome,
    verify_signature,
)

SECRET = "whsec_disposable_test_only_never_a_real_secret"
PRICE = "pri_" + "a" * 26
CUSTOMER = "ctm_" + "b" * 26
TXN = "txn_" + "c" * 26
ORIGIN = "https://media.example.test"


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def event_bytes():
    return json.dumps(
        {
            "event_id": "evt_" + "a" * 26,
            "notification_id": "ntf_" + "b" * 26,
            "event_type": "subscription.updated",
            "occurred_at": "2026-09-29T00:00:00Z",
            "data": {},
        }
    ).encode()


def signature(raw, timestamp=1800000000):
    return (
        f"ts={timestamp};h1="
        + hmac.new(
            SECRET.encode(), str(timestamp).encode() + b":" + raw, hashlib.sha256
        ).hexdigest()
    )


def price():
    return {
        "id": PRICE,
        "status": "active",
        "type": "standard",
        "billing_cycle": {"interval": "month", "frequency": 1},
        "unit_price": {"amount": "4900", "currency_code": "USD"},
        "trial_period": None,
        "unit_price_overrides": [],
    }


def checkout_response():
    return {
        "id": TXN,
        "status": "ready",
        "customer_id": CUSTOMER,
        "currency_code": "USD",
        "collection_mode": "automatic",
        "discount_id": None,
        "items": [{"price": {"id": PRICE}, "quantity": 1}],
        "checkout": {"url": ORIGIN + "/?_ptxn=" + TXN},
        "details": {
            "totals": {
                "subtotal": "4900",
                "discount": "0",
                "tax": "980",
                "total": "5880",
                "currency_code": "USD",
            }
        },
    }


def adapter(handler, **changes):
    return PaddleAdapter(
        **(
            {
                "enabled": True,
                "environment": "sandbox",
                "api_key": SecretStr("pdl_sdbx_apikey_test_only"),
                "price_id": PRICE,
                "checkout_origin": ORIGIN,
                "transport": httpx.MockTransport(handler),
            }
            | changes
        )
    )


def test_exact_raw_signature_and_rotating_h1():
    raw = event_bytes()
    assert (
        verify_signature(raw, signature(raw), SECRET, now=1800000000).event_type
        == "subscription.updated"
    )
    assert verify_signature(raw, signature(raw) + ";h1=" + "0" * 64, SECRET, now=1800000000)


@pytest.mark.parametrize("offset", [-6, 6, 1000, -1000])
def test_signature_rejects_stale_and_future(offset):
    raw = event_bytes()
    with pytest.raises(ValueError):
        verify_signature(raw, signature(raw), SECRET, now=1800000000 + offset)


@pytest.mark.parametrize("change", ["body", "secret", "duplicate_timestamp", "hash", "missing"])
def test_webhook_tampering(change):
    raw = event_bytes()
    signed = signature(raw)
    secret = SECRET
    if change == "body":
        raw += b" "
    elif change == "secret":
        secret += "wrong"
    elif change == "duplicate_timestamp":
        signed += ";ts=1800000000"
    elif change == "hash":
        signed = "ts=1800000000;h1=" + "0" * 64
    else:
        signed = None
    with pytest.raises(ValueError):
        verify_signature(raw, signed, secret, now=1800000000)


@pytest.mark.parametrize(
    "changes",
    [
        {"enabled": False},
        {"api_key": None},
        {"price_id": None},
        {"api_key": SecretStr("pdl_live_apikey_wrong_environment")},
        {"checkout_origin": "http://media.example.test"},
    ],
)
def test_checkout_unconfigured_never_calls_provider(changes):
    def forbidden(request):
        raise AssertionError("Disabled billing cannot make requests")

    with pytest.raises(BillingUnavailable):
        adapter(forbidden, **changes).create_checkout(customer_id=CUSTOMER, checkout_id="test")


@pytest.mark.parametrize(
    "field,value",
    [
        ("unit_price", {"amount": "4901", "currency_code": "USD"}),
        ("billing_cycle", {"interval": "year", "frequency": 1}),
        ("trial_period", {"interval": "month", "frequency": 1}),
        ("unit_price_overrides", [{"country_codes": ["US"]}]),
        ("status", "archived"),
    ],
)
def test_wrong_catalog_cannot_create_charge(field, value):
    seen = []

    def handler(request):
        seen.append(request.method)
        return httpx.Response(200, json={"data": price() | {field: value}})

    with pytest.raises((ValidationError, BillingUnavailable)):
        adapter(handler).create_checkout(customer_id=CUSTOMER, checkout_id="test")
    assert seen == ["GET"]


def test_sandbox_exact_checkout_contract():
    seen = []

    def handler(request):
        assert request.url.host == "sandbox-api.paddle.com"
        assert request.headers["Paddle-Version"] == "1"
        seen.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json={"data": price()})
        data = json.loads(request.content)
        assert data["items"] == [{"price_id": PRICE, "quantity": 1}]
        assert data["customer_id"] == CUSTOMER
        assert data["collection_mode"] == "automatic"
        assert "tenant_id" not in data.get("custom_data", {})
        return httpx.Response(201, json={"data": checkout_response()})

    assert adapter(handler).create_checkout(customer_id=CUSTOMER, checkout_id="test") == (
        TXN,
        ORIGIN + "/?_ptxn=" + TXN,
    )
    assert seen == ["GET", "POST"]


@pytest.mark.parametrize("mode", ["timeout", "subtotal", "total", "redirect", "discount", "owner"])
def test_unknown_checkout_outcome_never_retries_post(mode):
    seen = []

    def handler(request):
        seen.append(request.method)
        if request.method == "GET":
            return httpx.Response(200, json={"data": price()})
        if mode == "timeout":
            raise httpx.ReadTimeout("not logged")
        result = checkout_response()
        if mode in {"subtotal", "total"}:
            result["details"]["totals"][mode] = "1"
        elif mode == "redirect":
            result["checkout"]["url"] = "https://attacker.example/?_ptxn=" + TXN
        elif mode == "discount":
            result["discount_id"] = "unexpected"
        else:
            result["customer_id"] = "ctm_" + "z" * 26
        return httpx.Response(201, json={"data": result})

    with pytest.raises(UnknownPaymentOutcome):
        adapter(handler).create_checkout(customer_id=CUSTOMER, checkout_id="test")
    assert seen.count("POST") == 1
