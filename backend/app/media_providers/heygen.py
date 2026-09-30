import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import httpx
from pydantic import Field, SecretStr, ValidationError

from app.models.schemas import StrictModel

from .http import ProviderError, Transport, credential, identifier, parse
from .schemas import Identifier, JobStatus, SubmittedJob, UploadResult, WireModel


class Created(WireModel):
    video_id: Identifier


class CreatedEnvelope(WireModel):
    data: Created


class Video(WireModel):
    id: Identifier
    status: Literal["pending", "processing", "completed", "failed"]
    video_url: str | None = None
    duration: float | None = None


class VideoEnvelope(WireModel):
    data: Video


class SubmissionContract(StrictModel):
    schema_version: Literal[1]
    provider: Literal["heygen"]
    method: Literal["POST"]
    endpoint: Literal["/v3/videos"]
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,255}$")
    payload: dict[str, Any]
    request_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    first_reserved_at: datetime
    expires_at: datetime


def submission_payload(image_asset_id: str, audio_asset_id: str) -> dict:
    return {
        "type": "image",
        "image": {"type": "asset_id", "asset_id": identifier(image_asset_id)},
        "audio_asset_id": identifier(audio_asset_id),
        "resolution": "1080p",
        "aspect_ratio": "9:16",
        "engine": {"type": "avatar_iv"},
    }


def checked_submission(value: dict | None, payload: dict) -> SubmissionContract:
    """Validate the persisted contract before a single attempt; never authorize replay."""
    try:
        contract = SubmissionContract.model_validate_json(json.dumps(value), strict=True)
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest()
        now = datetime.now(UTC)
        if (
            contract.payload != payload
            or contract.request_hash != digest
            or contract.first_reserved_at.utcoffset() != timedelta(0)
            or contract.expires_at.utcoffset() != timedelta(0)
            or contract.expires_at - contract.first_reserved_at != timedelta(hours=24)
            or not contract.first_reserved_at <= now < contract.expires_at
        ):
            raise ValueError()
        return contract
    except (ValidationError, ValueError, TypeError):
        raise ProviderError("INVALID_SUBMISSION_CONTRACT") from None


class HeyGen:
    def __init__(self, api_key: SecretStr, *, transport: httpx.BaseTransport | None = None):
        self.api_key, self.http = api_key, Transport("api.heygen.com", transport)

    def headers(self) -> dict[str, str]:
        return {"X-Api-Key": credential(self.api_key)}

    def upload(self, data: bytes, mime: str, idempotency_key: str) -> UploadResult:
        if (
            not data
            or len(data) > 32_000_000
            or mime not in {"image/png", "image/jpeg", "audio/mpeg", "audio/wav"}
        ):
            raise ProviderError("INVALID_REQUEST")
        headers = {**self.headers(), "Idempotency-Key": identifier(idempotency_key)}
        body, rid = self.http.request(
            "POST", "/v3/assets", headers, files={"file": ("input", data, mime)}, ambiguous=True
        )
        # The wire envelope includes a public URL which is intentionally discarded.
        value = body.get("data")
        if isinstance(value, dict):
            value = {k: value[k] for k in ("asset_id", "mime_type", "size_bytes") if k in value}
        result = parse(UploadResult, value, rid, ambiguous=True)
        if result.size_bytes != len(data) or result.mime_type != mime:
            raise ProviderError("UNKNOWN_OUTCOME", request_id=rid)
        return result

    def create(
        self, image_asset_id: str, audio_asset_id: str, *, submission: dict | None = None
    ) -> SubmittedJob:
        payload = submission_payload(image_asset_id, audio_asset_id)
        contract = checked_submission(submission, payload)
        body, rid = self.http.request(
            "POST",
            "/v3/videos",
            {**self.headers(), "Idempotency-Key": contract.idempotency_key},
            payload=payload,
            ambiguous=True,
        )
        result = parse(CreatedEnvelope, body, rid, ambiguous=True)
        return SubmittedJob(request_id=result.data.video_id, status="QUEUED")

    def poll(self, video_id: str) -> JobStatus:
        video_id = identifier(video_id)
        body, rid = self.http.request("GET", f"/v3/videos/{video_id}", self.headers())
        result = parse(VideoEnvelope, body, rid).data
        if result.id != video_id:
            raise ProviderError("INVALID_OUTPUT", request_id=rid)
        return parse(
            JobStatus,
            {
                "request_id": video_id,
                "status": {
                    "pending": "QUEUED",
                    "processing": "RUNNING",
                    "completed": "COMPLETED",
                    "failed": "FAILED",
                }[result.status],
                "output_url": result.video_url,
                "duration_seconds": result.duration,
                "error_category": "GENERATION_FAILED" if result.status == "failed" else None,
            },
            rid,
        )
