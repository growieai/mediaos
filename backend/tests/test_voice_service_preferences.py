"""Saved voice and language drive metadata matching without demographic guesses."""

import pytest

from app.voices.schemas import VoiceMetadata
from app.voices.service import _preference


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def metadata():
    return [
        VoiceMetadata(
            voice_id="synthetic_voice",
            source="SHARED",
            name="Synthetic sample",
            styles=["conversational", "calm", "narrative"],
        )
    ]


def test_language_region_and_canonical_voice_are_used():
    result = _preference(
        "es-ES", None, "Práctica y clara", "Primary language: conversational Spanish.", metadata()
    )
    assert result.language == "es" and result.locale == "es-ES"
    assert result.styles == ["conversational"]
    assert result.gender is None and result.accent is None


def test_explicit_target_region_precedes_language_region():
    result = _preference("en-GB", "US", "calm", "narrative", metadata())
    assert result.locale == "en-US" and result.styles == ["calm", "narrative"]


def test_script_is_not_a_country_or_demographic_preference():
    result = _preference("zh-Hant", None, "unrelated prose", "unknown style", metadata())
    assert result.locale is None and result.styles == []
    assert result.gender is None and result.accent is None
