from decimal import Decimal, InvalidOperation
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field, SecretStr, ValidationError

from .higgsfield_upload import (
    IMAGE_TYPES,
    ReferenceUpload,
    ReferenceUploader,
    SignedReferenceUpload,
)
from .http import ProviderError, Transport, _safe_request_id, credential, identifier, parse
from .schemas import (
    CostEstimate,
    Identifier,
    JobStatus,
    KlingInput,
    SubmittedJob,
    WanInput,
    WireModel,
)

KLING = "kling-video/v3.0/pro/image-to-video"
WAN = "wan/v2.7/image-to-video"
STATES = {
    "queued": "QUEUED",
    "in_progress": "RUNNING",
    "completed": "COMPLETED",
    "failed": "FAILED",
    "nsfw": "BLOCKED",
    "canceled": "CANCELED",
}


class Video(WireModel):
    url: str


class Job(WireModel):
    request_id: Identifier
    status: Literal["queued", "in_progress", "completed", "failed", "nsfw", "canceled"]
    video: Video | None = None
    status_url: str | None = Field(default=None, repr=False)
    cancel_url: str | None = Field(default=None, repr=False)


class Estimate(WireModel):
    credits: str
    usd: str


class Higgsfield:
    def __init__(
        self,
        key_id: SecretStr | None = None,
        key_secret: SecretStr | None = None,
        *,
        api_key: SecretStr | None = None,
        transport: httpx.BaseTransport | None = None,
        upload_hosts: tuple[str, ...] = (),
        public_hosts: tuple[str, ...] = (),
        upload_transport: httpx.BaseTransport | None = None,
    ):
        if api_key is not None:
            if key_id is not None or key_secret is not None:
                raise ProviderError("AUTHENTICATION")
            value = self._credential(api_key)
        elif key_id is not None and key_secret is not None:
            value = f"{self._credential(key_id)}:{self._credential(key_secret)}"
        else:
            raise ProviderError("AUTHENTICATION")
        # The current console supplies one complete credential. Keep it opaque;
        # legacy separate credentials remain compatible with existing callers.
        self.api_key = SecretStr(value)
        self.key_id, self.key_secret = key_id, key_secret
        self.http = Transport("api.higgsfield.ai", transport)
        protected: tuple[str, ...] = (value,)
        if key_secret is not None:
            protected += (key_secret.get_secret_value(),)
        elif ":" in value:
            protected += (value.rsplit(":", 1)[1],)
        self.uploader = ReferenceUploader(
            upload_hosts,
            public_hosts,
            protected_values=protected,
            transport=upload_transport,
        )

    @staticmethod
    def _credential(value: SecretStr) -> str:
        if not isinstance(value, SecretStr):
            raise ProviderError("AUTHENTICATION")
        result = credential(value)
        if not result.isprintable() or result.lower().startswith("authorization:"):
            raise ProviderError("AUTHENTICATION")
        return result

    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Key {self.api_key.get_secret_value()}"}

    def create_reference_upload(self, content_type: str) -> SignedReferenceUpload:
        self.uploader.configured()
        if not isinstance(content_type, str) or content_type not in IMAGE_TYPES:
            raise ProviderError("INVALID_REQUEST")
        body, rid = self.http.request(
            "POST",
            "/files/generate-upload-url",
            self.headers(),
            payload={"content_type": content_type},
        )
        return self.uploader.checked(body, content_type, rid)

    def put_reference(self, upload: SignedReferenceUpload, data: bytes) -> ReferenceUpload:
        return self.uploader.put(upload, data)

    def upload_reference(self, data: bytes, content_type: str) -> ReferenceUpload:
        self.uploader.valid_input(data, content_type)
        return self.put_reference(self.create_reference_upload(content_type), data)

    def _checked_job(self, result: Job, rid: str | None, *, ambiguous: bool) -> None:
        category = "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT"
        if _safe_request_id(result.request_id, self.headers()) != result.request_id:
            raise ProviderError(category, request_id=rid)

    @staticmethod
    def _checked_urls(result: Job, *, required: bool, ambiguous: bool) -> None:
        for value, action in ((result.status_url, "status"), (result.cancel_url, "cancel")):
            if value is None and not required:
                continue
            expected = f"https://api.higgsfield.ai/requests/{result.request_id}/{action}"
            # Equality includes scheme, authority, path and absence of query/fragment.
            if value != expected or urlsplit(value).hostname != "api.higgsfield.ai":
                raise ProviderError(
                    "UNKNOWN_OUTCOME" if ambiguous else "INVALID_OUTPUT",
                    request_id=result.request_id,
                )

    def parameters(self, model: str, parameters: dict[str, Any]) -> dict[str, Any]:
        if model not in (KLING, WAN):
            raise ProviderError("INVALID_REQUEST")
        try:
            return (
                (KlingInput if model == KLING else WanInput)
                .model_validate(parameters)
                .model_dump(exclude_none=True)
            )
        except (ValidationError, ValueError, TypeError):
            raise ProviderError("INVALID_REQUEST") from None

    def estimate(self, model: str, parameters: dict[str, Any]) -> CostEstimate:
        payload = self.parameters(model, parameters)
        body, rid = self.http.request("POST", f"/estimate/{model}", self.headers(), payload=payload)
        result = parse(Estimate, body, rid)
        try:
            values = {"credits": Decimal(result.credits), "usd": Decimal(result.usd)}
        except InvalidOperation:
            raise ProviderError("INVALID_OUTPUT", request_id=rid) from None
        return parse(CostEstimate, values, rid)

    def submit(
        self,
        model: str,
        parameters: dict[str, Any],
        *,
        idempotency_key: str | None = None,
    ) -> SubmittedJob:
        """One attempt using an already persisted key; the caller owns recovery/replay."""
        payload = self.parameters(model, parameters)
        headers = self.headers()
        if idempotency_key is not None:
            if (
                not isinstance(idempotency_key, str)
                or not 1 <= len(idempotency_key) <= 255
                or not all(33 <= ord(character) <= 126 for character in idempotency_key)
            ):
                raise ProviderError("INVALID_REQUEST")
            headers["Idempotency-Key"] = idempotency_key
        body, rid = self.http.request("POST", f"/{model}", headers, payload=payload, ambiguous=True)
        result = parse(Job, body, rid, ambiguous=True)
        self._checked_job(result, rid, ambiguous=True)
        if idempotency_key is not None:
            self._checked_urls(result, required=True, ambiguous=True)
        if result.status not in ("queued", "in_progress"):
            raise ProviderError("UNKNOWN_OUTCOME", request_id=result.request_id)
        return parse(
            SubmittedJob,
            {"request_id": result.request_id, "status": STATES[result.status]},
            rid,
            ambiguous=True,
        )

    def poll(self, request_id: str) -> JobStatus:
        request_id = identifier(request_id)
        body, rid = self.http.request("GET", f"/requests/{request_id}/status", self.headers())
        result = parse(Job, body, rid)
        self._checked_job(result, rid, ambiguous=False)
        self._checked_urls(result, required=False, ambiguous=False)
        if result.request_id != request_id:
            raise ProviderError("INVALID_OUTPUT", request_id=rid)
        return parse(
            JobStatus,
            {
                "request_id": request_id,
                "status": STATES[result.status],
                "output_url": result.video.url if result.video else None,
                "error_category": "GENERATION_FAILED"
                if result.status == "failed"
                else "MODERATION_BLOCKED"
                if result.status == "nsfw"
                else "GENERATION_CANCELED"
                if result.status == "canceled"
                else None,
            },
            rid,
        )
