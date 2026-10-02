"""Persisted creator targeting and honest setup readiness under restricted tenant roles."""

import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
import test_organization as organization_helpers
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_story_coordinator import configure_default, generate, transport_factory
from test_studio_integration import register, studio_payload

from app.config import get_settings
from app.db.repository import transaction
from app.media.files import MediaFileError
from app.media.schemas import ProfileInput
from app.media.service import create_profile as create_media_profile
from app.organization.service import profile
from app.rendering.seed import seed_visual_config
from app.services.workflows import ConflictError
from app.studio.schemas import InfluencerSetup

organization = organization_helpers.organization


@pytest.fixture(autouse=True)
def enable_studio(monkeypatch):
    monkeypatch.setenv("ENABLE_EXTERNAL_CREATORS", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_country_direction_roundtrip_exact_receipt_and_replay(client, identities):
    identity = identities[0]
    data = studio_payload(
        target_country="IN",
        character_direction="Fictional adult presenter, short curls and warm daylight.",
    )
    item = register(client, identity, data)
    assert item["target_country"] == "IN" and item["language"] == "en"
    assert register(client, identity, data)["id"] == item["id"]
    for changes in ({"target_country": "ES"}, {"character_direction": "Different appearance"}):
        response = client.post(
            "/v1/studio/influencers", headers=headers(identity), json=data | changes
        )
        assert response.status_code == 409
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        receipt = repo.one("studio_creations", influencer_id=UUID(item["id"]))
        assert receipt["payload"] == {
            key: value for key, value in data.items() if key != "idempotency_key"
        }
        character = repo.one(
            "character_config_versions", id=UUID(item["character_config_version_id"])
        )
        assert data["character_direction"] in character["payload"]["visual_policy"]
        assert profile(repo, UUID(item["id"]))["profile"]["geography"] == ["IN"]


@pytest.mark.parametrize(
    "changes",
    [
        {"target_country": "ZZ"},
        {"target_country": "es"},
        {"target_country": 2},
        {"target_country": None},
        {"character_direction": " "},
        {"character_direction": "A" * 501},
        {"character_direction": None},
    ],
)
def test_database_creation_rejects_untyped_country_direction(identities, changes):
    identity = identities[0]
    data = studio_payload() | changes
    key = data.pop("idempotency_key")
    with pytest.raises(DBAPIError):
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT studio_create_influencer(:key,CAST(:payload AS jsonb),:correlation)"),
                {"key": key, "payload": json.dumps(data), "correlation": uuid4()},
            )


def test_legacy_creation_replays_when_optional_fields_are_null(client, identities):
    identity = identities[0]
    data = studio_payload()
    item = register(client, identity, data)
    repeat = register(
        client, identity, data | {"target_country": None, "character_direction": None}
    )
    assert repeat["id"] == item["id"] and repeat["target_country"] is None


def test_explicit_noncovered_country_cannot_adopt_spain_default(client, organization):
    identity = organization[0]
    binding = configure_default(identity)
    item = register(client, identity, studio_payload(category_id="business", target_country="IN"))
    creator = identity | {"influencer_id": item["id"], "mission_id": item["mission_id"]}
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        saved = profile(repo, UUID(item["id"]))
        assert saved["profile"]["geography"] == ["IN"]
        assert not saved["research_default"]["ready"]
    with pytest.raises(DBAPIError):
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT organization_apply_default(:iid,:binding)"),
                {"iid": item["id"], "binding": binding["id"]},
            )
    calls = []
    result = generate(creator, factory=transport_factory(creator, calls=calls))
    assert result.status == "NEEDS_INPUT" and not calls
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not repo.all("mission_editorial_policies", mission_id=UUID(item["mission_id"]))


def test_explicit_covered_country_can_reuse_exact_reviewed_default(client, organization):
    identity = organization[0]
    configure_default(identity)
    item = register(client, identity, studio_payload(category_id="business", target_country="ES"))
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        saved = profile(repo, UUID(item["id"]))
        assert saved["profile"]["geography"] == ["ES"]
        assert saved["research_default"]["ready"]
    setup = client.get(
        f"/v1/studio/influencers/{item['id']}/setup", headers=headers(identity)
    ).json()
    assert setup["research"]["status"] == "READY" and setup["research"]["country"] == "ES"


def test_setup_reports_current_editorial_country_separately_from_initial_target(client, identities):
    identity = identities[0]
    item = register(client, identity, studio_payload(target_country="IN"))
    profile_path = f"/v1/organization/influencers/{item['id']}/profile"
    initial = client.get(profile_path, headers=headers(identity)).json()
    response = client.put(
        profile_path,
        headers=headers(identity),
        json={
            "expected_version": 0,
            "profile": initial["profile"] | {"geography": ["ES"]},
        },
    )
    assert response.status_code == 200, response.text
    setup = client.get(
        f"/v1/studio/influencers/{item['id']}/setup", headers=headers(identity)
    ).json()
    assert setup["target_country"] == "IN"
    assert setup["research"]["country"] == "ES"
    assert "differs from the original creator target (IN)" in setup["research"]["notice"]


def test_setup_is_authenticated_tenant_scoped_read_only_and_does_not_invent_media(
    client, identities
):
    identity, other = identities
    item = register(client, identity, studio_payload(target_country="US"))
    path = f"/v1/studio/influencers/{item['id']}/setup"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=headers(other)).status_code == 404
    tables = ("workflow_runs", "studio_creations", "media_profiles", "skill_runs", "cost_events")
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        before = {table: len(repo.all(table)) for table in tables}
    response = client.get(path, headers=headers(identity))
    assert response.status_code == 200
    setup = InfluencerSetup.model_validate_json(response.text)
    assert setup.configuration_version_id == UUID(item["character_config_version_id"])
    assert setup.target_country == "US" and setup.language == "en"
    assert setup.character.status == "REFERENCE_REQUIRED" and not setup.character.has_reference
    assert setup.character.angle_coverage == [] and setup.character.direction is None
    assert setup.voice.status == "NOT_CONFIGURED" and setup.voice.profile_id is None
    assert setup.research.status == "CONFIGURATION_REQUIRED"
    assert not setup.dependencies.character_generation_available
    assert (
        not setup.dependencies.angle_library_available
        and not setup.dependencies.voice_selection_available
    )
    assert "reference_path" not in response.text and "price_reference" not in response.text
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert {table: len(repo.all(table)) for table in tables} == before


def test_setup_uses_exact_reference_voice_binding_and_detects_new_visual_revision(
    client, identities, database
):
    identity = identities[0]
    item = register(client, identity)
    visual_id = seed_visual_config(
        database,
        identity["tenant_id"],
        item["id"],
        item["name"],
        "AI-generated virtual creator.",
        "characters/sofia/references/v1/portrait.png",
        {"angle_coverage": ["FRONT"], "private_path": "/private/example"},
    )
    profile_input = {
        "visual_config_version_id": str(visual_id),
        "payload": {
            "schema_version": 1,
            "voice_id": "test-voice",
            "tts_model": "eleven_multilingual_v2",
            "presenter_provider": "heygen",
            "tts_usd_per_1000_characters": "0.1",
            "avatar_usd_per_second": "0.1",
            "price_reference": "private-rate-reference",
            "price_checked_at": datetime.now(UTC).isoformat(),
        },
    }
    # Provider policy provisioning is an internal fixture operation. Customer tenant
    # ADMIN does not grant access to the platform's private rates/profile endpoint.
    profile_response = client.post(
        f"/v1/influencers/{item['id']}/media-profiles",
        headers=headers(identity, "ADMIN"),
        json=profile_input,
    )
    assert profile_response.status_code == 403, profile_response.text
    profile_result = create_media_profile(
        UUID(identity["tenant_id"]),
        identity["tokens"]["ADMIN"],
        UUID(item["id"]),
        ProfileInput.model_validate_json(json.dumps(profile_input), strict=True),
    )
    path = f"/v1/studio/influencers/{item['id']}/setup"
    response = client.get(path, headers=headers(identity))
    data = response.json()
    assert data["character"]["has_reference"] and data["character"]["angle_coverage"] == ["FRONT"]
    assert data["voice"]["status"] == "CONFIGURED" and data["voice"]["voice_id"] == "test-voice"
    assert data["voice"]["profile_id"] == str(profile_result["id"])
    assert "private-rate-reference" not in response.text and "/private/example" not in response.text
    seed_visual_config(
        database,
        identity["tenant_id"],
        item["id"],
        "New visual revision",
        "AI-generated virtual creator.",
    )
    changed = client.get(path, headers=headers(identity)).json()
    assert (
        not changed["character"]["has_reference"] and changed["character"]["angle_coverage"] == []
    )
    assert changed["voice"]["status"] == "NOT_CONFIGURED" and not changed["voice"]["current"]
    assert changed["voice"]["profile_id"] == data["voice"]["profile_id"]


@pytest.mark.parametrize(
    "error", [ConflictError, LookupError, FileNotFoundError, OSError, MediaFileError]
)
def test_unusable_reference_is_reported_as_prerequisite_failure(
    client, identities, database, monkeypatch, error
):
    identity = identities[0]
    item = register(client, identity)
    seed_visual_config(
        database,
        identity["tenant_id"],
        item["id"],
        item["name"],
        "AI-generated virtual creator.",
        "characters/sofia/references/v1/portrait.png",
    )

    def broken_reference(*args):
        raise error("private filesystem details")

    monkeypatch.setattr("app.studio.setup.portrait", broken_reference)
    response = client.get(f"/v1/studio/influencers/{item['id']}/setup", headers=headers(identity))
    assert response.status_code == 200, response.text
    assert response.json()["character"]["status"] == "REFERENCE_REQUIRED"
    assert not response.json()["character"]["has_reference"]
    assert "private filesystem details" not in response.text
