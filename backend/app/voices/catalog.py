"""Bounded, single-attempt ElevenLabs metadata GETs. No speech or voice creation."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast

import httpx
from pydantic import ConfigDict, Field, SecretStr, ValidationError, field_validator

from app.media_providers.http import ProviderError, Transport, credential, identifier, parse
from app.media_providers.schemas import Identifier, WireModel

from .schemas import CatalogResult, Gender, Text, VerifiedLanguage, VoiceMetadata, VoiceSearch

MAX_PAGES = 10
MAX_RESPONSE_BYTES = 2_000_000


class _Sharing(WireModel):
    public_owner_id: Identifier | None = None
    free_users_allowed: bool | None = None
    live_moderation_enabled: bool | None = None
    enabled_in_library: bool | None = None
    rate: Decimal | None = Field(default=None, ge=0, le=1000000)
    notice_period: int | None = Field(default=None, ge=0, le=730)
    disable_at_unix: int | None = Field(default=None, ge=0, le=253402300799)

    @field_validator("rate", mode="before")
    @classmethod
    def number(cls, value):
        if value is None:
            return None
        if type(value) not in (int, float):
            raise ValueError("Expected a provider JSON number")
        return Decimal(str(value))


class _VerifiedLanguage(VerifiedLanguage):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False, frozen=True)


class _Voice(_Sharing):
    voice_id: Identifier
    name: Text | None = None
    description: str | None = Field(default=None, max_length=2000)
    labels: dict[Text, Text] = Field(default_factory=dict, max_length=32)
    language: Text | None = None
    locale: Text | None = None
    accent: Text | None = None
    gender: Text | None = None
    descriptive: Text | None = None
    use_case: Text | None = None
    category: Text | None = None
    preview_url: str | None = Field(default=None, max_length=8192, repr=False)
    available_for_tiers: list[Text] | None = Field(default=None, max_length=30)
    verified_languages: list[_VerifiedLanguage] | None = Field(default=None, max_length=256)
    sharing: _Sharing | None = None
    safety_control: Text | None = None

    @field_validator(
        "name",
        "language",
        "locale",
        "accent",
        "gender",
        "descriptive",
        "use_case",
        "category",
        mode="before",
    )
    @classmethod
    def optional_label(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class _Page(WireModel):
    # Page zero may include additional default account voices (documented).
    voices: list[_Voice] = Field(max_length=200)
    has_more: bool
    next_page_token: str | None = Field(default=None, max_length=512, repr=False)


def _metadata(
    voice: _Voice, source: Literal["ACCOUNT", "SHARED"], standard_rate_filtered: bool
) -> VoiceMetadata:
    sharing = voice.sharing or _Sharing()
    gender = (voice.gender or voice.labels.get("gender", "")).casefold()
    style_values = [
        voice.descriptive,
        voice.use_case,
        voice.labels.get("description"),
        voice.labels.get("tone"),
        voice.labels.get("style"),
        voice.labels.get("use_case"),
    ]
    styles = list(dict.fromkeys(value for value in style_values if value))
    unavailable = voice.safety_control is not None and voice.safety_control != "NONE"
    if source == "SHARED" and (
        voice.enabled_in_library is False or sharing.enabled_in_library is False
    ):
        unavailable = True
    return VoiceMetadata(
        voice_id=voice.voice_id,
        public_owner_id=voice.public_owner_id or sharing.public_owner_id,
        source=source,
        name=voice.name or "Unnamed provider voice",
        description=voice.description,
        language=voice.language or voice.labels.get("language"),
        locale=voice.locale or voice.labels.get("locale"),
        accent=voice.accent or voice.labels.get("accent"),
        gender=cast(Gender, gender) if gender in {"male", "female", "neutral"} else None,
        styles=styles,
        category=voice.category,
        verified_languages=[
            VerifiedLanguage.model_validate(item.model_dump())
            for item in voice.verified_languages or []
        ],
        preview_url=voice.preview_url,
        # Every list request explicitly excludes custom rates. Numeric reward
        # rates still have unknown units and do not establish generation USD.
        premium="STANDARD" if standard_rate_filtered else "UNKNOWN",
        reported_rate=voice.rate if voice.rate is not None else sharing.rate,
        notice_period_days=voice.notice_period
        if voice.notice_period is not None
        else sharing.notice_period,
        available_for_tiers=voice.available_for_tiers,
        free_users_allowed=voice.free_users_allowed
        if voice.free_users_allowed is not None
        else sharing.free_users_allowed,
        live_moderation_enabled=voice.live_moderation_enabled
        if voice.live_moderation_enabled is not None
        else sharing.live_moderation_enabled,
        safety_control=voice.safety_control,
        availability="UNAVAILABLE" if unavailable else "UNKNOWN",
        disable_at_unix=voice.disable_at_unix
        if voice.disable_at_unix is not None
        else sharing.disable_at_unix,
    )


def normalize_voice(
    value: dict | _Voice,
    source: Literal["ACCOUNT", "SHARED"],
    *,
    standard_rate_filtered: bool = False,
    request_id: str | None = None,
) -> VoiceMetadata:
    """Normalize maintenance-captured metadata without any network request."""
    if source not in {"ACCOUNT", "SHARED"} or type(standard_rate_filtered) is not bool:
        raise ProviderError("INVALID_REQUEST")
    voice = parse(_Voice, value, request_id)
    try:
        return _metadata(voice, source, standard_rate_filtered)
    except (ValidationError, ValueError, TypeError):
        raise ProviderError("INVALID_OUTPUT", request_id=request_id) from None


class ElevenLabsVoiceCatalog:
    def __init__(self, api_key: SecretStr, *, transport: httpx.BaseTransport | None = None):
        self.api_key = api_key
        self.http = Transport("api.elevenlabs.io", transport)

    def _get(self, path: str, params: dict[str, str] | None = None):
        secret = credential(self.api_key)
        body, request_id = self.http.request(
            "GET",
            path,
            {"xi-api-key": secret},
            params=params,
            limit=MAX_RESPONSE_BYTES,
        )
        # Remote metadata must not persist a credential echo. Do not log body.
        encoded = json.dumps(body, ensure_ascii=False)
        encoded_secret = json.dumps(secret, ensure_ascii=False)
        if encoded_secret in encoded or (len(secret) >= 8 and encoded_secret[1:-1] in encoded):
            raise ProviderError("INVALID_OUTPUT", request_id=request_id)
        return body, request_id

    def account_voices(self) -> CatalogResult:
        params = {
            "page_size": "100",
            "include_total_count": "false",
            "include_custom_rates": "false",
            "include_live_moderated": "false",
        }
        voices: dict[str, VoiceMetadata] = {}
        request_ids, tokens = [], set()
        complete = False
        for _ in range(MAX_PAGES):
            body, request_id = self._get("/v2/voices", params)
            page = parse(_Page, body, request_id)
            if request_id:
                request_ids.append(request_id)
            for voice in page.voices:
                metadata = normalize_voice(
                    voice, "ACCOUNT", standard_rate_filtered=True, request_id=request_id
                )
                if metadata.voice_id in voices and voices[metadata.voice_id] != metadata:
                    raise ProviderError("INVALID_OUTPUT", request_id=request_id)
                voices[metadata.voice_id] = metadata
            if not page.has_more:
                complete = True
                break
            token = page.next_page_token
            if not token or token in tokens or any(ord(c) < 33 or ord(c) > 126 for c in token):
                raise ProviderError("INVALID_OUTPUT", request_id=request_id)
            tokens.add(token)
            params = {**params, "next_page_token": token}
        return CatalogResult(
            voices=list(voices.values()),
            complete=complete,
            observed_at=datetime.now(UTC),
            request_ids=request_ids,
        )

    def shared_voices(self, search: VoiceSearch) -> CatalogResult:
        search = parse(VoiceSearch, search.model_dump())
        params = {
            "page_size": "100",
            "language": search.language,
            "include_custom_rates": "false",
            "include_live_moderated": "false",
            "sort": "usage_character_count_1y",
        }
        for key in ("accent", "gender", "search"):
            value = getattr(search, key)
            if value is not None:
                params[key] = value
        voices: dict[str, VoiceMetadata] = {}
        request_ids = []
        complete = False
        for number in range(MAX_PAGES):
            body, request_id = self._get("/v1/shared-voices", {**params, "page": str(number)})
            page = parse(_Page, body, request_id)
            if request_id:
                request_ids.append(request_id)
            for voice in page.voices:
                metadata = normalize_voice(
                    voice, "SHARED", standard_rate_filtered=True, request_id=request_id
                )
                if metadata.voice_id in voices and voices[metadata.voice_id] != metadata:
                    raise ProviderError("INVALID_OUTPUT", request_id=request_id)
                voices[metadata.voice_id] = metadata
            if not page.has_more:
                complete = True
                break
        return CatalogResult(
            voices=list(voices.values()),
            complete=complete,
            observed_at=datetime.now(UTC),
            request_ids=request_ids,
        )

    def get_voice(self, voice_id: str) -> VoiceMetadata:
        voice_id = identifier(voice_id)
        body, request_id = self._get(f"/v1/voices/{voice_id}")
        voice = parse(_Voice, body, request_id)
        if voice.voice_id != voice_id:
            raise ProviderError("INVALID_OUTPUT", request_id=request_id)
        # An unfiltered individual GET cannot assert absence of custom rates.
        return normalize_voice(body, "ACCOUNT", request_id=request_id)
