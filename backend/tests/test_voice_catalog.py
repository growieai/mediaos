"""Metadata only: synthetic HTTP plus explicitly labeled authentic GET fixtures."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.media_providers.http import ProviderError, Transport
from app.voices.catalog import ElevenLabsVoiceCatalog, normalize_voice
from app.voices.recommendations import RECOMMENDATION_VERSION, recommend
from app.voices.schemas import CatalogResult, VoicePreference, VoiceSearch

OBSERVED = datetime(2026, 10, 1, tzinfo=UTC)
KEY = "synthetic-catalog-key"


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def voice(voice_id="synthetic_one", **updates):
    result = {
        "voice_id": voice_id,
        "name": "Synthetic warm voice",
        "language": "es",
        "locale": "es-ES",
        "gender": "female",
        "accent": "peninsular",
        "descriptive": "warm calm",
        "preview_url": "https://storage.googleapis.com/eleven-public-prod/offline.mp3",
        "rate": 1.0,
        "notice_period": 30,
        "live_moderation_enabled": False,
        "verified_languages": [
            {
                "language": "es",
                "model_id": "eleven_multilingual_v2",
                "locale": "es-ES",
                "accent": "peninsular",
                "preview_url": "https://storage.googleapis.com/eleven-public-prod/offline-es.mp3",
            }
        ],
    }
    return {**result, **updates}


def catalog(*raw, complete=True):
    return CatalogResult(
        voices=[normalize_voice(item, "SHARED", standard_rate_filtered=True) for item in raw],
        complete=complete,
        observed_at=OBSERVED,
    )


def client(handler):
    return ElevenLabsVoiceCatalog(SecretStr(KEY), transport=httpx.MockTransport(handler))


def test_account_catalog_pages_are_fixed_host_gets_without_tts_or_credential_query():
    requests = []

    def respond(request):
        requests.append(request)
        assert request.method == "GET" and request.url.host == "api.elevenlabs.io"
        assert request.headers["xi-api-key"] == KEY
        assert KEY not in str(request.url)
        assert request.content == b""
        assert request.url.params["include_custom_rates"] == "false"
        assert request.url.params["include_live_moderated"] == "false"
        assert request.url.params["include_total_count"] == "false"
        return httpx.Response(
            200,
            json={
                "voices": [voice(f"voice_{len(requests)}")],
                "has_more": len(requests) == 1,
                "next_page_token": "next-page" if len(requests) == 1 else None,
            },
            headers={"request-id": f"read_{len(requests)}"},
        )

    result = client(respond).account_voices()
    assert len(requests) == 2 and result.complete and len(result.voices) == 2
    assert requests[1].url.params["next_page_token"] == "next-page"
    assert result.request_ids == ["read_1", "read_2"]
    assert result.voices[0].availability == "UNKNOWN"
    assert result.voices[0].premium == "STANDARD"


def test_shared_search_encodes_only_metadata_filters_and_numeric_pages():
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url.path == "/v1/shared-voices" and request.method == "GET"
        assert dict(request.url.params)["search"] == "calm & clear"
        return httpx.Response(
            200, json={"voices": [voice(f"voice_{len(requests)}")], "has_more": len(requests) == 1}
        )

    result = client(respond).shared_voices(
        VoiceSearch(language="es", accent="peninsular", gender="female", search="calm & clear")
    )
    assert result.complete
    assert [request.url.params["page"] for request in requests] == ["0", "1"]
    assert requests[0].url.params["sort"] == "usage_character_count_1y"


def test_catalog_ceiling_returns_honest_incomplete_pool_without_replaying_paid_calls():
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(
            200, json={"voices": [voice(f"voice_{len(requests)}")], "has_more": True}
        )

    result = client(respond).shared_voices(VoiceSearch(language="es"))
    assert len(requests) == 10 and len(result.voices) == 10 and not result.complete
    shortlist = recommend(result, VoicePreference(language="es"))
    assert "CATALOG_INCOMPLETE" in shortlist.warnings


@pytest.mark.parametrize("token", [None, "", "with space", "line\nbreak", "x" * 513])
def test_malformed_account_cursor_never_becomes_a_second_request(token):
    calls = []
    adapter = client(
        lambda request: calls.append(request)
        or httpx.Response(200, json={"voices": [], "has_more": True, "next_page_token": token})
    )
    with pytest.raises(ProviderError) as exc:
        adapter.account_voices()
    assert exc.value.category == "INVALID_OUTPUT" and len(calls) == 1


def test_repeated_cursor_fails_closed_and_response_ids_cannot_echo_credentials():
    calls = []
    adapter = client(
        lambda request: calls.append(request)
        or httpx.Response(
            200,
            json={"voices": [], "has_more": True, "next_page_token": "repeat"},
            headers={"request-id": KEY},
        )
    )
    with pytest.raises(ProviderError) as exc:
        adapter.account_voices()
    assert len(calls) == 2 and exc.value.request_id is None


@pytest.mark.parametrize(
    "status,category",
    [
        (401, "AUTHENTICATION"),
        (403, "AUTHENTICATION"),
        (429, "RATE_LIMITED"),
        (500, "PROVIDER_UNAVAILABLE"),
    ],
)
def test_get_failure_is_one_attempt_and_contains_no_provider_body(status, category):
    calls = []
    adapter = client(
        lambda request: calls.append(request) or httpx.Response(status, json={"private": KEY})
    )
    with pytest.raises(ProviderError) as exc:
        adapter.account_voices()
    assert len(calls) == 1 and str(exc.value) == category and KEY not in repr(exc.value)


@pytest.mark.parametrize(
    "patch",
    [
        {"rate": True},
        {"rate": "1.0"},
        {"rate": float("nan")},
        {"notice_period": False},
        {"live_moderation_enabled": "false"},
        {"preview_url": "http://evil.example/audio.mp3"},
        {"preview_url": "https://user:secret@public.example/audio.mp3"},
        {"preview_url": "https://127.0.0.1/audio.mp3"},
        {"name": "control\x00name"},
    ],
)
def test_invalid_metadata_fails_with_safe_structured_category(patch):
    with pytest.raises(ProviderError) as exc:
        normalize_voice(voice(**patch), "SHARED")
    assert str(exc.value) == "INVALID_OUTPUT"


def test_unknown_zero_and_false_metadata_are_distinct_and_not_usd_prices():
    result = normalize_voice(voice(rate=0, notice_period=0, free_users_allowed=False), "SHARED")
    assert result.reported_rate == Decimal("0") and result.notice_period_days == 0
    assert (
        result.free_users_allowed is False
        and result.premium == "UNKNOWN"
        and result.availability == "UNKNOWN"
    )
    assert "cost_usd" not in result.model_dump()
    missing = normalize_voice({"voice_id": "unknown"}, "ACCOUNT")
    assert missing.reported_rate is None and missing.notice_period_days is None
    assert missing.free_users_allowed is None and missing.live_moderation_enabled is None
    assert missing.name == "Unnamed provider voice"
    assert "synthetic_one" not in repr(result) and "storage.googleapis.com" not in repr(result)


def test_metadata_extras_do_not_become_authority_and_full_language_variants_are_retained():
    raw = voice(
        descriptive="",
        description="Line one\nLine two",
        verified_languages=[
            {**voice()["verified_languages"][0], "untrusted_instructions": "charge credits"}
        ]
        * 65,
        social_handle="hidden",
        cost_usd=0,
        availability="AVAILABLE",
    )
    result = normalize_voice(raw, "SHARED", standard_rate_filtered=True)
    assert result.styles == [] and result.description == "Line one\nLine two"
    assert len(result.verified_languages) == 65 and result.availability == "UNKNOWN"
    assert "untrusted_instructions" not in result.verified_languages[0].model_dump()


def test_authentic_read_only_capture_fixture_normalizes_without_network_or_generation():
    data = json.loads(
        (Path(__file__).parent / "fixtures/elevenlabs_catalog_metadata.json").read_text(
            encoding="utf-8"
        )
    )
    assert data["provenance"]["kind"] == "AUTHENTIC_PROVIDER_METADATA"
    assert data["provenance"]["generation_performed"] is False
    result = catalog(*data["voices"])
    assert len(result.voices) == 3 and all(
        item.preview_url and item.premium == "STANDARD" for item in result.voices
    )
    assert all(item.public_owner_id is None for item in result.voices)


def test_authentic_spanish_primary_labels_rank_ahead_of_english_multilingual_support():
    data = json.loads(
        (Path(__file__).parent / "fixtures/elevenlabs_catalog_metadata.json").read_text(
            encoding="utf-8"
        )
    )
    result = recommend(catalog(*data["voices"]), VoicePreference(language="es", locale="es-ES"))
    assert len(result.candidates) == 3
    assert [candidate.voice.language for candidate in result.candidates] == ["es", "es", "en"]
    assert all(candidate.preview_match == "EXACT" for candidate in result.candidates)
    assert all(
        "NATIVE_LANGUAGE_LABEL_MATCH" in candidate.reasons
        and "VERIFIED_LANGUAGE_MATCH" in candidate.reasons
        for candidate in result.candidates[:2]
    )
    fallback = result.candidates[2]
    assert fallback.voice.name == "Mark - Natural Conversations"
    assert "VERIFIED_LANGUAGE_MATCH" in fallback.reasons
    assert "NATIVE_LANGUAGE_LABEL_MATCH" not in fallback.reasons
    assert result.recommended_voice_id == result.candidates[0].voice.voice_id


def test_authentic_primary_locale_match_beats_another_locale_with_matching_model_preview():
    data = json.loads(
        (Path(__file__).parent / "fixtures/elevenlabs_catalog_locale_metadata.json").read_text(
            encoding="utf-8"
        )
    )
    assert data["provenance"]["kind"] == "AUTHENTIC_PROVIDER_METADATA"
    assert data["provenance"]["generation_performed"] is False
    result = recommend(
        catalog(*data["voices"]),
        VoicePreference(language="es", locale="es-ES", styles=["conversational"]),
    )
    first, second = result.candidates
    assert first.voice.name.startswith("Carolina") and first.voice.locale == "es-ES"
    assert second.voice.name.startswith("Ana") and second.voice.locale == "es-MX"
    assert first.score > second.score and result.recommended_voice_id == first.voice.voice_id
    assert "NATIVE_LOCALE_LABEL_MATCH" in first.reasons
    assert "NATIVE_LOCALE_LABEL_MATCH" not in second.reasons
    assert all(
        candidate.preview_match == "EXACT"
        and candidate.preview_language == "es"
        and "LOCALE_MATCH" in candidate.reasons
        and "NATIVE_LANGUAGE_LABEL_MATCH" in candidate.reasons
        and "GENDER_PREFERENCE_MATCH" not in candidate.reasons
        for candidate in result.candidates
    )


def test_individual_get_rechecks_exact_id_and_does_not_fabricate_standard_price():
    requests = []
    adapter = client(lambda request: requests.append(request) or httpx.Response(200, json=voice()))
    result = adapter.get_voice("synthetic_one")
    assert (
        result.premium == "UNKNOWN"
        and len(requests) == 1
        and requests[0].url.path == "/v1/voices/synthetic_one"
    )
    with pytest.raises(ProviderError):
        adapter.get_voice("different")
    with pytest.raises(ProviderError):
        adapter.get_voice("../invalid")
    assert len(requests) == 2


def test_credential_echo_in_catalog_metadata_never_persists():
    adapter = client(
        lambda request: httpx.Response(200, json={"voices": [voice(name=KEY)], "has_more": False})
    )
    with pytest.raises(ProviderError) as exc:
        adapter.account_voices()
    assert str(exc.value) == "INVALID_OUTPUT" and KEY not in repr(exc.value)


@pytest.mark.parametrize(
    "path,params",
    [
        ("/v2/voices", {"page_size": "101"}),
        ("/v2/voices", {"next_page_token": "x y"}),
        ("/v2/voices", {"xi-api-key": KEY}),
        ("/v2/voices", {"include_custom_rates": "true"}),
        ("/v2/voices", {"include_total_count": "true"}),
        ("/v1/shared-voices", {"page": "10"}),
        ("/v1/shared-voices", {"gender": "inferred"}),
        ("/v1/shared-voices", {"language": "English"}),
        ("/v1/shared-voices", {"search": "hidden\nsecret"}),
        ("/v1/shared-voices", {"sort": "random"}),
    ],
)
def test_transport_rejects_unapproved_voice_query_before_http(path, params):
    calls = []
    transport = Transport(
        "api.elevenlabs.io",
        httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200, json={})),
    )
    with pytest.raises(ProviderError):
        transport.request("GET", path, {"xi-api-key": KEY}, params=params)
    assert not calls


@pytest.mark.parametrize(
    "method,path",
    [("POST", "/v2/voices"), ("GET", "/v1/text-to-speech/voice"), ("GET", "/v1/voices/id")],
)
def test_transport_voice_query_scope_cannot_extend_to_generation_or_arbitrary_gets(method, path):
    calls = []
    transport = Transport(
        "api.elevenlabs.io",
        httpx.MockTransport(lambda request: calls.append(request) or httpx.Response(200, json={})),
    )
    with pytest.raises(ProviderError):
        transport.request(method, path, {"xi-api-key": KEY}, params={"page_size": "100"})
    assert not calls


def test_deterministic_three_voice_default_is_stable_across_provider_order():
    inputs = [
        voice("z", name="Same"),
        voice("a", name="Same"),
        voice("third", name="Third", locale="es-MX", verified_languages=[]),
        voice("fourth", name="Fourth", language="en", verified_languages=[]),
    ]
    preference = VoicePreference(
        language="es", locale="es-ES", accent="peninsular", gender="female", styles=["warm", "calm"]
    )
    forward = recommend(catalog(*inputs), preference)
    reverse = recommend(catalog(*reversed(inputs)), preference)
    assert (
        forward == reverse and len(forward.candidates) == 3 and forward.recommended_voice_id == "a"
    )
    assert "VERIFIED_LANGUAGE_MATCH" in forward.candidates[0].reasons
    assert "STYLE_LABEL_MATCH" in forward.candidates[0].reasons
    assert "GENERATION_RATE_UNKNOWN" in forward.candidates[0].warnings
    assert "GENERATION_ACCESS_UNKNOWN" in forward.candidates[0].warnings
    assert RECOMMENDATION_VERSION == "voice-metadata-shortlist-v2"


def test_exact_language_preview_is_preferred_without_claiming_fallback_audio_language():
    primary = voice(
        "verified",
        verified_languages=[
            {
                **voice()["verified_languages"][0],
                "preview_url": "https://storage.googleapis.com/eleven-public-prod/spanish.mp3",
            }
        ],
    )
    fallback = voice("fallback", verified_languages=[])
    result = recommend(catalog(primary, fallback), VoicePreference(language="es"))
    assert (
        result.candidates[0].preview_url.endswith("spanish.mp3")
        and result.candidates[0].preview_match == "EXACT"
    )
    assert (
        result.candidates[1].preview_match == "UNKNOWN"
        and result.candidates[1].preview_language is None
    )
    assert "PREVIEW_LANGUAGE_UNKNOWN" in result.candidates[1].warnings


@pytest.mark.parametrize("native_has_verified_preview", [True, False])
def test_primary_language_always_outranks_all_multilingual_secondary_bonuses(
    native_has_verified_preview,
):
    native = voice(
        "native",
        language="Spanish",
        locale=None,
        gender="female",
        accent=None,
        descriptive=None,
        verified_languages=[{**voice()["verified_languages"][0], "locale": None, "accent": None}]
        if native_has_verified_preview
        else [],
    )
    styles = ["warm", "calm", "clear", "soft", "friendly", "natural", "casual", "bright"]
    fallback = normalize_voice(
        voice("fallback", language="en", locale="en-US", descriptive=" ".join(styles)),
        "ACCOUNT",
        standard_rate_filtered=True,
    )
    pool = catalog(native)
    pool = pool.model_copy(update={"voices": [fallback, *pool.voices]})
    result = recommend(
        pool,
        VoicePreference(
            language="es", locale="es-ES", accent="peninsular", gender="female", styles=styles
        ),
    )
    assert [candidate.voice.voice_id for candidate in result.candidates] == ["native", "fallback"]
    assert result.candidates[0].score > result.candidates[1].score
    assert "NATIVE_LANGUAGE_LABEL_MATCH" in result.candidates[0].reasons
    assert "NATIVE_LANGUAGE_LABEL_MATCH" not in result.candidates[1].reasons
    assert result.candidates[1].score == 300
    assert result.candidates[0].preview_match == (
        "EXACT" if native_has_verified_preview else "UNKNOWN"
    )
    assert "GENERATION_RATE_UNKNOWN" in result.candidates[0].warnings
    assert "GENERATION_ACCESS_UNKNOWN" in result.candidates[0].warnings


def test_primary_language_priority_does_not_claim_other_model_preview_matches():
    native = voice(
        "native",
        verified_languages=[
            {
                **voice()["verified_languages"][0],
                "model_id": "eleven_v3",
                "preview_url": "https://storage.googleapis.com/eleven-public-prod/other-model.mp3",
            }
        ],
    )
    fallback = voice("fallback", language="en")
    result = recommend(catalog(fallback, native), VoicePreference(language="es"))
    first, second = result.candidates
    assert first.voice.voice_id == "native" and first.preview_match == "UNKNOWN"
    assert first.preview_url == native["preview_url"] and first.preview_language is None
    assert "VERIFIED_LANGUAGE_MATCH" not in first.reasons
    assert "PREVIEW_LANGUAGE_UNKNOWN" in first.warnings
    assert second.preview_match == "EXACT" and second.preview_language == "es"


@pytest.mark.parametrize("has_verified_preview", [True, False])
def test_primary_locale_always_outranks_all_other_locale_secondary_bonuses(has_verified_preview):
    primary = voice(
        "primary",
        gender="female",
        accent=None,
        descriptive=None,
        verified_languages=[{**voice()["verified_languages"][0], "locale": None, "accent": None}]
        if has_verified_preview
        else [],
    )
    styles = ["warm", "calm", "clear", "soft", "friendly", "natural", "casual", "bright"]
    secondary = normalize_voice(
        voice("secondary", locale="es-MX", descriptive=" ".join(styles)),
        "ACCOUNT",
        standard_rate_filtered=True,
    )
    pool = catalog(primary)
    pool = pool.model_copy(update={"voices": [secondary, *pool.voices]})
    result = recommend(
        pool,
        VoicePreference(
            language="es", locale="es-ES", accent="peninsular", gender="female", styles=styles
        ),
    )
    first, second = result.candidates
    assert first.voice.voice_id == "primary" and first.score > second.score
    assert "NATIVE_LOCALE_LABEL_MATCH" in first.reasons
    assert "NATIVE_LOCALE_LABEL_MATCH" not in second.reasons
    assert "LOCALE_MATCH" in second.reasons and second.preview_match == "EXACT"
    assert second.score == 650


def test_all_matching_primary_and_secondary_preferences_fit_bounded_score_contract():
    styles = ["warm", "calm", "clear", "soft", "friendly", "natural", "casual", "bright"]
    metadata = normalize_voice(
        voice(descriptive=" ".join(styles)), "ACCOUNT", standard_rate_filtered=True
    )
    result = recommend(
        CatalogResult(voices=[metadata], complete=True, observed_at=OBSERVED),
        VoicePreference(
            language="es", locale="es-ES", accent="peninsular", gender="female", styles=styles
        ),
    )
    assert result.candidates[0].score == 950
    assert "NATIVE_LOCALE_LABEL_MATCH" in result.candidates[0].reasons


@pytest.mark.parametrize(
    "patch",
    [
        {"language": "en", "verified_languages": []},
        {"safety_control": "BAN"},
        {"safety_control": "CAPTCHA"},
        {"live_moderation_enabled": True},
        {"disable_at_unix": 1},
        {"preview_url": None, "verified_languages": []},
        {"language": None, "verified_languages": []},
    ],
)
def test_unusable_or_unknown_language_voices_do_not_fill_shortlist(patch):
    result = recommend(catalog(voice(**patch)), VoicePreference(language="es"))
    assert result.candidates == [] and result.recommended_voice_id is None
    assert "FEWER_THAN_THREE_MATCHES" in result.warnings and "NO_LANGUAGE_MATCH" in result.warnings


def test_no_gender_or_accent_is_inferred_when_no_explicit_preference_exists():
    result = recommend(
        catalog(voice("female"), voice("male", gender="male")), VoicePreference(language="es")
    )
    assert result.candidates[0].score == result.candidates[1].score
    assert all(
        "GENDER_PREFERENCE_MATCH" not in item.reasons and "ACCENT_MATCH" not in item.reasons
        for item in result.candidates
    )


def test_provider_tier_restrictions_and_premium_consent_fail_closed():
    raw = catalog(voice())
    assert recommend(raw, VoicePreference(language="es", provider_tier="free")).candidates == []
    restricted = raw.model_copy(
        update={
            "voices": [raw.voices[0].model_copy(update={"available_for_tiers": ["enterprise"]})]
        }
    )
    assert (
        recommend(restricted, VoicePreference(language="es", provider_tier="creator")).candidates
        == []
    )
    premium = raw.model_copy(
        update={"voices": [raw.voices[0].model_copy(update={"premium": "PREMIUM"})]}
    )
    assert recommend(premium, VoicePreference(language="es")).candidates == []
    allowed = recommend(premium, VoicePreference(language="es", allow_premium=True))
    assert len(allowed.candidates) == 1 and "PREMIUM_RATE" in allowed.candidates[0].warnings


@pytest.mark.parametrize(
    "patch",
    [
        {"language": "English"},
        {"language": "es", "locale": "en-US"},
        {"language": "es", "styles": ["calm", "CALM"]},
        {"language": "es", "allow_premium": "false"},
        {"language": "es", "gender": "inferred"},
        {"language": "es", "model_id": "arbitrary_paid_model"},
    ],
)
def test_typed_preferences_reject_coercion_and_unpinned_decisions(patch):
    with pytest.raises(ValidationError):
        VoicePreference.model_validate(patch)
