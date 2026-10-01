"""Maintenance-owned catalogue and public in-platform choice contracts."""

import hashlib
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator, model_validator

from app.media.schemas import Digest, MediaProfile, utc
from app.models.schemas import StrictModel
from app.voices.schemas import VoiceMetadata


def voice_key(voice: VoiceMetadata) -> str:
    return hashlib.sha256(f"{voice.provider}:{voice.voice_id}".encode()).hexdigest()


class CuratedVoice(StrictModel):
    metadata: VoiceMetadata
    profile: MediaProfile
    enabled: bool = True

    @model_validator(mode="after")
    def matched_rate_card(self):
        if self.metadata.voice_id != self.profile.voice_id:
            raise ValueError("Rate card must bind the exact voice")
        if self.enabled and (
            self.metadata.premium != "STANDARD"
            or self.metadata.availability == "UNAVAILABLE"
            or self.metadata.live_moderation_enabled is not False
            or self.metadata.language is None
        ):
            raise ValueError(
                "Only reviewed standard-rate, unmoderated, language-labelled voices are selectable"
            )
        return self


class CatalogImport(StrictModel):
    schema_version: Literal[1] = 1
    observed_at: datetime
    expires_at: datetime
    source_reference: str = Field(min_length=1, max_length=1000)
    maintenance_reason: str = Field(min_length=10, max_length=1000)
    voices: list[CuratedVoice] = Field(min_length=1, max_length=100)

    _utc = field_validator("observed_at", "expires_at")(utc)

    @model_validator(mode="after")
    def bounded(self):
        if not self.observed_at < self.expires_at <= self.observed_at + timedelta(days=7):
            raise ValueError("Catalogue expiry must be within seven days")
        if len({voice_key(v.metadata) for v in self.voices}) != len(self.voices):
            raise ValueError("Duplicate voice")
        return self


class VoiceSelection(StrictModel):
    catalog_version_id: UUID
    visual_config_version_id: UUID
    character_config_version_id: UUID
    voice_key: Digest


class VoiceOption(StrictModel):
    voice_key: Digest
    label: str
    description: str
    language: str
    accent: str | None
    preview_available: bool
    recommended: bool
    reasons: list[str]
    quality_notes: list[str]


class SavedSelection(StrictModel):
    voice_key: Digest
    label: str
    profile_id: UUID


class VoiceOptions(StrictModel):
    schema_version: Literal[1] = 1
    influencer_id: UUID
    character_config_version_id: UUID
    visual_config_version_id: UUID | None
    catalog_version_id: UUID | None
    available: bool
    notice: str | None
    recommended_voice_key: Digest | None
    selection: SavedSelection | None
    options: list[VoiceOption] = Field(max_length=3)
