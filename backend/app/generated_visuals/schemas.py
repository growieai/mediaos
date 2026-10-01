from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.media.schemas import Digest, Money, utc
from app.models.schemas import StrictModel


class VisualProfile(StrictModel):
    schema_version: Literal[1] = 1
    image_model: Literal["gemini-3.1-flash-image"] = "gemini-3.1-flash-image"
    video_model: Literal["kling-video/v3.0/pro/image-to-video"] = (
        "kling-video/v3.0/pro/image-to-video"
    )
    image_usd_per_image: Money
    video_usd_per_second: Money
    price_reference: str = Field(min_length=1, max_length=1000)
    price_checked_at: datetime

    _utc = field_validator("price_checked_at")(utc)

    @model_validator(mode="after")
    def costs(self):
        if not Decimal("4.20") <= Decimal(self.image_usd_per_image) <= 1000:
            raise ValueError("Image reservation must cover bounded input and output tokens")
        if not 0 < Decimal(self.video_usd_per_second) <= 1000:
            raise ValueError("Positive video cost ceiling required")
        return self


class ProfileInput(StrictModel):
    visual_config_version_id: UUID
    payload: VisualProfile


class Scene(StrictModel):
    block_id: str = Field(min_length=1, max_length=50, pattern=r"^[a-z][a-z0-9_]{0,49}$")
    direction: str = Field(min_length=1, max_length=400)
    duration_seconds: Literal[5] = 5

    @field_validator("direction")
    @classmethod
    def nonempty(cls, value: str):
        if not value.strip() or value != value.strip() or any(ord(c) < 32 for c in value):
            raise ValueError("A bounded illustrative direction is required")
        return value


class VisualRequest(StrictModel):
    schema_version: Literal[1] = 1
    shots: list[Scene] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def unique(self):
        if len({s.block_id for s in self.shots}) != len(self.shots):
            raise ValueError("Each scene must reference a distinct approved narration block")
        return self


class RunInput(StrictModel):
    profile_id: UUID
    request: VisualRequest
    idempotency_key: str = Field(min_length=1, max_length=128)


class ImageChecks(StrictModel):
    identity: bool
    illustrative_non_factual: bool
    no_text_or_logos: bool
    story_fit: bool


class VideoChecks(ImageChecks):
    motion: bool
    continuity: bool


class Review(StrictModel):
    phase: Literal["IMAGE", "VIDEO"]
    manifest_hash: Digest
    decision: Literal["APPROVE", "REJECT"]
    checks: ImageChecks | VideoChecks
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def checks_match(self):
        if self.phase == "VIDEO" and not isinstance(self.checks, VideoChecks):
            raise ValueError("Video review needs motion and continuity checks")
        if self.phase == "IMAGE" and isinstance(self.checks, VideoChecks):
            raise ValueError("Image review uses the image checks only")
        if self.decision == "APPROVE" and not all(self.checks.model_dump().values()):
            raise ValueError("Every visual review check must pass")
        return self
