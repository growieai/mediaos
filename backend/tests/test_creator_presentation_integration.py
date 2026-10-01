"""Disposable PostgreSQL tests: identity/voice gates never generate paid media."""

import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
import test_voice_choices_integration as voice_tests
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_community_unit import character_config
from test_studio_integration import studio_payload

from app.config import get_settings
from app.db.repository import transaction
from app.models.schemas import CharacterConfig
from app.rendering.seed import seed_visual_config
from app.seed import seed
from app.studio.schemas import UpdateInfluencerIdentity
from app.studio.service import update_identity
from app.voices.admin import publish
from app.voices.policy import CatalogImport, voice_key


@pytest.fixture(autouse=True)
def enable_creation(monkeypatch):
    monkeypatch.setenv("ENABLE_EXTERNAL_CREATORS", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.mark.parametrize("presentation", ["MASCULINE", "FEMININE", "NEUTRAL"])
def test_creator_receipt_and_current_config_save_exact_presentation(
    client, identities, presentation
):
    identity = identities[0]
    data = studio_payload(name="Arjun", target_country="IN", character_presentation=presentation)
    result = client.post("/v1/studio/influencers", headers=headers(identity), json=data)
    assert result.status_code == 200, result.text
    item = result.json()
    assert item["character_presentation"] == presentation
    assert (
        client.post("/v1/studio/influencers", headers=headers(identity), json=data).json()["id"]
        == item["id"]
    )
    changed = data | {
        "character_presentation": "FEMININE" if presentation != "FEMININE" else "MASCULINE"
    }
    assert (
        client.post("/v1/studio/influencers", headers=headers(identity), json=changed).status_code
        == 409
    )
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        receipt = repo.one("studio_creations", influencer_id=UUID(item["id"]))
        config = repo.one("character_config_versions", id=UUID(item["character_config_version_id"]))
        assert receipt["payload"]["character_presentation"] == presentation
        assert (
            CharacterConfig.model_validate(config["payload"]).character_presentation == presentation
        )
        assert (
            "current human-reviewed, tenant-owned character reference"
            in config["payload"]["visual_policy"]
        )
    assert (
        client.get(
            f"/v1/studio/influencers/{item['id']}", headers=headers(identities[1])
        ).status_code
        == 404
    )


def test_legacy_creator_receipts_remain_without_new_field(client, identities):
    identity = identities[0]
    data = studio_payload()
    result = client.post("/v1/studio/influencers", headers=headers(identity), json=data)
    assert result.status_code == 200, result.text
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        receipt = repo.one("studio_creations", influencer_id=UUID(result.json()["id"]))
        config = repo.one(
            "character_config_versions", id=UUID(result.json()["character_config_version_id"])
        )
        assert "character_presentation" not in receipt["payload"]
        assert "character_presentation" not in config["payload"]


@pytest.mark.parametrize("invalid", [None, "male", "UNKNOWN", 1, {"gender": "male"}])
def test_direct_sql_creation_cannot_bypass_typed_presentation(identities, invalid):
    identity = identities[0]
    data = studio_payload(character_presentation=invalid)
    with pytest.raises(DBAPIError) as error:
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT studio_create_influencer(:k,CAST(:p AS jsonb),:c)"),
                {
                    "k": data["idempotency_key"],
                    "p": json.dumps(
                        {key: value for key, value in data.items() if key != "idempotency_key"}
                    ),
                    "c": uuid4(),
                },
            )
    assert error.value.orig.sqlstate == "23514"


def character_identity(database, presentation):
    tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
    ids = seed(
        database,
        f"presentation-test-{uuid4()}",
        "Isolated test",
        "Arjun",
        "Test mission",
        character_config(character_presentation=presentation),
        tokens,
    )
    visual = seed_visual_config(
        database,
        ids["tenant_id"],
        ids["influencer_id"],
        "Test reference",
        "This is an AI creator.",
        reference_path="characters/sofia/references/v1/portrait.png",
        reference_metadata={"environment": "DISPOSABLE_TEST"},
    )
    return {**ids, "tokens": tokens, "visual_id": visual}


@pytest.mark.parametrize(
    "presentation,gender", [("MASCULINE", "male"), ("FEMININE", "female"), ("NEUTRAL", "neutral")]
)
def test_api_and_database_both_reject_incompatible_and_unknown_voice(
    client, database, presentation, gender
):
    identity = character_identity(database, presentation)
    _, initial = voice_tests.imported_catalog(database, identity)
    payload = initial.model_dump()
    for index, value in enumerate(("male", "female", "neutral", None)):
        payload["voices"][index]["metadata"]["gender"] = value
    reviewed = CatalogImport.model_validate(payload)
    with database.begin() as connection:
        publish(connection, UUID(identity["tenant_id"]), reviewed)
    body, selection = voice_tests.choose(client, identity)
    expected = next(entry for entry in reviewed.voices if entry.metadata.gender == gender)
    assert len(body["options"]) == 1 and selection["voice_key"] == voice_key(expected.metadata)
    path = f"/v1/influencers/{identity['influencer_id']}/voice-selection"
    good = client.post(path, headers=headers(identity), json=selection)
    assert good.status_code == 200, good.text
    for entry in reviewed.voices:
        if entry.metadata.gender == gender:
            continue
        bad_key = voice_key(entry.metadata)
        assert (
            client.post(
                path, headers=headers(identity), json=selection | {"voice_key": bad_key}
            ).status_code
            == 404
        )
        with pytest.raises(DBAPIError) as error:
            with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
                repo.connection.execute(
                    text("SELECT select_curated_voice(:i,:v,:cfg,:c,:k)"),
                    {
                        "i": UUID(identity["influencer_id"]),
                        "v": UUID(selection["visual_config_version_id"]),
                        "cfg": UUID(selection["character_config_version_id"]),
                        "c": UUID(selection["catalog_version_id"]),
                        "k": bad_key,
                    },
                )
        assert error.value.orig.sqlstate == "23514"
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.all("voice_selection_events")[0]["skill_version"] == "voice-metadata-shortlist-v2"
        )


def edit_payload(item, **changes):
    return {
        "configuration_version_id": item["character_config_version_id"],
        "visual_config_version_id": item["visual_config_version_id"],
        "name": "Arjun",
        "character_presentation": "MASCULINE",
    } | changes


def test_existing_india_creator_can_be_corrected_without_recreating(client, identities):
    identity = identities[0]
    created = client.post(
        "/v1/studio/influencers",
        headers=headers(identity),
        json=studio_payload(name="Alex", target_country="IN"),
    )
    assert created.status_code == 200
    old = created.json()
    request = edit_payload(
        old, character_direction="Original fictional adult presenter, short curls, studio light."
    )
    path = f"/v1/studio/influencers/{old['id']}/identity"
    response = client.post(path, headers=headers(identity), json=request)
    assert response.status_code == 200, response.text
    new = response.json()
    assert (
        new["id"] == old["id"]
        and new["name"] == "Arjun"
        and new["character_presentation"] == "MASCULINE"
    )
    assert new["mission_id"] == old["mission_id"] and new["target_country"] == "IN"
    assert new["character_config_version_id"] != old["character_config_version_id"]
    assert new["visual_config_version_id"] != old["visual_config_version_id"]
    assert client.post(path, headers=headers(identity), json=request).json() == new
    setup = client.get(f"/v1/studio/influencers/{old['id']}/setup", headers=headers(identity))
    assert setup.status_code == 200, setup.text
    assert setup.json()["character"]["direction"] == request["character_direction"]
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        receipt = repo.one("studio_creations", influencer_id=UUID(old["id"]))
        assert (
            receipt["payload"]["name"] == "Alex"
            and "character_presentation" not in receipt["payload"]
        )
        assert len(repo.all("studio_identity_revisions", influencer_id=UUID(old["id"]))) == 1
        assert (
            repo.one("character_config_versions", id=UUID(old["character_config_version_id"]))[
                "payload"
            ].get("character_presentation")
            is None
        )
    assert (
        client.post(
            path, headers=headers(identity), json=request | {"name": "Different retry"}
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "changes,reference_retained",
    [
        ({"name": "Arjun revised"}, True),
        ({"character_presentation": "FEMININE"}, False),
        ({"character_direction": "New fictional character with a different wardrobe."}, False),
    ],
)
def test_edit_invalidates_voice_and_preserves_portrait_only_for_same_appearance(
    client, database, changes, reference_retained
):
    identity = character_identity(database, "MASCULINE")
    _, initial = voice_tests.imported_catalog(database, identity)
    payload = initial.model_dump()
    for entry in payload["voices"]:
        entry["metadata"]["gender"] = "male"
    with database.begin() as connection:
        publish(connection, UUID(identity["tenant_id"]), CatalogImport.model_validate(payload))
    _, choice = voice_tests.choose(client, identity)
    selected = client.post(
        f"/v1/influencers/{identity['influencer_id']}/voice-selection",
        headers=headers(identity),
        json=choice,
    )
    assert selected.status_code == 200, selected.text
    item = client.get(
        f"/v1/studio/influencers/{identity['influencer_id']}", headers=headers(identity)
    ).json()
    response = client.post(
        f"/v1/studio/influencers/{item['id']}/identity",
        headers=headers(identity),
        json=edit_payload(item, **changes),
    )
    assert response.status_code == 200, response.text
    current = client.get(f"/v1/studio/influencers/{item['id']}/setup", headers=headers(identity))
    assert current.status_code == 200, current.text
    assert current.json()["character"]["has_reference"] is reference_retained
    assert current.json()["voice"]["current"] is False
    options, _ = voice_tests.choose(client, identity)
    assert options["selection"] is None


def test_identity_edit_requires_owned_exact_revisions_and_operator(client, identities):
    identity, other = identities
    created = client.post(
        "/v1/studio/influencers", headers=headers(identity), json=studio_payload()
    )
    assert created.status_code == 200
    item = created.json()
    path = f"/v1/studio/influencers/{item['id']}/identity"
    request = edit_payload(item)
    assert client.post(path, json=request).status_code == 401
    assert client.post(path, headers=headers(identity, "APPROVER"), json=request).status_code == 403
    assert client.post(path, headers=headers(other), json=request).status_code == 404
    assert (
        client.post(
            path,
            headers=headers(identity),
            json=request | {"configuration_version_id": str(uuid4())},
        ).status_code
        == 409
    )
    assert (
        client.post(
            path,
            headers=headers(identity),
            json=request | {"visual_config_version_id": str(uuid4())},
        ).status_code
        == 409
    )


def test_concurrent_identical_identity_edits_commit_one_revision(client, identities):
    identity = identities[0]
    created = client.post(
        "/v1/studio/influencers", headers=headers(identity), json=studio_payload()
    )
    assert created.status_code == 200
    item = created.json()
    request = UpdateInfluencerIdentity.model_validate_json(json.dumps(edit_payload(item)))

    def submit(_):
        return update_identity(
            UUID(identity["tenant_id"]),
            identity["tokens"]["OPERATOR"],
            UUID(item["id"]),
            request,
            uuid4(),
        ).character_config_version_id

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(submit, range(3)))
    assert len(set(results)) == 1
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert len(repo.all("studio_identity_revisions", influencer_id=UUID(item["id"]))) == 1
        with pytest.raises(LookupError):
            repo.one("studio_identity_revisions", tenant_id=UUID(identities[1]["tenant_id"]))
