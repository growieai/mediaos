"""Intent lineage uses a disposable DB and recorded sources, without paid generation."""

import json
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
import test_organization as organization_helpers
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_story_coordinator import (
    configure_default,
    created_business,
    generate,
    source_document,
    transport_factory,
)

from app.config import get_settings
from app.db.repository import canonical_hash, transaction
from app.organization.schemas import (
    EditorialProfile,
    ResearchRequest,
    SaveProfile,
    StoryGenerationRequest,
)
from app.organization.service import (
    create_cycle,
    create_proposal_workflow,
    cycle_detail,
    profile,
    rows,
    save_profile,
    workflow_intents,
)
from app.services.workflows import ConflictError

organization = organization_helpers.organization


def save_intent(identity, mode="AUTO", output_format="VIDEO", **changes):
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        current = profile(repo, UUID(identity["influencer_id"]))
        payload = {
            **current["profile"],
            "creation_mode": mode,
            "preferred_output_format": output_format,
            **changes,
        }
        return save_profile(
            repo,
            UUID(identity["influencer_id"]),
            SaveProfile(
                expected_version=current["version"],
                profile=EditorialProfile.model_validate_json(json.dumps(payload)),
            ),
        )


def request_for(identity, preferences, **changes):
    return StoryGenerationRequest.model_validate_json(
        json.dumps(
            {
                "creator_id": identity["influencer_id"],
                "idempotency_key": uuid4().hex,
                "creation_mode": preferences["profile"]["creation_mode"],
                "preferred_output_format": preferences["profile"]["preferred_output_format"],
                "expected_profile_version": preferences["version"],
                "topic": "Programa" if preferences["profile"]["creation_mode"] == "CEO" else "",
                **changes,
            }
        )
    )


def cycle(identity, request):
    from app.organization.schemas import StoryResearchRequest
    from app.organization.service import create_cycle

    return create_cycle(
        identity["tenant_id"],
        identity["tokens"]["OPERATOR"],
        StoryResearchRequest(
            influencer_id=request.creator_id,
            **request.model_dump(exclude={"creator_id"}),
        ),
        uuid4(),
    )


def test_intent_roundtrip_versions_and_legacy_hash_stay_immutable(organization):
    identity = organization[0]
    legacy = organization_helpers.new_cycle(identity)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        original = rows(repo, "organization_profiles")[0]
        original_request = dict(legacy["cycle"]["request"])
        assert legacy["cycle"]["intent"] is None
        assert "creation_mode" not in original["payload"]
        assert original["content_hash"] == canonical_hash(original["payload"])
    saved = save_intent(identity)
    assert saved["version"] == 2
    assert saved["intent"]["profile_id"] == str(saved["id"])
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert rows(repo, "organization_profiles")[0] == original
        old = cycle_detail(repo, legacy["cycle"]["id"])
        assert old["cycle"]["intent"] is None
        assert old["cycle"]["request"] == original_request
    with (
        pytest.raises(DBAPIError),
        transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
    ):
        repo.connection.execute(
            text("UPDATE organization_profiles SET payload='{}' WHERE id=:id"),
            {"id": saved["id"]},
        )


def test_explicit_intent_replay_is_pinned_after_preference_changes(organization):
    identity = organization[0]
    saved = save_intent(identity)
    request = request_for(identity, saved)
    first = cycle(identity, request)
    save_intent(identity, "CEO", "CAROUSEL")
    replay = cycle(identity, request)
    assert replay["cycle"]["id"] == first["cycle"]["id"]
    assert replay["cycle"]["intent"] == saved["intent"]
    assert replay["cycle"]["request"] == first["cycle"]["request"]
    with pytest.raises(DBAPIError):
        cycle(identity, request.model_copy(update={"preferred_output_format": "CAROUSEL"}))
    with pytest.raises(ConflictError, match="preferences changed"):
        cycle(identity, request.model_copy(update={"idempotency_key": uuid4().hex}))


def test_same_key_different_tenant_and_concurrent_calls_preserve_ownership(organization):
    first, second = organization
    first_profile, second_profile = save_intent(first), save_intent(second)
    request = request_for(first, first_profile)
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: cycle(first, request)["cycle"]["id"], range(4)))
    assert len(set(ids)) == 1
    other = cycle(
        second, request_for(second, second_profile, idempotency_key=request.idempotency_key)
    )
    assert other["cycle"]["id"] != ids[0]
    with transaction(second["tenant_id"], second["tokens"]["OPERATOR"]) as repo:
        with pytest.raises(LookupError):
            cycle_detail(repo, ids[0])
        assert workflow_intents(repo, [uuid4()]) == {}


def test_guarded_sql_rejects_profile_intent_mismatch_and_stale_revision(organization):
    identity = organization[0]
    saved = save_intent(identity)
    request = request_for(identity, saved)
    cycle(identity, request)
    changed = save_intent(identity, "CEO", "VIDEO")
    base = {
        "influencer_id": identity["influencer_id"],
        "topic": "",
        "lookback_days": 7,
        "max_stories": 5,
        "execution_mode": "DETERMINISTIC",
        "creation_mode": "AUTO",
        "preferred_output_format": "VIDEO",
        "expected_profile_version": saved["version"],
    }
    current_request = {
        **base,
        "creation_mode": "CEO",
        "topic": "Programme",
        "expected_profile_version": changed["version"],
    }
    for data in (
        base,
        {**base, "creation_mode": "CEO", "topic": "Programme"},
        {**base, "creation_mode": "CEO", "topic": ""},
        {**base, "preferred_output_format": "IMAGE"},
        {**base, "creation_mode": None},
        {**base, "execution_mode": "MODEL"},
        {**base, "expected_profile_version": 1.5},
        {key: value for key, value in current_request.items() if key != "execution_mode"},
        {**current_request, "topic_selection": "SUGGESTIONS"},
        {**current_request, "topic": "", "topic_selection": "UNKNOWN"},
        {**current_request, "creation_mode": "AUTO", "topic": "", "topic_selection": "SUGGESTIONS"},
    ):
        with (
            pytest.raises(DBAPIError),
            transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
        ):
            repo.connection.execute(
                text(
                    "SELECT organization_create_cycle(:id,:key,CAST(:data AS jsonb),:correlation)"
                ),
                {
                    "id": changed["id"],
                    "key": uuid4().hex,
                    "data": json.dumps(data),
                    "correlation": uuid4(),
                },
            )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert repo.connection.execute(
            text("SELECT organization_create_cycle(:id,:key,CAST(:data AS jsonb),:correlation)"),
            {
                "id": changed["id"],
                "key": uuid4().hex,
                "data": json.dumps(current_request),
                "correlation": uuid4(),
            },
        ).scalar_one()


def test_new_ceo_suggestion_request_is_pinned_and_idempotent(organization):
    identity = organization[0]
    saved = save_intent(identity, "CEO", "VIDEO")
    request = ResearchRequest(
        influencer_id=UUID(identity["influencer_id"]),
        idempotency_key=uuid4().hex,
        creation_mode="CEO",
        preferred_output_format="VIDEO",
        expected_profile_version=saved["version"],
        topic_selection="SUGGESTIONS",
    )
    first = create_cycle(identity["tenant_id"], identity["tokens"]["OPERATOR"], request, uuid4())
    assert first["cycle"]["request"]["topic_selection"] == "SUGGESTIONS"
    assert first["cycle"]["request"]["execution_mode"] == "DETERMINISTIC"
    assert first["cycle"]["intent"] == saved["intent"]
    replay = create_cycle(identity["tenant_id"], identity["tokens"]["OPERATOR"], request, uuid4())
    assert replay["cycle"]["id"] == first["cycle"]["id"]
    with pytest.raises(DBAPIError):
        create_cycle(
            identity["tenant_id"],
            identity["tokens"]["OPERATOR"],
            request.model_copy(update={"topic_selection": None, "topic": "Entered topic"}),
            uuid4(),
        )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert repo.connection.execute(
            text("SELECT organization_create_cycle(:id,:key,CAST(:data AS jsonb),:correlation)"),
            {
                "id": saved["id"],
                "key": uuid4().hex,
                "data": json.dumps(first["cycle"]["request"]),
                "correlation": uuid4(),
            },
        ).scalar_one()


def test_guarded_profile_sql_rejects_incomplete_or_unrecognized_intent(organization):
    identity = organization[0]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        base = profile(repo, UUID(identity["influencer_id"]))["profile"]
    for changes in (
        {"creation_mode": "AUTO"},
        {"preferred_output_format": "VIDEO"},
        {"creation_mode": None, "preferred_output_format": "VIDEO"},
        {"creation_mode": "AUTO", "preferred_output_format": "UNKNOWN"},
        {"creation_mode": "CEO", "preferred_output_format": "VIDEO", "publish": True},
    ):
        with (
            pytest.raises(DBAPIError),
            transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
        ):
            repo.connection.execute(
                text("SELECT organization_profile(:iid,:mid,0,CAST(:data AS jsonb))"),
                {
                    "iid": UUID(identity["influencer_id"]),
                    "mid": UUID(identity["mission_id"]),
                    "data": json.dumps({**base, **changes}),
                },
            )


def test_ceo_exact_selected_proposal_inherits_its_pinned_profile_intent(organization, monkeypatch):
    identity = organization[0]
    monkeypatch.setenv("AI_MOCK_MODE", "true")
    get_settings.cache_clear()
    try:
        saved = save_intent(identity, "CEO", "VIDEO")
        created = organization_helpers.new_cycle(identity)
        assert "creation_mode" not in created["cycle"]["request"]
        documents = [
            source_document(title="Programa para empresas y pymes - formación"),
            source_document(title="Programa para empresas y pymes - digitalización"),
        ]
        detail = transport_factory(identity, documents)().execute(created["cycle"]["id"])
        proposals = [item for item in detail["proposals"] if item["status"] == "VERIFIED"]
        assert proposals
        selected = proposals[-1]
        workflow = create_proposal_workflow(
            identity["tenant_id"], identity["tokens"]["OPERATOR"], selected["id"], uuid4()
        )
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            assert workflow_intents(repo, [workflow["id"]])[workflow["id"]] == saved["intent"]
            assert (
                rows(repo, "organization_proposal_workflows", workflow_run_id=workflow["id"])[0][
                    "proposal_id"
                ]
                == selected["id"]
            )
            assert not repo.all("approval_records", workflow_run_id=workflow["id"])
        assert workflow["state"] == "AWAITING_APPROVAL"
    finally:
        get_settings.cache_clear()


def test_profile_and_request_api_enforce_tenant_and_expected_version(client, organization):
    identity, other = organization
    saved = save_intent(identity)
    assert (
        client.get(
            f"/v1/organization/influencers/{identity['influencer_id']}/profile",
            headers=headers(other),
        ).status_code
        == 404
    )
    data = request_for(identity, saved).model_dump(mode="json")
    assert (
        client.post(
            "/v1/organization/story-generations", headers=headers(identity, "APPROVER"), json=data
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/organization/story-generations",
            headers=headers(identity),
            json={**data, "expected_profile_version": saved["version"] - 1},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/v1/organization/story-generations", headers=headers(other), json=data
        ).status_code
        == 404
    )


def test_video_intent_prepares_content_without_claiming_video_or_granting_approval(
    organization, client
):
    identity = organization[0]
    saved = save_intent(identity)
    request = request_for(identity, saved)
    output = generate(identity, request)
    assert output.status == "READY_FOR_REVIEW"
    assert output.intent.model_dump(mode="json") == saved["intent"]
    assert output.workflow.production_intent == output.intent
    assert output.workflow.state == "AWAITING_APPROVAL"
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.one(
                "content_assets",
                id=repo.one("content_asset_versions", id=output.workflow.asset_version_id)[
                    "content_asset_id"
                ],
            )["type"]
            == "CAROUSEL"
        )
        assert not repo.all("approval_records", workflow_run_id=output.workflow.id)
        assert not repo.all("text_ai_attempts", workflow_run_id=output.workflow.id)
        assert not repo.all("media_runs", workflow_run_id=output.workflow.id)
        assert workflow_intents(repo, [output.workflow.id])[output.workflow.id] == saved["intent"]
    with transaction(organization[1]["tenant_id"], organization[1]["tokens"]["OPERATOR"]) as repo:
        assert workflow_intents(repo, [output.workflow.id]) == {}
    save_intent(identity, "CEO", "CAROUSEL")
    response = client.get(f"/v1/workflow-runs/{output.workflow.id}", headers=headers(identity))
    assert response.status_code == 200
    assert response.json()["production_intent"] == saved["intent"]
    assert response.json()["state"] == "AWAITING_APPROVAL"
    listing = client.get("/v1/workflow-runs", headers=headers(identity))
    assert listing.status_code == 200
    assert (
        next(item for item in listing.json() if item["id"] == str(output.workflow.id))[
            "production_intent"
        ]
        == saved["intent"]
    )
    overview = client.get("/v1/studio/overview", headers=headers(identity))
    assert overview.status_code == 200
    assert (
        next(
            item for item in overview.json()["workflows"] if item["id"] == str(output.workflow.id)
        )["production_intent"]
        == saved["intent"]
    )
    assert (
        client.get(
            f"/v1/workflow-runs/{output.workflow.id}", headers=headers(organization[1])
        ).status_code
        == 404
    )


def test_reviewed_default_adoption_keeps_intent_and_original_replay_key(
    organization, client, monkeypatch
):
    identity = organization[0]
    configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    saved = save_intent(creator)
    request = request_for(creator, saved)
    first = cycle(creator, request)
    assert first["cycle"]["request"]["expected_profile_version"] == saved["version"]
    assert first["cycle"]["intent"]["creation_mode"] == "AUTO"
    assert first["cycle"]["intent"]["profile_version"] == saved["version"] + 1
    assert cycle(creator, request)["cycle"]["id"] == first["cycle"]["id"]
    # The prior version is accepted only during the actual adoption transaction,
    # never as permission to submit a new stale request afterward.
    with pytest.raises(ConflictError, match="preferences changed"):
        cycle(creator, request.model_copy(update={"idempotency_key": uuid4().hex}))
    with (
        pytest.raises(DBAPIError),
        transaction(creator["tenant_id"], creator["tokens"]["OPERATOR"]) as repo,
    ):
        repo.connection.execute(
            text("SELECT organization_create_cycle(:id,:key,CAST(:data AS jsonb),:correlation)"),
            {
                "id": first["cycle"]["profile_id"],
                "key": uuid4().hex,
                "data": json.dumps(first["cycle"]["request"]),
                "correlation": uuid4(),
            },
        )
