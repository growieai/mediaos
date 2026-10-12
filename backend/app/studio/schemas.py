from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, field_validator, model_validator

from app.models.schemas import CharacterPresentation, ProductionIntent, StrictModel
from app.studio.countries import COUNTRY_CODES

Label = Annotated[str, StringConstraints(min_length=1, max_length=100)]
Objective = Annotated[str, StringConstraints(min_length=1, max_length=500)]
CategoryID = Literal[
    "business", "beauty", "food", "fitness", "technology", "travel", "education", "lifestyle"
]


class OnboardingDraftRequest(StrictModel):
    category_id: CategoryID
    language: Literal["en", "es"]
    tone: Literal["CLEAR", "WARM", "BOLD"]
    name: Label | None = None
    audience: list[Label] = Field(default_factory=list, max_length=8)
    target_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    character_presentation: CharacterPresentation | None = None

    @field_validator("target_country")
    @classmethod
    def known_country(cls, value: str | None) -> str | None:
        if value is not None and value not in COUNTRY_CODES:
            raise ValueError("Choose a valid ISO 3166-1 alpha-2 country")
        return value

    @model_validator(mode="after")
    def bounded_plain_text(self):
        values = [*self.audience, *([self.name] if self.name is not None else [])]
        if any(
            value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
            for value in values
        ):
            raise ValueError("Studio text must be trimmed plain text without control characters")
        if len(self.audience) != len(set(self.audience)):
            raise ValueError("Audience labels must be unique")
        return self


class OnboardingSuggestion(StrictModel):
    id: Literal["practical", "explainer", "community"]
    label: Label
    name: Label
    character_presentation: CharacterPresentation
    audience: list[Label] = Field(min_length=1, max_length=8)
    objective: Annotated[str, StringConstraints(min_length=10, max_length=500)]


class OnboardingCharacterDirection(StrictModel):
    id: Literal["everyday", "studio", "editorial"]
    label: Label
    description: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    character_direction: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    language: Literal["en", "es"]
    target_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None
    character_presentation: CharacterPresentation | None = None

    @model_validator(mode="after")
    def bounded_context(self):
        if self.target_country is not None and self.target_country not in COUNTRY_CODES:
            raise ValueError("Character country must be a valid ISO country")
        if any(
            value != value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value)
            for value in (self.label, self.description, self.character_direction)
        ):
            raise ValueError("Character directions must be trimmed plain text")
        return self


class OnboardingDrafts(StrictModel):
    schema_version: Literal[1] = 1
    execution_mode: Literal["MOCK"] = "MOCK"
    mode: Literal["MOCK"] = "MOCK"
    notice: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    suggestions: list[OnboardingSuggestion] = Field(min_length=3, max_length=3)
    character_directions: list[OnboardingCharacterDirection] | None = Field(
        default=None, min_length=3, max_length=3
    )

    @model_validator(mode="after")
    def distinct_directions(self):
        if {item.id for item in self.suggestions} != {"practical", "explainer", "community"}:
            raise ValueError("Draft directions must be distinct")
        if self.character_directions is not None:
            if {item.id for item in self.character_directions} != {
                "everyday",
                "studio",
                "editorial",
            }:
                raise ValueError("Character directions must be distinct")
            if (
                len(
                    {
                        (item.target_country, item.language, item.character_presentation)
                        for item in self.character_directions
                    }
                )
                != 1
            ):
                raise ValueError(
                    "Character directions must share the same audience and identity context"
                )
        return self


class SourceDraftRequest(StrictModel):
    influencer_id: UUID
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def plain_title(self):
        if self.title != self.title.strip() or any(
            ord(char) < 32 or ord(char) == 127 for char in self.title
        ):
            raise ValueError("Title must be trimmed plain text without control characters")
        return self


class SourceDraftMetadata(StrictModel):
    source_draft_policy: Literal["studio-source-draft-v1"] = "studio-source-draft-v1"


class SourceDraft(StrictModel):
    schema_version: Literal[1] = 1
    execution_mode: Literal["MOCK"] = "MOCK"
    mode: Literal["MOCK"] = "MOCK"
    notice: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    influencer_id: UUID
    mission_id: UUID
    language: Literal["en", "es"]
    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    publisher: Literal["Media OS draft assistant (mock)"] = "Media OS draft assistant (mock)"
    raw_content: Annotated[str, StringConstraints(min_length=1, max_length=100000)]
    source_type: Literal["GENERATED"] = "GENERATED"
    classification: Literal["INTERNAL"] = "INTERNAL"
    is_fixture: Literal[True] = True
    origin: Annotated[
        str, StringConstraints(pattern=r"^generated:studio-source-draft-v1:[0-9a-f]{64}$")
    ]
    metadata: SourceDraftMetadata = Field(default_factory=SourceDraftMetadata)


class CreateInfluencer(StrictModel):
    idempotency_key: Annotated[str, StringConstraints(min_length=1, max_length=128)]
    name: Label
    category_id: CategoryID
    language: Literal["en", "es"]
    tone: Literal["CLEAR", "WARM", "BOLD"]
    audience: list[Label] = Field(min_length=1, max_length=8)
    objective: Objective
    target_country: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] | None = None
    character_direction: Objective | None = None
    character_presentation: CharacterPresentation | None = None

    @field_validator("target_country")
    @classmethod
    def known_country(cls, value: str | None) -> str | None:
        if value is not None and value not in COUNTRY_CODES:
            raise ValueError("Choose a valid ISO 3166-1 alpha-2 country")
        return value

    @model_validator(mode="after")
    def bounded_plain_text(self):
        values = [
            self.name,
            self.objective,
            *self.audience,
            *([self.character_direction] if self.character_direction is not None else []),
        ]
        if any(
            value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
            for value in values
        ):
            raise ValueError("Studio text must be trimmed plain text without control characters")
        if len(self.audience) != len(set(self.audience)):
            raise ValueError("Audience labels must be unique")
        return self


class UpdateInfluencerIdentity(StrictModel):
    configuration_version_id: UUID
    visual_config_version_id: UUID
    name: Label
    character_presentation: CharacterPresentation
    character_direction: Objective | None = None

    @model_validator(mode="after")
    def bounded_identity_text(self):
        for value in (self.name, self.character_direction):
            if value is not None and (
                value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value)
            ):
                raise ValueError("Identity text must be trimmed plain text")
        return self


class ContentCategory(StrictModel):
    id: CategoryID
    name: str
    description: str
    accent: str


class CategoryCatalog(StrictModel):
    schema_version: Literal[1] = 1
    categories: list[ContentCategory]


class StudioInfluencer(StrictModel):
    id: UUID
    name: str
    category_id: CategoryID | None
    language: str
    tone: str
    audience: list[str]
    objective: str
    mission_id: UUID
    influencer_version_id: UUID
    character_config_version_id: UUID
    visual_config_version_id: UUID | None
    opportunity_discovery: bool
    portrait_available: bool
    created_at: datetime
    target_country: str | None = None
    character_presentation: CharacterPresentation | None = None


class CharacterSetup(StrictModel):
    status: Literal["REFERENCE_READY", "REFERENCE_REQUIRED"]
    visual_config_version_id: UUID | None
    reference_sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")] | None
    has_reference: bool
    angle_coverage: list[str]
    persona: str
    visual_policy: str
    direction: str | None
    character_presentation: CharacterPresentation | None = None

    @model_validator(mode="after")
    def reference_status_matches_saved_identity(self):
        if (self.status == "REFERENCE_READY") != self.has_reference:
            raise ValueError("Reference status must match checked saved bytes")
        if self.has_reference and (
            self.visual_config_version_id is None or self.reference_sha256 is None
        ):
            raise ValueError("A ready reference requires its exact visual version and hash")
        if not self.has_reference and self.angle_coverage:
            raise ValueError("Unusable references cannot claim angle coverage")
        return self


class VoiceSetup(StrictModel):
    status: Literal["CONFIGURED", "NOT_CONFIGURED"]
    current: bool
    profile_id: UUID | None
    voice_id: str | None
    model: str | None

    @model_validator(mode="after")
    def current_status_matches_binding(self):
        if (self.status == "CONFIGURED") != self.current:
            raise ValueError("Voice status must match its current visual binding")
        if self.current and (
            self.profile_id is None or self.voice_id is None or self.model is None
        ):
            raise ValueError("A configured voice requires its exact saved profile")
        return self


class ResearchSetup(StrictModel):
    status: Literal["READY", "CONFIGURATION_REQUIRED"]
    country: str | None
    notice: str


class SetupDependencies(StrictModel):
    character_generation_available: bool = False
    character_import_available: bool = False
    angle_library_available: Literal[False] = False
    voice_selection_available: bool = False
    live_media_enabled: bool
    elevenlabs_configured: bool
    heygen_configured: bool


class InfluencerSetup(StrictModel):
    schema_version: Literal[1] = 1
    influencer_id: UUID
    configuration_version_id: UUID
    target_country: str | None
    language: str
    character: CharacterSetup
    voice: VoiceSetup
    research: ResearchSetup
    dependencies: SetupDependencies


class InfluencerCatalog(StrictModel):
    schema_version: Literal[1] = 1
    creation_enabled: bool
    influencers: list[StudioInfluencer]


class StudioWorkflow(StrictModel):
    id: UUID
    influencer_id: UUID
    mission_id: UUID
    state: str
    title: str
    created_at: datetime
    updated_at: datetime
    asset_version_id: UUID | None
    research_version_id: UUID | None
    qa_report_id: UUID | None
    source_snapshot_id: UUID | None
    production_intent: ProductionIntent | None = None
    output_purpose: Literal["VIDEO_OUTLINE"] | None = None


class StudioCounts(StrictModel):
    influencers: int
    workflow_runs: int
    awaiting_approval: int


class StudioCapabilities(StrictModel):
    creator_creation_enabled: bool
    social_connect_enabled: bool
    social_publish_enabled: bool
    ai_mode: Literal["mock", "configured"]


class StudioOverview(StrictModel):
    schema_version: Literal[1] = 1
    tenant_id: UUID
    tenant_name: str
    counts: StudioCounts
    capabilities: StudioCapabilities
    workflows: list[StudioWorkflow]
