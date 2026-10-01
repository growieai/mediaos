"""Single-attempt fixed-host HTTP. Never replay an uncertain generation submission."""

import json
import re
import time
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

T = TypeVar("T", bound=BaseModel)


class ProviderError(Exception):
    def __init__(
        self,
        category: str,
        retryable: bool = False,
        request_id: str | None = None,
        retry_after_seconds: int | None = None,
    ):
        self.category, self.retryable, self.request_id = category, retryable, request_id
        self.retry_after_seconds = retry_after_seconds
        super().__init__(category)


def parse(
    schema: type[T], value: Any, request_id: str | None = None, *, ambiguous: bool = False
) -> T:
    try:
        return schema.model_validate(value)
    except (ValidationError, ValueError, TypeError):
        raise ProviderError(
            "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT", request_id=request_id
        ) from None


def identifier(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,255}", value):
        raise ProviderError("INVALID_REQUEST")
    return value


def credential(value: SecretStr) -> str:
    result = value.get_secret_value()
    if not result or len(result) > 1024 or not result.isascii() or any(c.isspace() for c in result):
        raise ProviderError("AUTHENTICATION")
    return result


def _safe_request_id(value: str | None, headers: dict[str, str]) -> str | None:
    if not value or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,255}", value):
        return None
    protected = set(headers.values())
    for name, header in headers.items():
        if name.lower() == "authorization":
            scheme, separator, token = header.partition(" ")
            if separator and scheme.lower() in {"key", "bearer"}:
                protected.add(token)
                if scheme.lower() == "key":
                    # Only metadata screening inspects legacy components. The
                    # credential sent to the provider remains unchanged.
                    protected.update(token.split(":"))
    if any(secret and (value in secret or secret in value) for secret in protected):
        return None
    return value


def _voice_catalog_params(path: str, params: dict[str, str]) -> None:
    common = {"page_size", "include_custom_rates", "include_live_moderated"}
    allowed = common | (
        {"next_page_token", "include_total_count"}
        if path == "/v2/voices"
        else {"page", "language", "accent", "gender", "search", "sort"}
    )
    if set(params) - allowed or any(not isinstance(value, str) for value in params.values()):
        raise ProviderError("INVALID_REQUEST")
    for key, value in params.items():
        if key == "page_size" and (
            not re.fullmatch(r"[0-9]{1,3}", value) or not 1 <= int(value) <= 100
        ):
            raise ProviderError("INVALID_REQUEST")
        if key == "page" and not re.fullmatch(r"[0-9]", value):
            raise ProviderError("INVALID_REQUEST")
        if (
            key in {"include_custom_rates", "include_live_moderated", "include_total_count"}
            and value != "false"
        ):
            raise ProviderError("INVALID_REQUEST")
        if key == "next_page_token" and (
            not 1 <= len(value) <= 512 or any(ord(c) < 33 or ord(c) > 126 for c in value)
        ):
            raise ProviderError("INVALID_REQUEST")
        if key == "language" and not re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}", value):
            raise ProviderError("INVALID_REQUEST")
        if key == "gender" and value not in {"male", "female", "neutral"}:
            raise ProviderError("INVALID_REQUEST")
        if key == "sort" and value != "usage_character_count_1y":
            raise ProviderError("INVALID_REQUEST")
        if key in {"accent", "search"} and (
            not 1 <= len(value) <= 200
            or value != value.strip()
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
        ):
            raise ProviderError("INVALID_REQUEST")


class Transport:
    def __init__(self, host: str, transport: httpx.BaseTransport | None = None):
        if host not in {
            "api.elevenlabs.io",
            "api.heygen.com",
            "api.higgsfield.ai",
            "generativelanguage.googleapis.com",
        }:
            raise ProviderError("INVALID_REQUEST")
        self.host, self.transport = host, transport

    def request(
        self,
        method: str,
        path: str,
        headers: dict[str, str],
        *,
        payload: Any = None,
        files: Any = None,
        ambiguous: bool = False,
        limit: int = 1_000_000,
        params: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        if not path.startswith("/") or any(c in path for c in ("?", "#", "\\", "..")):
            raise ProviderError("INVALID_REQUEST")
        if params is not None:
            if (
                self.host == "api.elevenlabs.io"
                and method == "GET"
                and path in {"/v2/voices", "/v1/shared-voices"}
            ):
                _voice_catalog_params(path, params)
            elif (
                self.host != "generativelanguage.googleapis.com"
                or method != "GET"
                or path != "/v1beta/models"
                or set(params) - {"pageSize", "pageToken"}
            ):
                raise ProviderError("INVALID_REQUEST")
            if (
                self.host == "generativelanguage.googleapis.com"
                and "pageSize" in params
                and (
                    not re.fullmatch(r"[0-9]{1,4}", params["pageSize"])
                    or not 1 <= int(params["pageSize"]) <= 1000
                )
            ):
                raise ProviderError("INVALID_REQUEST")
            if (
                self.host == "generativelanguage.googleapis.com"
                and "pageToken" in params
                and (
                    not 1 <= len(params["pageToken"]) <= 512
                    or any(ord(c) < 33 or ord(c) > 126 for c in params["pageToken"])
                )
            ):
                raise ProviderError("INVALID_REQUEST")
        request_id = None
        started = time.monotonic()
        request_headers = httpx.Headers(headers)
        request_headers["Accept-Encoding"] = "identity"
        try:
            with httpx.Client(
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
                timeout=httpx.Timeout(60, connect=10, read=60, write=30, pool=5),
            ) as client:
                with client.stream(
                    method,
                    f"https://{self.host}{path}",
                    headers=request_headers,
                    json=payload,
                    files=files,
                    params=params,
                ) as response:
                    raw_id = response.headers.get("request-id") or response.headers.get(
                        "x-correlation-id"
                    )
                    request_id = _safe_request_id(raw_id, headers)
                    status = response.status_code
                    if not 200 <= status < 300:
                        category = {
                            400: "INVALID_REQUEST",
                            401: "AUTHENTICATION",
                            402: "PAYMENT_REQUIRED",
                            403: "PAYMENT_REQUIRED"
                            if self.host == "api.higgsfield.ai"
                            else "AUTHENTICATION",
                            404: "NOT_FOUND",
                            422: "INVALID_REQUEST",
                            429: "RATE_LIMITED",
                        }.get(
                            status,
                            "UNKNOWN_OUTCOME"
                            if ambiguous and (status in {408, 409} or status >= 500)
                            else "PROVIDER_UNAVAILABLE",
                        )
                        retry_after = response.headers.get("retry-after", "")
                        raise ProviderError(
                            category,
                            status == 429 or (method == "GET" and status >= 500),
                            request_id,
                            min(int(retry_after), 86400)
                            if re.fullmatch(r"[0-9]{1,8}", retry_after)
                            else None,
                        )
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        # A decoder may consume arbitrarily many raw chunks
                        # without yielding bytes to the deadline/size checks.
                        raise ProviderError(
                            "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT",
                            request_id=request_id,
                        )
                    body = bytearray()
                    # Check each decoded network chunk; buffering 64 KiB lets a
                    # trickling response evade the total deadline indefinitely.
                    for chunk in response.iter_bytes():
                        if time.monotonic() - started > 120:
                            raise ProviderError(
                                "UNKNOWN_OUTCOME" if ambiguous else "NETWORK",
                                method == "GET",
                                request_id,
                            )
                        body.extend(chunk)
                        if len(body) > limit:
                            raise ProviderError(
                                "UNKNOWN_OUTCOME" if ambiguous else "RESPONSE_TOO_LARGE",
                                request_id=request_id,
                            )
                    try:
                        result = json.loads(body)
                    except (ValueError, UnicodeError, RecursionError):
                        raise ProviderError(
                            "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT",
                            request_id=request_id,
                        ) from None
                    if not isinstance(result, dict):
                        raise ProviderError(
                            "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT",
                            request_id=request_id,
                        )
                    return result, request_id
        except httpx.HTTPError:
            raise ProviderError(
                "UNKNOWN_OUTCOME" if ambiguous else "NETWORK", method == "GET", request_id
            ) from None
