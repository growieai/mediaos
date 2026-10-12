"""Typed intent contracts are offline and never imply generation or approval."""

import json
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.organization.schemas import (
    EditorialProfile,
    ResearchRequest,
    StoryGenerationRequest,
    StoryGenerationResult,
    StoryResearchRequest,
)
from app.organization.service import _profile_intent, cycle_request_payload


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def explicit_request(**changes):
    return {
        "creator_id": uuid4(),
        "idempotency_key": "intent-contract",
        "creation_mode": "AUTO",
        "preferred_output_format": "VIDEO",
        "expected_profile_version": 1,
        **changes,
    }


@pytest.mark.parametrize("mode", ["AUTO", "CEO"])
@pytest.mark.parametrize("output_format", ["VIDEO", "CAROUSEL"])
def test_explicit_intent_roundtrip(mode, output_format):
    request = StoryGenerationRequest.model_validate(
        explicit_request(
            creation_mode=mode,
            preferred_output_format=output_format,
            topic="A chosen topic" if mode == "CEO" else "",
        )
    )
    assert StoryGenerationRequest.model_validate_json(request.model_dump_json()) == request


@pytest.mark.parametrize(
    "changes",
    [
        {"creation_mode": "AUTONOMOUS"},
        {"preferred_output_format": "REEL"},
        {"creation_mode": None},
        {"preferred_output_format": None},
        {"expected_profile_version": None},
        {"expected_profile_version": -1},
        {"topic": "User instruction in Auto"},
        {"creation_mode": "CEO", "topic": ""},
        {"creation_mode": "CEO", "topic": " padded "},
        {"allow_model_spend": True},
        {"automatic_approval": True},
        {"provider_budget": 20},
        {"publish": True},
    ],
)
def test_intent_does_not_accept_invalid_modes_or_authorization(changes):
    with pytest.raises(ValidationError):
        StoryGenerationRequest.model_validate(explicit_request(**changes))


@pytest.mark.parametrize(
    "changes",
    [
        {"creation_mode": "AUTO"},
        {"preferred_output_format": "VIDEO"},
        {"creation_mode": "CEO", "preferred_output_format": "UNKNOWN"},
        {"creation_mode": "CEO", "preferred_output_format": "VIDEO", "approve": True},
    ],
)
def test_profile_requires_a_complete_bounded_intent(changes):
    with pytest.raises(ValidationError):
        EditorialProfile.model_validate({"category_ids": ["beauty"], **changes})


def test_legacy_serialization_keeps_existing_payload_and_request_hash_input():
    preferences = EditorialProfile(category_ids=["business"])
    assert preferences.model_dump(mode="json", exclude_none=True) == {
        "schema_version": 1,
        "category_ids": ["business"],
        "audience_segment_ids": [],
        "geography": [],
        "topics": [],
    }
    request = StoryResearchRequest(influencer_id=uuid4(), idempotency_key="legacy")
    encoded = cycle_request_payload(request)
    assert encoded == {
        "influencer_id": str(request.influencer_id),
        "topic": "",
        "lookback_days": 7,
        "max_stories": 5,
        "execution_mode": "DETERMINISTIC",
    }
    research = ResearchRequest(influencer_id=request.influencer_id, idempotency_key="legacy")
    assert cycle_request_payload(research) == {
        key: value for key, value in encoded.items() if key != "execution_mode"
    }


@pytest.mark.parametrize("request_type", [ResearchRequest, StoryResearchRequest])
def test_explicit_research_intent_always_pins_the_free_execution_policy(request_type):
    request = request_type(
        influencer_id=uuid4(),
        idempotency_key="explicit",
        creation_mode="AUTO",
        preferred_output_format="VIDEO",
        expected_profile_version=1,
    )
    payload = cycle_request_payload(request)
    assert payload["execution_mode"] == "DETERMINISTIC"
    assert payload["creation_mode"] == "AUTO"
    assert payload["preferred_output_format"] == "VIDEO"
    assert payload["expected_profile_version"] == 1


@pytest.mark.parametrize("output_format", ["VIDEO", "CAROUSEL"])
def test_ceo_suggestion_discovery_is_explicit_and_distinct_from_generation(output_format):
    payload = {
        "influencer_id": uuid4(),
        "idempotency_key": "suggestions",
        "creation_mode": "CEO",
        "preferred_output_format": output_format,
        "expected_profile_version": 2,
        "topic": "",
        "topic_selection": "SUGGESTIONS",
    }
    request = ResearchRequest.model_validate(payload)
    saved = cycle_request_payload(request)
    assert saved["execution_mode"] == "DETERMINISTIC"
    assert saved["topic_selection"] == "SUGGESTIONS"
    assert saved["topic"] == ""
    with pytest.raises(ValidationError):
        StoryGenerationRequest.model_validate(
            {
                "creator_id": payload["influencer_id"],
                **{key: value for key, value in payload.items() if key != "influencer_id"},
            }
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"creation_mode": "AUTO"},
        {"topic": "Already chosen"},
        {"preferred_output_format": None},
        {"expected_profile_version": None},
        {"topic_selection": "AUTOMATIC"},
        {"topic_selection": ["SUGGESTIONS"]},
        {"topic_selection": None},
    ],
)
def test_suggestion_discriminator_cannot_bypass_ceo_request_rules(changes):
    with pytest.raises(ValidationError):
        ResearchRequest.model_validate(
            {
                "influencer_id": uuid4(),
                "idempotency_key": "suggestions",
                "creation_mode": "CEO",
                "preferred_output_format": "VIDEO",
                "expected_profile_version": 2,
                "topic": "",
                "topic_selection": "SUGGESTIONS",
                **changes,
            }
        )


def test_intent_uses_exact_pinned_profile_not_an_invented_legacy_default():
    identifier = uuid4()
    profile = {"id": identifier, "version": 3, "payload": {"category_ids": ["business"]}}
    assert _profile_intent(profile) is None
    assert _profile_intent(None) is None
    profile["payload"].update(creation_mode="CEO", preferred_output_format="VIDEO")
    assert _profile_intent(profile) == {
        "creation_mode": "CEO",
        "preferred_output_format": "VIDEO",
        "profile_id": str(identifier),
        "profile_version": 3,
    }


def test_story_result_rejects_an_unrelated_profile_or_echoed_intent():
    profile_id = str(uuid4())
    intent = {
        "creation_mode": "AUTO",
        "preferred_output_format": "VIDEO",
        "profile_id": profile_id,
        "profile_version": 1,
    }
    payload = {
        "status": "NEEDS_INPUT",
        "intent": intent,
        "cycle": {
            "cycle": {"profile_id": profile_id, "intent": intent},
            "proposals": [],
            "attempts": [],
            "ingestions": [],
            "audit": [],
        },
    }
    valid = StoryGenerationResult.model_validate_json(json.dumps(payload))
    assert StoryGenerationResult.model_validate_json(valid.model_dump_json()) == valid
    with pytest.raises(ValidationError):
        StoryGenerationResult.model_validate_json(
            json.dumps({**payload, "intent": {**intent, "preferred_output_format": "CAROUSEL"}})
        )
    payload["cycle"]["cycle"]["profile_id"] = str(uuid4())
    with pytest.raises(ValidationError):
        StoryGenerationResult.model_validate_json(json.dumps(payload))
