"""Explicit fictional identity designs remain coherent without demographic inference."""

from datetime import UTC, datetime
from itertools import product
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_community_unit import character_config

from app.studio.onboarding import _DIRECTIONS, build_onboarding_drafts
from app.studio.schemas import CreateInfluencer, OnboardingDraftRequest, UpdateInfluencerIdentity
from app.voices import service
from app.voices.recommendations import recommend
from app.voices.schemas import CatalogResult, VoiceMetadata, VoicePreference
from app.voices.service import _preference


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def draft_request(**changes):
    return OnboardingDraftRequest.model_validate(
        {"category_id": "business", "language": "en", "tone": "CLEAR", "target_country": "IN"}
        | changes
    )


@pytest.mark.parametrize("category,language", list(product(_DIRECTIONS["en"], ("en", "es"))))
def test_india_identity_suggestions_are_local_editable_and_explicit(category, language):
    result = build_onboarding_drafts(draft_request(category_id=category, language=language))
    assert [(item.name, item.character_presentation) for item in result.suggestions] == [
        ("Arjun", "MASCULINE"),
        ("Ananya", "FEMININE"),
        ("Kiran", "NEUTRAL"),
    ]
    assert all(item.character_presentation is None for item in result.character_directions)
    assert all(
        "No ethnicity is inferred" in item.character_direction
        for item in result.character_directions
    )
    assert result.execution_mode == "MOCK"
    assert "provider" not in result.model_dump() and "cost" not in result.model_dump()


@pytest.mark.parametrize(
    "presentation,names",
    [
        ("MASCULINE", ["Arjun", "Aarav", "Rohan"]),
        ("FEMININE", ["Ananya", "Aditi", "Meera"]),
        ("NEUTRAL", ["Kiran", "Sai", "Devan"]),
    ],
)
def test_explicit_presentation_keeps_all_preview_choices_coherent(presentation, names):
    result = build_onboarding_drafts(draft_request(character_presentation=presentation))
    assert [item.name for item in result.suggestions] == names
    assert all(item.character_presentation == presentation for item in result.suggestions)
    assert all(item.character_presentation == presentation for item in result.character_directions)


def test_editing_a_name_does_not_classify_it_or_override_selected_presentation():
    result = build_onboarding_drafts(draft_request(name="Alex", character_presentation="FEMININE"))
    assert all(
        item.name == "Alex" and item.character_presentation == "FEMININE"
        for item in result.suggestions
    )


@pytest.mark.parametrize("presentation", ["male", "UNKNOWN", " FEMININE", 1, {"gender": "male"}])
def test_unknown_or_untyped_presentation_is_rejected(presentation):
    with pytest.raises(ValidationError):
        draft_request(character_presentation=presentation)
    with pytest.raises(ValidationError):
        CreateInfluencer.model_validate(
            {
                "idempotency_key": "identity-unit",
                "name": "Arjun",
                "category_id": "business",
                "language": "en",
                "tone": "CLEAR",
                "audience": ["Business owners"],
                "objective": "Explain useful ideas.",
                "character_presentation": presentation,
            }
        )


def test_legacy_creation_hash_omits_unknown_presentation():
    data = CreateInfluencer.model_validate(
        {
            "idempotency_key": "legacy",
            "name": "Alex",
            "category_id": "business",
            "language": "en",
            "tone": "CLEAR",
            "audience": ["Readers"],
            "objective": "Explain useful ideas.",
        }
    )
    assert data.character_presentation is None
    assert "character_presentation" not in data.model_dump(exclude_none=True)


def metadata(identifier, gender, locale="en-IN"):
    return VoiceMetadata(
        voice_id=identifier,
        source="SHARED",
        name=identifier,
        language="en",
        locale=locale,
        gender=gender,
        premium="STANDARD",
        preview_url="https://storage.googleapis.com/eleven-public-prod/test.mp3",
    )


@pytest.mark.parametrize(
    "presentation,gender", [("MASCULINE", "male"), ("FEMININE", "female"), ("NEUTRAL", "neutral")]
)
def test_saved_presentation_becomes_explicit_voice_preference(presentation, gender):
    result = _preference("en", "IN", "clear", "calm", [], presentation)
    assert result.gender == gender and result.locale == "en-IN"


@pytest.mark.parametrize("gender", ["male", "female", "neutral"])
def test_presentation_is_a_hard_gate_before_locale_ranking(gender):
    voices = [
        metadata("matching", gender, "en-US"),
        metadata("opposite", "female" if gender != "female" else "male"),
        metadata("unknown", None),
    ]
    result = recommend(
        CatalogResult(voices=voices, complete=True, observed_at=datetime.now(UTC)),
        VoicePreference(language="en", locale="en-IN", gender=gender),
    )
    assert [item.voice.voice_id for item in result.candidates] == ["matching"]
    assert "GENDER_PREFERENCE_MATCH" in result.candidates[0].reasons


def test_unknown_voice_gender_cannot_fill_explicit_character_selection():
    result = recommend(
        CatalogResult(
            voices=[metadata("unknown", None)], complete=True, observed_at=datetime.now(UTC)
        ),
        VoicePreference(language="en", gender="male"),
    )
    assert result.candidates == [] and result.recommended_voice_id is None


def test_country_and_style_words_do_not_infer_presentation():
    preference = _preference(
        "en", "IN", "masculine calm", "male friendly", [metadata("Monika", "female")]
    )
    assert preference.gender is None
    result = recommend(
        CatalogResult(
            voices=[metadata("Monika", "female")], complete=True, observed_at=datetime.now(UTC)
        ),
        preference,
    )
    assert "GENDER_PREFERENCE_MATCH" not in result.candidates[0].reasons


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " Alex"},
        {"name": ""},
        {"name": "Alex\n"},
        {"character_direction": ""},
        {"character_direction": "x" * 501},
        {"character_direction": "new\nidentity"},
        {"character_presentation": None},
        {"configuration_version_id": "not-a-uuid"},
    ],
)
def test_identity_correction_requires_exact_pins_and_bounded_design(changes):
    payload = {
        "configuration_version_id": uuid4(),
        "visual_config_version_id": uuid4(),
        "name": "Arjun",
        "character_presentation": "MASCULINE",
    } | changes
    with pytest.raises(ValidationError):
        UpdateInfluencerIdentity.model_validate(payload)


def test_legacy_character_config_has_no_inferred_presentation():
    config = character_config()
    assert config.character_presentation is None
    assert character_config(character_presentation="FEMININE").character_presentation == "FEMININE"


def test_unknown_character_voice_options_explain_unconfirmed_identity(monkeypatch):
    config_id, creator_id, catalog_id = uuid4(), uuid4(), uuid4()
    creator = SimpleNamespace(
        id=creator_id,
        language="en",
        character_config_version_id=config_id,
        visual_config_version_id=None,
    )
    config = character_config().model_dump()
    catalog = CatalogResult(
        voices=[metadata("Monika", "female")], complete=True, observed_at=datetime.now(UTC)
    )
    shortlist = recommend(catalog, VoicePreference(language="en"))
    monkeypatch.setattr(
        service, "_shortlist", lambda *args: (creator, {"id": catalog_id}, [], shortlist)
    )
    repo = SimpleNamespace(
        one=lambda *args, **kwargs: {"payload": config}, all=lambda *args, **kwargs: []
    )
    result = service.options(repo, creator_id)
    assert "language and style only" in result.notice
    assert any("not a confirmed identity match" in note for note in result.options[0].quality_notes)
    assert not any("saved voice preference" in reason for reason in result.options[0].reasons)
