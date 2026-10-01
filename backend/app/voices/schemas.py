"""Internal catalog contracts. Provider IDs and URLs are never browser authority."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.media_providers.schemas import Identifier, StrictModel, https_url

Text = Annotated[str, Field(min_length=1, max_length=200)]
Gender = Literal["male", "female", "neutral"]
Reason = Literal[
    "NATIVE_LANGUAGE_LABEL_MATCH",
    "NATIVE_LOCALE_LABEL_MATCH",
    "VERIFIED_LANGUAGE_MATCH",
    "LANGUAGE_LABEL_MATCH",
    "LOCALE_MATCH",
    "ACCENT_MATCH",
    "GENDER_PREFERENCE_MATCH",
    "STYLE_LABEL_MATCH",
    "EXISTING_ACCOUNT_VOICE",
    "STANDARD_RATE_FILTER",
    "NOTICE_PERIOD_REPORTED",
    "LANGUAGE_UNKNOWN",
    "PREVIEW_LANGUAGE_UNKNOWN",
    "GENERATION_ACCESS_UNKNOWN",
    "GENERATION_RATE_UNKNOWN",
    "PREMIUM_RATE",
    "NOTICE_PERIOD_UNKNOWN",
    "LIVE_MODERATION_UNKNOWN",
    "CATALOG_INCOMPLETE",
    "FEWER_THAN_THREE_MATCHES",
    "NO_LANGUAGE_MATCH",
]


def clean_text(value: str) -> str:
    if value != value.strip() or not value or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Expected bounded plain metadata")
    return value


def language_tag(value: str) -> str:
    if not re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}", value):
        raise ValueError("Expected a language tag")
    return value


def safe_preview_url(value: str | None) -> str | None:
    if value is None:
        return None
    # This validates syntax only. The private preview service must validate exact
    # storage hosts, DNS, path, byte bounds and media before fetching without auth.
    return https_url(value)


class VerifiedLanguage(StrictModel):
    language: Text
    model_id: Identifier | None = None
    accent: Text | None = None
    locale: Text | None = None
    preview_url: str | None = Field(default=None, repr=False)

    _preview = field_validator("preview_url")(safe_preview_url)


class VoiceMetadata(StrictModel):
    schema_version: Literal[1] = 1
    provider: Literal["elevenlabs"] = "elevenlabs"
    voice_id: Identifier = Field(repr=False)
    public_owner_id: Identifier | None = Field(default=None, repr=False)
    source: Literal["ACCOUNT", "SHARED"]
    name: Text
    description: str | None = Field(default=None, max_length=2000)
    language: Text | None = None
    locale: Text | None = None
    accent: Text | None = None
    gender: Gender | None = None
    styles: list[Text] = Field(default_factory=list, max_length=8)
    category: Text | None = None
    verified_languages: list[VerifiedLanguage] = Field(default_factory=list, max_length=256)
    preview_url: str | None = Field(default=None, repr=False)
    premium: Literal["STANDARD", "PREMIUM", "UNKNOWN"] = "UNKNOWN"
    # A provider reward rate has undocumented units here and is not a USD quote
    # or a plan-independent credit multiplier. Maintenance pins generation USD.
    reported_rate: Decimal | None = Field(default=None, ge=0, le=1000000)
    notice_period_days: int | None = Field(default=None, ge=0, le=730)
    available_for_tiers: list[Text] | None = Field(default=None, max_length=30)
    free_users_allowed: bool | None = None
    live_moderation_enabled: bool | None = None
    safety_control: Text | None = None
    availability: Literal["AVAILABLE", "UNAVAILABLE", "UNKNOWN"] = "UNKNOWN"
    disable_at_unix: int | None = Field(default=None, ge=0, le=253402300799)

    _preview = field_validator("preview_url")(safe_preview_url)
    _text = field_validator("name", "language", "locale", "accent", "category", "safety_control")(
        lambda value: clean_text(value) if value is not None else None
    )

    @field_validator("description")
    @classmethod
    def plain_description(cls, value: str | None) -> str | None:
        if value is not None and any(
            (ord(c) < 32 and c not in "\r\n\t") or ord(c) == 127 for c in value
        ):
            raise ValueError("Expected bounded plain description")
        return value


class VoiceSearch(StrictModel):
    language: str = Field(min_length=2, max_length=35)
    accent: Text | None = None
    gender: Gender | None = None
    search: Text | None = None

    _language = field_validator("language")(language_tag)
    _text = field_validator("accent", "search")(
        lambda value: clean_text(value) if value is not None else None
    )


class VoicePreference(StrictModel):
    language: str = Field(min_length=2, max_length=35)
    locale: str | None = Field(default=None, min_length=2, max_length=35)
    accent: Text | None = None
    gender: Gender | None = None
    styles: list[Text] = Field(default_factory=list, max_length=8)
    model_id: Literal["eleven_multilingual_v2", "eleven_v3"] = "eleven_multilingual_v2"
    provider_tier: Text | None = None
    allow_premium: bool = False

    _language = field_validator("language")(language_tag)
    _locale = field_validator("locale")(
        lambda value: language_tag(value) if value is not None else None
    )
    _text = field_validator("accent", "provider_tier")(
        lambda value: clean_text(value) if value is not None else None
    )

    @field_validator("styles")
    @classmethod
    def valid_styles(cls, value: list[str]) -> list[str]:
        for item in value:
            clean_text(item)
        if len({item.casefold() for item in value}) != len(value):
            raise ValueError("Style preferences must be distinct")
        return value

    @model_validator(mode="after")
    def matching_locale(self):
        if self.locale and self.locale.split("-")[0] != self.language.split("-")[0]:
            raise ValueError("Locale must match the requested language")
        return self


class CatalogResult(StrictModel):
    schema_version: Literal[1] = 1
    voices: list[VoiceMetadata] = Field(max_length=2000)
    complete: bool
    observed_at: datetime
    request_ids: list[Identifier] = Field(default_factory=list, max_length=10)

    @field_validator("observed_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        offset = value.utcoffset()
        if offset is None or offset.total_seconds() != 0:
            raise ValueError("Catalog observation must be UTC")
        return value

    @model_validator(mode="after")
    def unique(self):
        if len({voice.voice_id for voice in self.voices}) != len(self.voices):
            raise ValueError("Catalog voices must be unique")
        return self


class VoiceRecommendation(StrictModel):
    voice: VoiceMetadata
    preview_url: str = Field(repr=False)
    preview_language: Text | None = None
    preview_match: Literal["EXACT", "UNKNOWN"]
    score: int = Field(ge=0, le=1000)
    reasons: list[Reason] = Field(min_length=1, max_length=12)
    warnings: list[Reason] = Field(default_factory=list, max_length=12)

    _preview = field_validator("preview_url")(safe_preview_url)


class VoiceShortlist(StrictModel):
    schema_version: Literal[1] = 1
    candidates: list[VoiceRecommendation] = Field(max_length=3)
    recommended_voice_id: Identifier | None = Field(default=None, repr=False)
    complete: bool
    warnings: list[Reason] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def default(self):
        expected = self.candidates[0].voice.voice_id if self.candidates else None
        if self.recommended_voice_id != expected:
            raise ValueError("Recommended default must be the first ranked candidate")
        return self
