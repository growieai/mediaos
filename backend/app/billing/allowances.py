"""Read-only server capabilities; paid reservations remain enforced by PostgreSQL."""

import json
from typing import Literal
from uuid import UUID

from pydantic import Field
from sqlalchemy import text

from app.models.schemas import StrictModel


class AllowanceBlocker(StrictModel):
    code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)


class VideoAllowance(StrictModel):
    schema_version: Literal[1] = 1
    status: Literal["UNENROLLED", "ENROLLED", "OWNER_EXEMPT"]
    plan: Literal["FREE", "PAID", "OWNER"] | None
    max_duration_seconds: int = Field(ge=1, le=60)
    max_narration_characters: int | None = Field(ge=1, le=600)
    remaining: int | None = Field(ge=0)
    reservation_status: Literal["RESERVED", "SETTLED", "RELEASED", "UNKNOWN_OUTCOME"] | None
    can_plan: bool
    can_use_paid_model: bool
    can_generate: bool
    platform_managed: bool
    blockers: list[AllowanceBlocker]


def video_allowance(repo, influencer_id: UUID, media_run_id: UUID | None = None) -> dict:
    result = repo.connection.execute(
        text("SELECT video_allowance(:i,:r)"), {"i": influencer_id, "r": media_run_id}
    ).scalar_one()
    return VideoAllowance.model_validate_json(json.dumps(result), strict=True).model_dump(
        mode="json"
    )
