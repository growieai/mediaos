from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.schemas import StrictModel


class Plan(StrictModel):
    version: int = Field(default=1, ge=1)
    monthly_price_cents: Literal[4900] = 4900
    currency: Literal["USD"] = "USD"
    free_carousels: int = Field(default=3, ge=0, le=10)
    free_video_trial: Literal[1] = 1
    free_video_seconds: int = Field(default=15, ge=1, le=15)
    paid_carousels: int = Field(default=10, ge=1, le=10)
    paid_videos: int = Field(default=10, ge=1, le=10)
    paid_video_seconds: int = Field(default=30, ge=1, le=30)


class SlotSummary(StrictModel):
    influencer_id: UUID
    plan: Literal["FREE", "PAID", "OWNER"]
    active: bool
    carousel_used: int
    video_used: int
    carousel_limit: int | None
    video_limit: int | None
    video_seconds: int | None
    resets_at: datetime | None


class BillingSummary(StrictModel):
    schema_version: Literal[1] = 1
    status: Literal["UNENROLLED", "ENROLLED", "OWNER_EXEMPT"]
    account_id: UUID | None = None
    checkout_ready: bool = False
    checkout_client_token: str | None = None
    environment: Literal["sandbox", "live"] = "sandbox"
    plan: Plan = Field(default_factory=Plan)
    influencers: list[SlotSummary] = Field(default_factory=list)
    reason: str | None = None


class CheckoutInput(StrictModel):
    idempotency_key: str = Field(min_length=1, max_length=128)


class CheckoutResult(StrictModel):
    id: UUID
    status: Literal["PENDING", "READY", "COMPLETED", "UNKNOWN_OUTCOME", "FAILED"]
    transaction_id: str | None = None
    checkout_url: str | None = None
    amount_cents: Literal[4900] = 4900
    currency: Literal["USD"] = "USD"
    interval: Literal["month"] = "month"
    quantity: Literal[1] = 1
    tax_notice: str = "Applicable taxes are shown by Paddle before payment."


class PaddleEvent(BaseModel):
    # Paddle may add fields to provider envelopes; the signed raw body is retained unchanged.
    model_config = ConfigDict(extra="ignore")
    event_id: str = Field(pattern=r"^evt_[a-z0-9]{26}$")
    event_type: str = Field(pattern=r"^[a-z]+\.[a-z_]+$", max_length=100)
    occurred_at: datetime
    notification_id: str = Field(pattern=r"^ntf_[a-z0-9]{26}$")
    data: dict
