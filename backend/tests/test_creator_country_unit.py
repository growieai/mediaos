"""Country and optional appearance directions are configuration, never inferred identity."""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.studio.countries import COUNTRY_CODES
from app.studio.schemas import CharacterSetup, CreateInfluencer, VoiceSetup
from app.studio.setup import explicit_angles


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def payload(**changes):
    return {
        "idempotency_key": "country-unit",
        "name": "Alex",
        "category_id": "business",
        "language": "en",
        "tone": "CLEAR",
        "audience": ["Business owners"],
        "objective": "Explain sourced ideas clearly.",
    } | changes


@pytest.mark.parametrize("country", ["IN", "ES", "US", "GB", "AX", "BQ", "PS"])
def test_explicit_country_is_saved_without_inferring_language_or_appearance(country):
    data = CreateInfluencer.model_validate(payload(target_country=country))
    assert data.target_country == country and data.language == "en"
    assert data.character_direction is None


@pytest.mark.parametrize("country", ["ZZ", "UK", "EU", "es", "ESP", " ES", "ES\n", 1])
def test_country_must_be_known_iso2(country):
    with pytest.raises(ValidationError):
        CreateInfluencer.model_validate(payload(target_country=country))


def test_country_catalog_contains_unique_iso_choices():
    assert len(COUNTRY_CODES) == 249
    assert all(len(code) == 2 and code.isalpha() and code.isupper() for code in COUNTRY_CODES)


def test_legacy_optional_fields_are_omitted_from_creation_hash_payload():
    data = CreateInfluencer.model_validate(payload())
    assert data.model_dump(mode="json", exclude={"idempotency_key"}, exclude_none=True) == {
        key: value for key, value in payload().items() if key != "idempotency_key"
    }


@pytest.mark.parametrize("direction", ["", " leading", "trailing ", "\n", "A\tB", "A" * 501])
def test_direction_is_bounded_explicit_plain_text(direction):
    with pytest.raises(ValidationError):
        CreateInfluencer.model_validate(payload(character_direction=direction))


def test_character_direction_is_not_rewritten_or_classified():
    direction = "Fictional adult, warm brown skin, short curls, natural daylight."
    data = CreateInfluencer.model_validate(payload(character_direction=direction))
    assert data.character_direction == direction


@pytest.mark.parametrize(
    "metadata",
    [
        {},
        {"reference_sheet": "sheet.png"},
        {"angle_coverage": "FRONT"},
        {"angle_coverage": ["ANYTHING"]},
        {"angle_coverage": ["FRONT", "FRONT"]},
        {"angle_coverage": [{"label": "FRONT"}]},
    ],
)
def test_contact_sheet_or_unvalidated_tags_do_not_claim_angle_coverage(metadata):
    assert explicit_angles(metadata) == []


def test_only_explicit_known_angle_tags_are_returned():
    assert explicit_angles({"angle_coverage": ["FRONT", "LEFT_PROFILE"]}) == [
        "FRONT",
        "LEFT_PROFILE",
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "REFERENCE_READY"},
        {"angle_coverage": ["FRONT"]},
        {"reference_sha256": "fabricated"},
        {"status": "REFERENCE_READY", "has_reference": True},
    ],
)
def test_reference_setup_contract_cannot_claim_unchecked_or_unpinned_identity(changes):
    with pytest.raises(ValidationError):
        CharacterSetup.model_validate(
            {
                "status": "REFERENCE_REQUIRED",
                "visual_config_version_id": None,
                "reference_sha256": None,
                "has_reference": False,
                "angle_coverage": [],
                "persona": "Fictional creator",
                "visual_policy": "Abstract identity",
                "direction": None,
            }
            | changes
        )


@pytest.mark.parametrize(
    "changes",
    [{"status": "CONFIGURED"}, {"current": True}, {"status": "CONFIGURED", "current": True}],
)
def test_voice_setup_contract_cannot_claim_current_without_exact_profile(changes):
    with pytest.raises(ValidationError):
        VoiceSetup.model_validate(
            {
                "status": "NOT_CONFIGURED",
                "current": False,
                "profile_id": None,
                "voice_id": None,
                "model": None,
            }
            | changes
        )


def test_current_voice_setup_has_exact_saved_profile():
    profile_id = uuid4()
    assert (
        VoiceSetup(
            status="CONFIGURED",
            current=True,
            profile_id=profile_id,
            voice_id="saved-voice",
            model="eleven_multilingual_v2",
        ).profile_id
        == profile_id
    )
