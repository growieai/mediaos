"""Versioned metadata matching. Recommendations grant no billing or consent."""

import re

from .schemas import (
    CatalogResult,
    Reason,
    VoiceMetadata,
    VoicePreference,
    VoiceRecommendation,
    VoiceShortlist,
)

RECOMMENDATION_VERSION = "voice-metadata-shortlist-v2"
_LANGUAGES = {
    "english": "en",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "italian": "it",
    "portuguese": "pt",
    "hindi": "hi",
}


def language_code(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.casefold()
    if normalized in _LANGUAGES:
        return _LANGUAGES[normalized]
    return (
        normalized.split("-")[0]
        if re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}", normalized)
        else None
    )


def _same(left: str | None, right: str | None) -> bool:
    return bool(left and right and left.casefold() == right.casefold())


def _words(value: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", value.casefold()))


def _candidate(
    voice: VoiceMetadata, preference: VoicePreference, catalog: CatalogResult
) -> VoiceRecommendation | None:
    # Presentation is explicit versioned creator data, never guessed from names,
    # country or portraits. A better locale score cannot override this gate.
    if preference.gender is not None and voice.gender != preference.gender:
        return None
    if (
        voice.availability == "UNAVAILABLE"
        or voice.safety_control not in (None, "NONE")
        or voice.live_moderation_enabled is True
    ):
        return None
    if (
        voice.disable_at_unix is not None
        and voice.disable_at_unix <= catalog.observed_at.timestamp()
    ):
        return None
    if voice.premium == "PREMIUM" and not preference.allow_premium:
        return None
    if preference.provider_tier:
        if voice.available_for_tiers is not None and preference.provider_tier.casefold() not in {
            tier.casefold() for tier in voice.available_for_tiers
        }:
            return None
        # The API Voice Library is unavailable to free-tier accounts. Metadata
        # free_users_allowed is not an exception to that API restriction.
        if preference.provider_tier.casefold() == "free" and (
            voice.source == "SHARED" or voice.free_users_allowed is False
        ):
            return None
    language = language_code(preference.language)
    verified = [
        entry
        for entry in voice.verified_languages
        if language_code(entry.language) == language and entry.model_id == preference.model_id
    ]
    label_language = language_code(voice.language)
    if not verified and label_language not in (None, language):
        return None
    if not verified and label_language is None:
        # Unknown labels are preserved in the catalog, not used to fill a
        # language-specific shortlist with invented support.
        return None
    # The provider's primary language label is a stronger selection signal than
    # multilingual model support. It does not establish nationality, ethnicity,
    # or human-verified pronunciation. Separate score bands keep all primary
    # label matches ahead of multilingual fallbacks, even with every secondary
    # preference bonus (at most 200 points). A primary locale match adds 300,
    # keeping it ahead of other primary locales within the same language.
    native_label_match = label_language == language
    reasons: list[Reason] = ["VERIFIED_LANGUAGE_MATCH" if verified else "LANGUAGE_LABEL_MATCH"]
    if native_label_match:
        reasons.insert(0, "NATIVE_LANGUAGE_LABEL_MATCH")
    warnings: list[Reason] = ["GENERATION_RATE_UNKNOWN"]
    score = (450 if verified else 400) if native_label_match else 100
    if native_label_match and _same(preference.locale, voice.locale):
        score += 300
        reasons.append("NATIVE_LOCALE_LABEL_MATCH")
    matching_previews = sorted(
        (entry for entry in verified if entry.preview_url),
        key=lambda entry: (
            not _same(entry.locale, preference.locale),
            not _same(entry.accent, preference.accent),
            entry.preview_url or "",
        ),
    )
    selected = matching_previews[0] if matching_previews else None
    preview = selected.preview_url if selected else voice.preview_url
    if not preview:
        return None
    if not selected:
        warnings.append("PREVIEW_LANGUAGE_UNKNOWN")
    if _same(preference.locale, selected.locale if selected else voice.locale):
        score += 80
        reasons.append("LOCALE_MATCH")
    if _same(preference.accent, selected.accent if selected else voice.accent):
        score += 40
        reasons.append("ACCENT_MATCH")
    if preference.gender and preference.gender == voice.gender:
        score += 20
        reasons.append("GENDER_PREFERENCE_MATCH")
    metadata_words = _words(" ".join(voice.styles))
    styles_matched = sum(
        bool(_words(style)) and _words(style) <= metadata_words for style in preference.styles
    )
    if styles_matched:
        score += min(styles_matched, 8) * 5
        reasons.append("STYLE_LABEL_MATCH")
    if voice.source == "ACCOUNT":
        score += 10
        reasons.append("EXISTING_ACCOUNT_VOICE")
    if voice.premium == "STANDARD":
        score += 10
        reasons.append("STANDARD_RATE_FILTER")
    elif voice.premium == "PREMIUM":
        warnings.append("PREMIUM_RATE")
    if voice.notice_period_days is not None:
        reasons.append("NOTICE_PERIOD_REPORTED")
    else:
        warnings.append("NOTICE_PERIOD_UNKNOWN")
    if voice.availability == "UNKNOWN":
        warnings.append("GENERATION_ACCESS_UNKNOWN")
    if voice.live_moderation_enabled is None:
        warnings.append("LIVE_MODERATION_UNKNOWN")
    return VoiceRecommendation(
        voice=voice,
        preview_url=preview,
        preview_language=selected.language if selected else None,
        preview_match="EXACT" if selected else "UNKNOWN",
        score=score,
        reasons=reasons,
        warnings=warnings,
    )


def recommend(catalog: CatalogResult, preference: VoicePreference) -> VoiceShortlist:
    """Return at most three genuine matches, with a stable default and no I/O."""
    # Revalidate constructed/copied objects before they influence a shortlist.
    catalog = CatalogResult.model_validate(catalog.model_dump())
    preference = VoicePreference.model_validate(preference.model_dump())
    candidates = [
        result
        for voice in catalog.voices
        if (result := _candidate(voice, preference, catalog)) is not None
    ]
    candidates.sort(
        key=lambda candidate: (
            -candidate.score,
            candidate.voice.name.casefold(),
            candidate.voice.voice_id,
        )
    )
    warnings: list[Reason] = []
    if not catalog.complete:
        warnings.append("CATALOG_INCOMPLETE")
    if len(candidates) < 3:
        warnings.append("FEWER_THAN_THREE_MATCHES")
    if not candidates:
        warnings.append("NO_LANGUAGE_MATCH")
    return VoiceShortlist(
        candidates=candidates[:3],
        recommended_voice_id=candidates[0].voice.voice_id if candidates else None,
        complete=catalog.complete,
        warnings=warnings,
    )
