from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.media.schemas import Digest, Money, utc
from app.media_providers.gemini import GeminiUsage
from app.models.schemas import CharacterConfig, StrictModel


class GenerationPolicy(StrictModel):
    schema_version: Literal[1] = 1
    image_usd_per_image: Money
    price_reference: str = Field(min_length=1, max_length=1000)
    price_checked_at: datetime
    enabled: bool

    _utc = field_validator("price_checked_at")(utc)

    @field_validator("image_usd_per_image")
    @classmethod
    def bounded_reservation(cls, value):
        # Matches the existing pinned model's conservative token-capacity bound.
        if not Decimal("4.20") <= Decimal(value) <= 1000:
            raise ValueError("Reviewed image reservation must be at least USD 4.20")
        return value


class CharacterInput(StrictModel):
    schema_version: Literal[1] = 1
    character_config_version_id: UUID
    visual_config_version_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    mode: Literal["GENERATE", "UPLOAD"] = "GENERATE"
    direction: str | None = Field(default=None, min_length=1, max_length=500)
    maximum_cost_usd: Money | None = None
    image_base64: str | None = Field(default=None, min_length=1, max_length=6_700_000, repr=False)

    @field_validator("direction")
    @classmethod
    def clean_direction(cls, value):
        if value is not None and (
            value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value)
        ):
            raise ValueError("A trimmed plain-text appearance direction is required")
        return value

    @model_validator(mode="after")
    def source_matches_mode(self):
        if self.mode == "UPLOAD":
            if self.image_base64 is None or self.maximum_cost_usd is not None:
                raise ValueError("Upload needs image bytes and never authorizes provider spend")
        elif self.image_base64 is not None or self.maximum_cost_usd is None:
            raise ValueError("Generation requires an explicit maximum cost and no uploaded image")
        if self.maximum_cost_usd is not None and not 0 < Decimal(self.maximum_cost_usd) <= 1000:
            raise ValueError("A bounded positive maximum cost is required")
        return self


class IdentityChecks(StrictModel):
    original_or_authorized: bool
    identity_matches: bool
    adult: bool
    no_text_or_logos: bool


class CharacterReview(StrictModel):
    manifest_hash: Digest
    decision: Literal["APPROVE", "REJECT"]
    checks: IdentityChecks
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def checks_pass(self):
        if self.decision == "APPROVE" and not all(self.checks.model_dump().values()):
            raise ValueError("Every identity and rights review check must pass")
        return self


class PortraitManifest(StrictModel):
    schema_version: Literal[1] = 1
    image_sha256: Digest
    size_bytes: int = Field(gt=0, le=10_000_000)
    mime_type: Literal["image/png"] = "image/png"
    width: int = Field(ge=512, le=4096)
    height: int = Field(ge=512, le=4096)
    angle: Literal["PORTRAIT"] = "PORTRAIT"
    provider: Literal["gemini", "upload"]
    model: str = Field(min_length=1, max_length=100)


class CharacterJobView(StrictModel):
    id: UUID
    attempt: int
    skill_identifier: str
    skill_version: str
    provider: Literal["gemini", "deterministic"]
    model: str
    status: Literal["RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN_OUTCOME"]
    expected_max_cost: Decimal
    actual_cost: Decimal | None
    error_category: str | None
    retryable: bool
    started_at: datetime
    ended_at: datetime | None
    latency_ms: float | None
    provider_usage: GeminiUsage | None


class CharacterRunView(StrictModel):
    schema_version: Literal[1] = 1
    id: UUID
    influencer_id: UUID
    character_config_version_id: UUID
    visual_config_version_id: UUID
    mode: Literal["GENERATE", "UPLOAD"]
    maximum_cost_usd: Decimal | None = Field(default=None, gt=0, le=1000)
    status: Literal[
        "CREATED",
        "GENERATING",
        "AWAITING_APPROVAL",
        "APPROVED",
        "REJECTED",
        "BLOCKED",
        "FAILED",
        "UNKNOWN_OUTCOME",
    ]
    current: bool
    manifest: PortraitManifest | None
    manifest_hash: Digest | None
    resulting_visual_config_version_id: UUID | None
    error_category: str | None
    created_at: datetime
    jobs: list[CharacterJobView]
    reconciliation_id: UUID | None = None
    replacement_run_id: UUID | None = None


class CharacterDependencies(StrictModel):
    import_available: bool = True
    live_enabled: bool
    gemini_configured: bool
    generation_available: bool
    generation_maximum_cost_usd: Money | None
    notice: str
    angle_library_available: Literal[False] = False


class CharacterCollection(StrictModel):
    schema_version: Literal[1] = 1
    runs: list[CharacterRunView]
    dependencies: CharacterDependencies


class CustomerCharacterInput(StrictModel):
    """Public consent pins a customer offer; provider reservations stay server-side."""

    schema_version: Literal[1] = 1
    character_config_version_id: UUID
    visual_config_version_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    mode: Literal["GENERATE", "UPLOAD"] = "GENERATE"
    direction: str | None = Field(default=None, min_length=1, max_length=500)
    offer_id: UUID | None = None
    image_base64: str | None = Field(default=None, min_length=1, max_length=6_700_000, repr=False)

    @field_validator("direction")
    @classmethod
    def clean_direction(cls, value):
        return CharacterInput.clean_direction(value)

    @model_validator(mode="after")
    def source_matches_mode(self):
        if self.mode == "UPLOAD":
            if self.image_base64 is None or self.offer_id is not None:
                raise ValueError("Import requires image bytes and no generation offer")
        elif self.image_base64 is not None or self.offer_id is None:
            raise ValueError(
                "Generation requires the current appearance offer and no uploaded image"
            )
        return self


class CustomerPortraitManifest(StrictModel):
    schema_version: Literal[1] = 1
    image_sha256: Digest
    size_bytes: int = Field(gt=0, le=10_000_000)
    mime_type: Literal["image/png"] = "image/png"
    width: int = Field(ge=512, le=4096)
    height: int = Field(ge=512, le=4096)
    angle: Literal["PORTRAIT"] = "PORTRAIT"


class CustomerCharacterJob(StrictModel):
    id: UUID
    attempt: int
    status: Literal["RUNNING", "SUCCEEDED", "FAILED", "UNKNOWN_OUTCOME"]
    error_category: str | None
    started_at: datetime
    ended_at: datetime | None


class CustomerCharacterRun(StrictModel):
    schema_version: Literal[2] = 2
    id: UUID
    influencer_id: UUID
    character_config_version_id: UUID
    visual_config_version_id: UUID
    mode: Literal["GENERATE", "UPLOAD"]
    status: Literal[
        "CREATED",
        "GENERATING",
        "AWAITING_APPROVAL",
        "APPROVED",
        "REJECTED",
        "BLOCKED",
        "FAILED",
        "UNKNOWN_OUTCOME",
    ]
    current: bool
    manifest: CustomerPortraitManifest | None
    manifest_hash: Digest | None
    resulting_visual_config_version_id: UUID | None
    error_category: str | None
    created_at: datetime
    jobs: list[CustomerCharacterJob]
    reconciliation_id: UUID | None = None
    replacement_run_id: UUID | None = None


class CharacterReconciliation(StrictModel):
    """Internal owner acknowledgement; private reservations are not customer prices."""

    schema_version: Literal[1] = 1
    job_id: UUID
    input_hash: Digest
    character_config_version_id: UUID
    visual_config_version_id: UUID
    spend_policy_id: UUID
    maximum_combined_cost_usd: Money
    expires_at: datetime
    accepted_unknown_charge: Literal[True]
    reason: str = Field(min_length=20, max_length=2000)
    idempotency_key: str = Field(min_length=1, max_length=128)

    _utc = field_validator("expires_at")(utc)

    @field_validator("reason")
    @classmethod
    def plain_reason(cls, value):
        if value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("A trimmed plain-text reconciliation reason is required")
        return value

    @field_validator("maximum_combined_cost_usd")
    @classmethod
    def bounded_total(cls, value):
        if not 0 < Decimal(value) <= 1000:
            raise ValueError("A bounded positive combined authorization is required")
        return value


class CharacterReplacementInput(StrictModel):
    reconciliation_id: UUID
    offer_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)


class ReservedCharacterInput(StrictModel):
    schema_version: Literal[1] = 1
    model: Literal["gemini-3.1-flash-image"]
    character: CharacterConfig
    direction: str | None
    policy_hash: Digest
    request_hash: Digest
    character_config_version_id: UUID
    visual_config_version_id: UUID


class CustomerCharacterOffer(StrictModel):
    status: Literal["OWNER_INCLUDED", "PRICING_NOT_CONFIGURED", "UNAVAILABLE"]
    offer_id: UUID | None
    customer_price_cents: Literal[0] | None
    currency: Literal["USD"] = "USD"
    label: str


class CustomerCharacterDependencies(StrictModel):
    import_available: Literal[True] = True
    generation_available: bool
    angle_library_available: Literal[False] = False
    notice: str
    offer: CustomerCharacterOffer


class CustomerCharacterCollection(StrictModel):
    schema_version: Literal[2] = 2
    runs: list[CustomerCharacterRun]
    dependencies: CustomerCharacterDependencies
