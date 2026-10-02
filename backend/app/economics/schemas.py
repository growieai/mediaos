"""Explicit USD assumptions for a calculator, separate from billing authority."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, field_validator, model_validator

from app.models.schemas import StrictModel


def decimal_input(value: object) -> Decimal:
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, str) and re.fullmatch(r"(0|[1-9][0-9]{0,6})(\.[0-9]{1,9})?", value):
        result = Decimal(value)
    else:
        raise ValueError("Use a nonnegative decimal string, not a float or boolean")
    if not result.is_finite() or not Decimal(0) <= result <= Decimal("1000000"):
        raise ValueError("Finite bounded nonnegative decimal required")
    return result


Amount = Annotated[Decimal, BeforeValidator(decimal_input)]
Fraction = Annotated[Amount, Field(ge=0, lt=1)]
Attempts = Annotated[Amount, Field(ge=1, le=3)]
Provenance = Literal["PUBLISHED_REFERENCE", "CONFIGURED", "UNKNOWN"]
QualityPreset = Literal["PRESENTER_ONLY", "ONE_CUTAWAY", "TWO_CUTAWAYS"]


class Rate(StrictModel):
    amount: Amount | None = None
    provenance: Provenance = "UNKNOWN"
    source_reference: str | None = Field(default=None, min_length=1, max_length=2000)
    checked_on: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("checked_on")
    @classmethod
    def valid_date(cls, value: str | None) -> str | None:
        if value is not None:
            date.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def evidence(self):
        if self.provenance == "UNKNOWN":
            if self.amount is not None:
                raise ValueError("Unknown rates cannot contain an amount")
        elif self.amount is None or self.source_reference is None:
            raise ValueError("Known rates require an amount and explicit source/assumption")
        if self.provenance == "PUBLISHED_REFERENCE" and (
            self.checked_on is None
            or self.source_reference is None
            or not self.source_reference.startswith("https://")
        ):
            raise ValueError("Published reference requires an HTTPS source and checked date")
        return self


class Rates(StrictModel):
    voice_usd_per_1000_characters: Rate = Field(default_factory=Rate)
    presenter_usd_per_minute: Rate = Field(default_factory=Rate)
    image_input_usd_per_million_tokens: Rate = Field(default_factory=Rate)
    image_text_output_usd_per_million_tokens: Rate = Field(default_factory=Rate)
    image_output_usd_per_million_tokens: Rate = Field(default_factory=Rate)
    cutaway_usd_per_second: Rate = Field(default_factory=Rate)
    text_input_usd_per_million_tokens: Rate = Field(default_factory=Rate)
    text_output_usd_per_million_tokens: Rate = Field(default_factory=Rate)
    payment_fraction: Rate = Field(default_factory=Rate)
    payment_usd_per_transaction: Rate = Field(default_factory=Rate)
    storage_usd_per_gb_month: Rate = Field(default_factory=Rate)
    egress_usd_per_gb: Rate = Field(default_factory=Rate)
    infra_usd_per_influencer_month: Rate = Field(default_factory=Rate)
    support_usd_per_influencer_month: Rate = Field(default_factory=Rate)
    provider_fixed_usd_per_influencer_month: Rate = Field(default_factory=Rate)
    refund_loss_fraction: Rate = Field(default_factory=Rate)

    @model_validator(mode="after")
    def fractions(self):
        for rate in (self.payment_fraction, self.refund_loss_fraction):
            if rate.amount is not None and rate.amount >= 1:
                raise ValueError("Fee/loss fractions must be less than one")
        return self


class Workload(StrictModel):
    videos: int = Field(default=10, ge=0, le=10)
    carousels: int = Field(default=10, ge=0, le=10)
    video_seconds: int = Field(default=30, ge=5, le=30)
    narration_characters: int = Field(default=300, ge=1, le=300)
    carousel_images_each: int = Field(default=0, ge=0, le=10)
    cutaway_videos: int | None = Field(default=None, ge=0, le=10)
    cutaway_seconds: Literal[5] = 5
    image_input_tokens: int = Field(default=4096, ge=0, le=131072)
    image_text_output_tokens: int = Field(default=4096, ge=0, le=131072)
    image_output_tokens: int = Field(default=1120, ge=1, le=65536)
    text_input_tokens_per_item: int = Field(default=6000, ge=0, le=1000000)
    text_output_tokens_per_item: int = Field(default=3000, ge=0, le=1000000)
    storage_gb_month: Amount = Decimal("1")
    egress_gb: Amount = Decimal("1")
    reused_voice_runs: int = Field(default=0, ge=0, le=10)
    reused_presenter_runs: int = Field(default=0, ge=0, le=10)
    reused_keyframes: int = Field(default=0, ge=0, le=120)
    reused_cutaway_clips: int = Field(default=0, ge=0, le=20)
    reused_text_items: int = Field(default=0, ge=0, le=20)

    @model_validator(mode="after")
    def reused_counts(self):
        if (
            max(self.reused_voice_runs, self.reused_presenter_runs) > self.videos
            or self.reused_text_items > self.videos + self.carousels
            or (self.cutaway_videos is not None and self.cutaway_videos > self.videos)
        ):
            raise ValueError("Reused items cannot exceed delivered workload")
        return self


class Retries(StrictModel):
    voice: Attempts = Decimal("1.2")
    presenter: Attempts = Decimal("1.2")
    image: Attempts = Decimal("1.2")
    cutaway: Attempts = Decimal("1.2")
    text: Attempts = Decimal("1.2")


class ObservedCosts(StrictModel):
    provider_actual_usd: Amount | None = None
    provider_reservations_usd: Amount | None = None
    evidence_reference: str | None = Field(default=None, min_length=1, max_length=2000)

    @model_validator(mode="after")
    def evidence(self):
        if (
            self.provider_actual_usd is not None or self.provider_reservations_usd is not None
        ) and self.evidence_reference is None:
            raise ValueError("Observed costs need an evidence reference")
        return self


class EconomicsScenario(StrictModel):
    schema_version: Literal[1] = 1
    monthly_price_usd: Annotated[Amount, Field(gt=0)] = Decimal("49")
    additional_influencers: int = Field(default=1, ge=1, le=10000)
    payment_transactions: int = Field(default=1, ge=1, le=10000)
    payment_fee_base_usd: Amount | None = None
    quality_preset: QualityPreset = "ONE_CUTAWAY"
    workload: Workload = Field(default_factory=Workload)
    retries: Retries = Field(default_factory=Retries)
    rates: Rates = Field(default_factory=Rates)
    target_margin: Fraction = Decimal("0.70")
    image_reservation_usd_per_attempt: Annotated[Amount, Field(ge=Decimal("4.20"))] = Decimal(
        "4.20"
    )
    observed: ObservedCosts = Field(default_factory=ObservedCosts)
    as_of: str = Field(
        default_factory=lambda: datetime.now(UTC).date().isoformat(),
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )

    @field_validator("schema_version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("Integer schema version required")
        return value

    @model_validator(mode="after")
    def counts(self):
        date.fromisoformat(self.as_of)
        shots = {"PRESENTER_ONLY": 0, "ONE_CUTAWAY": 1, "TWO_CUTAWAYS": 2}[self.quality_preset]
        cutaway_videos = (
            self.workload.videos
            if self.workload.cutaway_videos is None
            else self.workload.cutaway_videos
        )
        clips = cutaway_videos * shots
        images = clips + self.workload.carousels * self.workload.carousel_images_each
        if self.workload.reused_keyframes > images or self.workload.reused_cutaway_clips > clips:
            raise ValueError("Reuse cannot exceed selected image/clip count")
        return self


class CostLine(StrictModel):
    code: str
    units: Decimal
    unit: str
    rate: Rate
    estimated_usd: Decimal | None


class AllowanceSensitivity(StrictModel):
    fresh_video_usd: Decimal | None
    fresh_carousel_usd: Decimal | None
    max_videos_at_break_even: int | None
    max_videos_at_target_margin: int | None
    max_carousels_at_break_even: int | None
    max_carousels_at_target_margin: int | None
    notice: str


class PricingRecommendation(StrictModel):
    """Scenario planning only. It cannot create or update a billable plan."""

    status: Literal["MODELED", "INCOMPLETE_RATES", "REVIEW_REQUIRED", "INFEASIBLE_TARGET"]
    target_contribution_margin: Decimal
    payment_fee_base_ratio: Decimal
    minimum_monthly_price_usd: Decimal | None
    minimum_total_monthly_revenue_usd: Decimal | None
    estimated_cost_at_recommended_price_usd: Decimal | None
    increase_over_current_usd: Decimal | None
    increase_over_current_fraction: Decimal | None
    markup_over_modeled_cost: Decimal | None
    notice: str


class EconomicsResult(StrictModel):
    schema_version: Literal[1] = 1
    currency: Literal["USD"] = "USD"
    quality_preset: QualityPreset
    gross_revenue_usd: Decimal
    known_cost_subtotal_usd: Decimal
    estimated_monthly_cost_usd: Decimal | None
    estimated_contribution_usd: Decimal | None
    estimated_contribution_margin: Decimal | None
    target_cost_ceiling_usd: Decimal
    headroom_to_target_usd: Decimal | None
    assessment: Literal["INCOMPLETE_RATES", "REVIEW_REQUIRED", "BELOW_TARGET", "MEETS_TARGET"]
    missing_rates: list[str]
    image_reservation_usd: Decimal
    observed: ObservedCosts
    lines: list[CostLine]
    allowance_sensitivity: AllowanceSensitivity
    pricing_recommendation: PricingRecommendation
    warnings: list[str]
