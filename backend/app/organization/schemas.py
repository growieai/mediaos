from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.models.schemas import ProductionIntent, RunResponse, StrictModel
from app.studio.schemas import CategoryID

Label = Annotated[str, StringConstraints(min_length=1, max_length=150)]
CreationMode = Literal["AUTO", "CEO"]
PreferredOutputFormat = Literal["VIDEO", "CAROUSEL"]


def validate_creation_intent(mode, output_format):
    if (mode is None) != (output_format is None):
        raise ValueError("Creation mode and preferred output format must be supplied together")


def validate_requested_intent(mode, output_format, expected_version, topic, topic_selection=None):
    validate_creation_intent(mode, output_format)
    if (mode is None) != (expected_version is None):
        raise ValueError("An explicit creation intent requires the expected profile version")
    if mode == "AUTO" and topic:
        raise ValueError("Auto mode selects the topic; do not supply a topic")
    if topic_selection is not None:
        if topic_selection != "SUGGESTIONS" or mode != "CEO" or topic:
            raise ValueError("Suggestions require explicit CEO intent and no chosen topic")
    elif mode == "CEO" and not topic:
        raise ValueError("CEO mode requires a chosen or entered topic")


class EditorialProfile(StrictModel):
    schema_version: Literal[1] = 1
    category_ids: list[CategoryID] = Field(min_length=1, max_length=8)
    audience_segment_ids: list[UUID] = Field(default_factory=list, max_length=20)
    geography: list[Label] = Field(default_factory=list, max_length=10)
    topics: list[Label] = Field(default_factory=list, max_length=10)
    # Optional extension: historical profiles retain their original payload and hash.
    creation_mode: CreationMode | None = None
    preferred_output_format: PreferredOutputFormat | None = None

    @model_validator(mode="after")
    def distinct_plain_values(self):
        validate_creation_intent(self.creation_mode, self.preferred_output_format)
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


class ConfigureResearchDefault(StrictModel):
    category_id: CategoryID
    country: str = Field(pattern=r"^[A-Z]{2}$")
    template_mission_id: UUID
    template_policy_id: UUID
    audience_segment_ids: list[UUID] = Field(min_length=1, max_length=20)
    expected_version: int = Field(ge=0)
    enabled: bool

    @model_validator(mode="after")
    def unique_audiences(self):
        if len(set(self.audience_segment_ids)) != len(self.audience_segment_ids):
            raise ValueError("Audience choices must be unique")
        return self


class ResearchRequest(StrictModel):
    influencer_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    topic: str = Field(default="", max_length=150)
    lookback_days: int = Field(default=7, ge=1, le=31)
    max_stories: int = Field(default=5, ge=1, le=10)
    creation_mode: CreationMode | None = None
    preferred_output_format: PreferredOutputFormat | None = None
    expected_profile_version: int | None = Field(default=None, ge=0)
    topic_selection: Literal["SUGGESTIONS"] | None = None

    @model_validator(mode="after")
    def plain_topic(self):
        validate_requested_intent(
            self.creation_mode,
            self.preferred_output_format,
            self.expected_profile_version,
            self.topic,
            self.topic_selection,
        )
        if self.topic != self.topic.strip() or any(
            ord(c) < 32 or ord(c) == 127 for c in self.topic
        ):
            raise ValueError("Topic must be trimmed plain text")
        return self


class ProposalWorkflowRequest(StrictModel):
    # Exact proposal is the operation key. Replays always resume the same workflow.
    proposal_id: UUID


class StoryGenerationRequest(StrictModel):
    creator_id: UUID
    idempotency_key: str = Field(min_length=1, max_length=128)
    topic: str = Field(default="", max_length=150)
    creation_mode: CreationMode | None = None
    preferred_output_format: PreferredOutputFormat | None = None
    expected_profile_version: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def plain_topic(self):
        validate_requested_intent(
            self.creation_mode,
            self.preferred_output_format,
            self.expected_profile_version,
            self.topic,
        )
        if self.topic != self.topic.strip() or any(
            ord(c) < 32 or ord(c) == 127 for c in self.topic
        ):
            raise ValueError("Topic must be trimmed plain text")
        return self


class StoryResearchRequest(ResearchRequest):
    # Server-selected and hashed into the immutable cycle request before any execution.
    execution_mode: Literal["DETERMINISTIC"] = "DETERMINISTIC"


class StoryBlocker(StrictModel):
    code: str = Field(min_length=1, max_length=80)
    message: str = Field(min_length=1, max_length=500)
    action: Literal[
        "ADD_SOURCE",
        "CONFIGURE_RESEARCH",
        "START_NEW_SEARCH",
        "RETRY",
        "REVIEW_CONTENT",
        "CONTACT_ADMIN",
        "CHECK_PLAN",
    ]
    retry_at: datetime | None = None


class ResearchCycleDetail(StrictModel):
    # The existing cycle envelope includes immutable, versioned skill payloads.
    schema_version: Literal[1] = 1
    cycle: dict[str, Any]
    proposals: list[dict[str, Any]]
    attempts: list[dict[str, Any]]
    ingestions: list[dict[str, Any]]
    audit: list[dict[str, Any]]


class StoryGenerationResult(StrictModel):
    schema_version: Literal[1] = 1
    status: Literal["READY_FOR_REVIEW", "NEEDS_INPUT", "RETRY_WAIT", "FAILED"]
    execution_mode: Literal["DETERMINISTIC"] = "DETERMINISTIC"
    # The pinned requested output, never the type of an already-produced asset.
    intent: ProductionIntent | None = None
    cycle: ResearchCycleDetail
    selected_proposal_id: UUID | None = None
    workflow: RunResponse | None = None
    blockers: list[StoryBlocker] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def ready_requires_reviewable_workflow(self):
        if (self.intent.model_dump(mode="json") if self.intent else None) != self.cycle.cycle.get(
            "intent"
        ):
            raise ValueError("Creation intent must match the persisted research request")
        if self.intent and str(self.intent.profile_id) != str(self.cycle.cycle.get("profile_id")):
            raise ValueError("Creation intent must belong to the pinned research profile")
        if self.workflow and self.workflow.production_intent != self.intent:
            raise ValueError("Workflow and story creation intent must match")
        if self.status == "READY_FOR_REVIEW" and (
            not self.workflow
            or self.workflow.state != "AWAITING_APPROVAL"
            or not self.selected_proposal_id
            or self.blockers
        ):
            raise ValueError("Ready requires an exact workflow awaiting human approval")
        if self.workflow and not self.selected_proposal_id:
            raise ValueError("A workflow must be associated with its selected proposal")
        return self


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
