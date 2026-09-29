from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.models.schemas import StrictModel

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class PolicySource(StrictModel):
    title: str
    url: str
    checked_on: date
    status: Literal["READ", "UNAVAILABLE"]
    supports: str


class MediaConstraints(StrictModel):
    basis: Literal["OFFICIAL_DOCUMENTATION", "EXISTING_APPLICATION_CONTRACT"]
    mime_types: list[str]
    min_items: int = 1
    max_items: int = 1
    max_bytes: int | None = None
    max_pixels_exclusive: int | None = None
    min_dimension: int | None = None
    max_dimension: int | None = None
    min_aspect_ratio: float | None = None
    max_aspect_ratio: float | None = None
    min_duration_seconds: float | None = None
    max_duration_seconds: float | None = None
    min_fps: float | None = None
    max_fps: float | None = None
    caption_max_characters: int | None = None
    same_dimensions: bool = False


class EditorialRecommendation(StrictModel):
    basis: Literal["MEDIA_OS_EDITORIAL_PRESET"] = "MEDIA_OS_EDITORIAL_PRESET"
    width: int
    height: int
    safe_insets: tuple[int, int, int, int]  # left, top, right, bottom in preset pixels
    guidance: list[str]


class PlatformProfile(StrictModel):
    schema_version: Literal[1] = 1
    profile_id: str
    policy_version: str
    platform: Literal["INSTAGRAM", "TIKTOK", "YOUTUBE", "LINKEDIN", "X"]
    placement: str
    kind: Literal["IMAGE", "VIDEO"]
    capability: Literal["CONTROLLED_PUBLISH_PENDING_LIVE_VERIFICATION", "DEFERRED"]
    reviewed_on: date
    review_due: date
    api_verification: Literal["PARTIAL", "DOCUMENTED"]
    constraints: MediaConstraints
    recommendation: EditorialRecommendation
    sources: list[PolicySource]
    limitations: list[str]


class MediaObservation(StrictModel):
    index: int
    sha256: Digest
    mime_type: str
    size_bytes: int
    width: int
    height: int
    frames: int | None = None
    duration_seconds: float | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    inspected_by: Literal["PILLOW_DECODE", "FFPROBE_FINAL_CONTRACT"]


class ProfileCatalogEntry(PlatformProfile):
    policy_hash: Digest


class ProfileCatalog(StrictModel):
    schema_version: Literal[1] = 1
    profiles: list[ProfileCatalogEntry]
    publication_authorized: Literal[False] = False


class PlatformFinding(StrictModel):
    code: str
    severity: Literal["BLOCKED", "REVISION_REQUIRED"]
    field_path: str
    message: str


class PlatformValidation(StrictModel):
    schema_version: Literal[1] = 1
    skill_identifier: Literal["platform.validate"] = "platform.validate"
    skill_version: Literal["1.0.0"] = "1.0.0"
    profile_id: str
    policy_version: str | None
    policy_hash: Digest | None
    evaluated_at: datetime
    status: Literal["PASS", "REVISION_REQUIRED", "BLOCKED"]
    observations: list[MediaObservation]
    caption_sha256: Digest
    findings: list[PlatformFinding]
    recommendations: list[str]
    publication_authorized: Literal[False] = False
    network_performed: Literal[False] = False
    provider: Literal["deterministic"] = "deterministic"
    model_cost_usd: Literal[0] = 0


class ValidateMediaInput(StrictModel):
    profile_id: str = Field(min_length=1, max_length=64)
    render_run_id: UUID | None = None
    media_run_id: UUID | None = None
    social_publish_run_id: UUID | None = None
    expected_policy_hash: Digest | None = None

    @model_validator(mode="after")
    def one_owned_artifact(self):
        if (
            sum(
                item is not None
                for item in (self.render_run_id, self.media_run_id, self.social_publish_run_id)
            )
            != 1
        ):
            raise ValueError("Select exactly one persisted media artifact")
        return self
