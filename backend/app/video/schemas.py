from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.media.schemas import Digest, Money
from app.models.schemas import OpportunityResearch, StrictModel

PlainText = Annotated[str, StringConstraints(min_length=1, max_length=250)]


class VideoBrief(StrictModel):
    schema_version: Literal[1] = 1
    audience: PlainText
    objective: PlainText
    angle: str = Field(max_length=500)
    language: str = Field(min_length=2, max_length=20)
    target_duration_seconds: int = Field(ge=5, le=60)
    disclosure: str = Field(min_length=1, max_length=500)
    uncertainty: list[str] = Field(max_length=50)
    opportunity_context: OpportunityResearch | None = None


class SpokenBlock(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{0,49}$")
    role: Literal["HOOK", "BODY", "TAKEAWAY", "CTA", "DISCLOSURE"]
    kind: Literal["FACT", "CREATIVE"]
    text: str = Field(min_length=1, max_length=2000)
    fact_ids: list[UUID] = Field(max_length=1)

    @model_validator(mode="after")
    def references(self):
        if (self.kind == "FACT") != bool(self.fact_ids):
            raise ValueError("Every fact needs one exact reference; creative text has none")
        if self.role == "DISCLOSURE" and self.kind != "CREATIVE":
            raise ValueError("Disclosure is a separate creative identity statement")
        if self.text != self.text.strip() or any(ord(c) < 32 for c in self.text):
            raise ValueError("Spoken blocks must contain trimmed plain text")
        return self


class Shot(StrictModel):
    block_id: str
    kind: Literal["PRESENTER", "FACT_CARD"]
    purpose: str = Field(min_length=1, max_length=250)
    overlay_text: str | None = Field(default=None, max_length=2000)


class VideoScriptProposal(StrictModel):
    schema_version: Literal[2] = 2
    language: str = Field(min_length=2, max_length=20)
    text: str = Field(min_length=1, max_length=5000)
    disclosure: str = Field(min_length=1, max_length=500)
    blocks: list[SpokenBlock] = Field(min_length=5, max_length=10)
    shots: list[Shot] = Field(min_length=5, max_length=10)

    @model_validator(mode="after")
    def assembly(self):
        ids = [b.id for b in self.blocks]
        if len(set(ids)) != len(ids) or [s.block_id for s in self.shots] != ids:
            raise ValueError("Each spoken block requires one ordered, unique shot")
        if self.text != "\n".join(b.text for b in self.blocks):
            raise ValueError("Narration must equal the exact ordered spoken blocks")
        disclosures = [b for b in self.blocks if b.role == "DISCLOSURE"]
        if len(disclosures) != 1 or disclosures[0] != self.blocks[-1]:
            raise ValueError("Exactly one spoken disclosure must end the script")
        if disclosures[0].text != self.disclosure:
            raise ValueError("Spoken and visible disclosure must match")
        if (
            self.blocks[0].role != "HOOK"
            or any(
                sum(b.role == role for b in self.blocks) != 1
                for role in ("HOOK", "TAKEAWAY", "CTA")
            )
            or not any(b.role == "BODY" and b.kind == "FACT" for b in self.blocks)
        ):
            raise ValueError("One opening, sourced body, takeaway and CTA are required")
        for block, shot in zip(self.blocks, self.shots, strict=True):
            if shot.kind == "FACT_CARD" and (
                block.kind != "FACT" or shot.overlay_text != block.text
            ):
                raise ValueError("Fact cards must preserve the complete exact evidence text")
            if shot.kind == "PRESENTER" and shot.overlay_text is not None:
                raise ValueError("Presenter shots do not add unchecked overlay claims")
        return self


class VideoFinding(StrictModel):
    code: str
    message: str
    field: str | None = None


class VideoValidation(StrictModel):
    status: Literal["PASS", "BLOCKED", "REVISION_REQUIRED"]
    findings: list[VideoFinding]
    estimated_duration_seconds: float
    creative_review_required: list[str]
    notice: str


class PlanPayload(StrictModel):
    schema_version: Literal[1] = 1
    brief: VideoBrief
    script: VideoScriptProposal
    validation: VideoValidation


class CustomerPlanRequest(StrictModel):
    idempotency_key: str = Field(min_length=1, max_length=128)
    audience: PlainText
    objective: PlainText
    angle: str = Field(default="", max_length=500)
    target_duration_seconds: int = Field(default=30, ge=5, le=60)
    allow_model_spend: bool = False
    model_policy_id: UUID | None = None
    proposal: VideoScriptProposal | None = None

    @model_validator(mode="after")
    def plain_inputs(self):
        for value in (self.audience, self.objective, self.angle):
            if value != value.strip() or any(ord(c) < 32 for c in value):
                raise ValueError("Brief values must be trimmed plain text")
        return self


class PlanRequest(CustomerPlanRequest):
    # Private execution receipt; the customer API never accepts this budget.
    model_policy_limit_usd: Money | None = None


class ScriptChecks(StrictModel):
    evidence: bool
    creative_is_non_factual: bool
    story: bool
    shot_plan: bool
    disclosure: bool


class PlanDecision(StrictModel):
    plan_hash: Digest
    decision: Literal["APPROVE", "REJECT"]
    checks: ScriptChecks
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def attest(self):
        if self.decision == "APPROVE" and not all(self.checks.model_dump().values()):
            raise ValueError("Exact evidence, creative classification and craft review required")
        return self


class PrepareMedia(StrictModel):
    plan_hash: Digest
    profile_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
