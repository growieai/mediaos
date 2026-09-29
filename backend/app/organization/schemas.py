from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.models.schemas import StrictModel
from app.studio.schemas import CategoryID

Label = Annotated[str, StringConstraints(min_length=1, max_length=150)]


class EditorialProfile(StrictModel):
    schema_version: Literal[1] = 1
    category_ids: list[CategoryID] = Field(min_length=1, max_length=8)
    audience_segment_ids: list[UUID] = Field(default_factory=list, max_length=20)
    geography: list[Label] = Field(default_factory=list, max_length=10)
    topics: list[Label] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def distinct_plain_values(self):
        for items in (self.category_ids, self.audience_segment_ids, self.geography, self.topics):
            if len(set(items)) != len(items):
                raise ValueError("Profile choices must be unique")
        for item in [*self.geography, *self.topics]:
            if item != item.strip() or any(ord(c) < 32 or ord(c) == 127 for c in item):
                raise ValueError("Profile text must be trimmed plain text")
        return self


class SaveProfile(StrictModel):
    expected_version: int = Field(ge=0)
    profile: EditorialProfile


class AdoptResearchPolicy(StrictModel):
    template_mission_id: UUID
    template_policy_id: UUID
    expected_profile_version: int = Field(ge=0)


class ResearchRequest(StrictModel):
    influencer_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    topic: str = Field(default="", max_length=150)
    lookback_days: int = Field(default=7, ge=1, le=31)
    max_stories: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def plain_topic(self):
        if self.topic != self.topic.strip() or any(
            ord(c) < 32 or ord(c) == 127 for c in self.topic
        ):
            raise ValueError("Topic must be trimmed plain text")
        return self


class ProposalWorkflowRequest(StrictModel):
    # Exact proposal is the operation key. Replays always resume the same workflow.
    proposal_id: UUID


class AgentSkill(StrictModel):
    skill_id: str
    version: str
    agent: str
    responsibility: str
    outcome: str
    validator: str
    allowed_actions: list[str]
    kpis: list[str]
    execution: Literal["DETERMINISTIC", "GUARDED_WORKFLOW", "DEPENDENCY_REQUIRED"]


class AgentRegistry(StrictModel):
    schema_version: Literal[1] = 1
    autonomy: Literal["BOUNDED_HUMAN_APPROVAL"] = "BOUNDED_HUMAN_APPROVAL"
    notice: str = (
        "Agents prepare and validate work. Human content, visual and exact publishing approval, "
        "source evidence, tenant isolation and operating budgets cannot be overridden by the supervisor."
    )
    skills: list[AgentSkill]


class ProposalPayload(StrictModel):
    schema_version: Literal[1] = 1
    title: str
    reasons: list[str]
    next_action: Literal["CREATE_DRAFT", "ADD_TRUSTED_SOURCE", "REVIEW_EVIDENCE", "WAIT", "SKIP"]
    source_urls: list[str]
    score: float | None
    verification: Literal["VERIFIED", "BLOCKED", "NEEDS_INPUT"]
    notice: str


class PlannedSource(StrictModel):
    category_id: CategoryID
    source_definition_id: UUID
    source: str
    country: str
    enabled: Literal[True]


class SupervisorOutcome(StrictModel):
    schema_version: Literal[1] = 1
    sources: list[PlannedSource] = Field(max_length=16)
    input_requests: int = Field(ge=0, le=8)


class DiscoveryOutcome(StrictModel):
    schema_version: Literal[1] = 1
    ingestion_id: UUID
    status: Literal["SUCCEEDED"]


class SelectedDecision(StrictModel):
    decision_id: UUID
    score: float = Field(ge=0, le=100)


class EditorialOutcome(StrictModel):
    schema_version: Literal[1] = 1
    decisions: list[SelectedDecision] = Field(max_length=10)


class ValidatorOutcome(StrictModel):
    schema_version: Literal[1] = 1
    proposal_count: int = Field(ge=0, le=30)
