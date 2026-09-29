import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from conftest import headers
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_intelligence import RecordedHTTP, document, response

from app.config import get_settings
from app.db.repository import transaction
from app.intelligence.editorial import start_opportunity_workflow
from app.intelligence.ingestion import IngestionRunner
from app.intelligence.schemas import OpportunityWorkflowRequest
from app.intelligence.seed import seed_intelligence
from app.models.schemas import CharacterConfig
from app.organization.cli import drain
from app.organization.schemas import EditorialProfile, ResearchRequest, SaveProfile
from app.organization.service import (
    ResearchRunner,
    create_cycle,
    create_proposal_workflow,
    cycle_detail,
    dashboard,
    measured_usage,
    profile,
    registry,
    rows,
    save_profile,
    skill_output,
)
from app.seed import seed
from app.services.workflows import ConflictError, typed


@pytest.fixture
def organization(identities, database):
    """Independent tenants avoid rotating another module's ingestor identity."""
    origin = identities[0]
    with transaction(origin["tenant_id"], origin["tokens"]["OPERATOR"]) as repo:
        config = typed(CharacterConfig, repo.all("character_config_versions")[0]["payload"])
    result = []
    for _ in range(2):
        slug = "organization-" + uuid4().hex
        tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
        ids = seed(database, slug, slug, "Configured creator", "Editorial mission", config, tokens)
        ingestor = secrets.token_urlsafe(32)
        seed_intelligence(database, ids["tenant_id"], ids["mission_id"], ingestor)
        result.append({**ids, "tokens": tokens, "ingestor": ingestor})
    return result


def request_for(identity, **overrides):
    return ResearchRequest(
        influencer_id=UUID(identity["influencer_id"]), idempotency_key=uuid4().hex, **overrides
    )


def new_cycle(identity, request=None):
    return create_cycle(
        UUID(identity["tenant_id"]),
        identity["tokens"]["OPERATOR"],
        request or request_for(identity),
        uuid4(),
    )


def run_recorded(identity, cycle_id, http=None):
    doc = document()
    recorded = http or RecordedHTTP({doc["codigoBDNS"]: doc})

    class Sources:
        def get(self, url):
            if "www.boe.es" in url:
                return response("{}", url)
            return recorded.get(url)

    return ResearchRunner(
        UUID(identity["tenant_id"]),
        identity["tokens"]["OPERATOR"],
        ingestion_factory=lambda: IngestionRunner(
            identity["tenant_id"],
            identity["ingestor"],
            Sources(),
        ),
    ).execute(cycle_id)


def test_registry_is_versioned_bounded_and_tenant_authenticated(client, organization):
    assert client.get("/v1/organization/registry").status_code in (401, 422)
    a = organization[0]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        saved = registry(repo)
        assert len(saved.skills) == 8
        supervisor = next(item for item in saved.skills if item.skill_id == "supervisor.plan")
        assert set(supervisor.allowed_actions) == {
            "QUEUE_RESEARCH",
            "RESUME_CHECKPOINT",
            "REQUEST_INPUT",
        }
        assert "approval" in saved.notice
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["ADMIN"]) as repo:
        repo.connection.execute(
            text("UPDATE organization_skills SET allowed_actions='[\"APPROVE\"]'")
        )


def test_profile_versions_roundtrip_and_concurrent_revision(organization):
    a = organization[0]
    iid = UUID(a["influencer_id"])
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        base = profile(repo, iid)
        assert base["version"] == 0
        first = save_profile(
            repo,
            iid,
            SaveProfile(
                expected_version=0,
                profile=EditorialProfile(
                    category_ids=["beauty", "food"], topics=["Local businesses"]
                ),
            ),
        )
        assert first["version"] == 1 and first["profile"]["category_ids"] == ["beauty", "food"]
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            iid,
            SaveProfile(expected_version=0, profile=EditorialProfile(category_ids=["travel"])),
        )
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        assert len(rows(repo, "organization_profiles", influencer_id=iid)) == 1
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(
            text("UPDATE organization_profiles SET payload='{}' WHERE id=:id"), {"id": first["id"]}
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("category_ids", ["food", "food"]),
        ("topics", [" hidden "]),
        ("geography", ["ES\n"]),
        ("category_ids", ["invented"]),
    ],
)
def test_profile_strict_schema(field, value):
    data = {"category_ids": ["food"], field: value}
    with pytest.raises(ValidationError):
        EditorialProfile.model_validate(data)


def test_cross_tenant_profile_audience_rejected(organization):
    a, b = organization
    with transaction(b["tenant_id"], b["tokens"]["OPERATOR"]) as repo:
        audience = repo.all("audience_segments")[0]["id"]
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(a["influencer_id"]),
            SaveProfile(
                expected_version=0,
                profile=EditorialProfile(
                    category_ids=["business"], audience_segment_ids=[audience]
                ),
            ),
        )


def test_idempotency_replay_conflict_and_independent_tenant(organization):
    a, b = organization
    request = request_for(a)
    first = new_cycle(a, request)
    assert new_cycle(a, request)["cycle"]["id"] == first["cycle"]["id"]
    with pytest.raises(DBAPIError):
        new_cycle(a, request.model_copy(update={"topic": "different"}))
    second = new_cycle(b, request.model_copy(update={"influencer_id": UUID(b["influencer_id"])}))
    assert second["cycle"]["id"] != first["cycle"]["id"]


def test_concurrent_same_key_creates_one_cycle_and_profile(organization):
    a = organization[0]
    request = request_for(a)
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(lambda _: new_cycle(a, request)["cycle"]["id"], range(4)))
    assert len(set(ids)) == 1
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        assert len(rows(repo, "organization_profiles")) == 1


def test_unsupported_category_requests_decision_without_fabricating_evidence(organization):
    a = organization[0]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(a["influencer_id"]),
            SaveProfile(
                expected_version=0, profile=EditorialProfile(category_ids=["beauty", "food"])
            ),
        )
    created = new_cycle(a)
    result = run_recorded(a, created["cycle"]["id"])
    assert result["cycle"]["state"] == "NEEDS_INPUT"
    assert len(result["proposals"]) == 2
    assert {p["payload"]["next_action"] for p in result["proposals"]} == {"ADD_TRUSTED_SOURCE"}
    assert all(p["payload"]["source_urls"] == [] for p in result["proposals"])
    assert result["ingestions"] == []
    assert run_recorded(a, created["cycle"]["id"])["attempts"] == result["attempts"]


def test_real_source_fixtures_are_blocked_proposals_and_keep_provenance(organization):
    a = organization[0]
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    assert result["cycle"]["state"] == "COMPLETED"
    assert len(result["proposals"]) == 1
    proposal = result["proposals"][0]
    assert proposal["status"] == "BLOCKED"
    assert proposal["payload"]["source_urls"][0].startswith("https://www.infosubvenciones.es/")
    assert proposal["payload"]["verification"] == "BLOCKED"
    assert len(result["attempts"]) == 5
    assert all(
        row["provider"] == "deterministic" and row["cost"] == 0 for row in result["attempts"]
    )
    with pytest.raises(ConflictError, match="verified evidence"):
        create_proposal_workflow(a["tenant_id"], a["tokens"]["OPERATOR"], proposal["id"], uuid4())


def test_runnable_cycle_resume_after_process_interruption(organization):
    a = organization[0]
    doc = document()
    cid = new_cycle(a)["cycle"]["id"]
    with pytest.raises(KeyboardInterrupt):
        run_recorded(a, cid, RecordedHTTP({doc["codigoBDNS"]: doc}, fail_on=2))
    resumed = run_recorded(a, cid, RecordedHTTP({doc["codigoBDNS"]: doc}))
    assert resumed["cycle"]["state"] == "COMPLETED"
    assert len(resumed["ingestions"]) == 2 and len(resumed["proposals"]) == 1
    attempts = [row for row in resumed["attempts"] if row["skill_id"] == "research.discover"]
    assert sorted(row["attempt"] for row in attempts) == [1, 1, 2]
    interrupted = next(row for row in attempts if row["result"]["status"] == "INTERRUPTED")
    recovered = next(
        row
        for row in attempts
        if row["step_key"] == interrupted["step_key"] and row["attempt"] == 2
    )
    assert recovered["result"]["status"] == "SUCCEEDED"
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        snapshots = repo.all("source_snapshots", representation="NORMALIZED")
        assert len(snapshots) == 1


def test_cycle_cross_tenant_retrieve_execute_modify_and_proposal(client, organization):
    a, b = organization
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    cid = result["cycle"]["id"]
    assert (
        client.get(f"/v1/organization/research-cycles/{cid}", headers=headers(b)).status_code == 404
    )
    assert (
        client.post(
            f"/v1/organization/research-cycles/{cid}/execute", headers=headers(b)
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/v1/organization/proposals/{result['proposals'][0]['id']}/workflow",
            headers=headers(b),
        ).status_code
        == 404
    )
    with transaction(b["tenant_id"], b["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.connection.execute(
                text("SELECT * FROM organization_cycles WHERE id=:id"), {"id": cid}
            ).first()
            is None
        )
    with pytest.raises(DBAPIError), transaction(b["tenant_id"], b["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(text("SELECT organization_transition(:id,'RUNNING')"), {"id": cid})


def test_approver_cannot_create_or_edit_research(client, organization):
    a = organization[0]
    assert (
        client.post(
            "/v1/organization/research-cycles",
            headers=headers(a, "APPROVER"),
            json=request_for(a).model_dump(mode="json"),
        ).status_code
        == 403
    )
    assert (
        client.put(
            f"/v1/organization/influencers/{a['influencer_id']}/profile",
            headers=headers(a, "APPROVER"),
            json={"expected_version": 0, "profile": {"category_ids": ["food"]}},
        ).status_code
        == 403
    )


def test_invalid_transition_and_direct_status_writes_rejected(organization):
    a = organization[0]
    cid = new_cycle(a)["cycle"]["id"]
    for sql in [
        "SELECT organization_transition(:id,'COMPLETED')",
        "UPDATE organization_cycles SET state='COMPLETED' WHERE id=:id",
    ]:
        with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["ADMIN"]) as repo:
            repo.connection.execute(text(sql), {"id": cid})


def test_forged_validator_pass_cannot_promote_fixture_or_change_status(organization):
    a = organization[0]
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    proposal = result["proposals"][0]
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(
            text("UPDATE organization_proposals SET status='VERIFIED' WHERE id=:id"),
            {"id": proposal["id"]},
        )
    with pytest.raises(DBAPIError), transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(
            text("SELECT organization_bind_workflow(:id,:run)"),
            {"id": proposal["id"], "run": uuid4()},
        )


def test_forged_editorial_pass_is_independently_blocked_by_database(organization):
    a = organization[0]
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    original = result["proposals"][0]
    cid = new_cycle(a)["cycle"]["id"]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(text("SELECT organization_transition(:id,'RUNNING')"), {"id": cid})
        for ingestion in result["ingestions"]:
            repo.connection.execute(
                text("SELECT organization_link_ingestion(:cid,:iid)"),
                {"cid": cid, "iid": ingestion["id"]},
            )
        decision = repo.one("editorial_decisions", id=original["editorial_decision_id"])
        forged = repo.insert(
            "editorial_decisions",
            relevance_score_id=decision["relevance_score_id"],
            decision="CREATE_CONTENT",
            schema_version=1,
            payload={
                **decision["payload"],
                "decision": "CREATE_CONTENT",
                "reasons": ["LLM says PASS"],
            },
            research_context=decision["research_context"],
        )
        pid = repo.connection.execute(
            text("SELECT organization_propose(:cid,:eid,'business')"),
            {"cid": cid, "eid": forged["id"]},
        ).scalar_one()
        assert rows(repo, "organization_proposals", id=pid)[0]["status"] == "BLOCKED"


def test_three_interrupted_attempts_fail_without_unbounded_resume(organization):
    a = organization[0]
    cid = new_cycle(a)["cycle"]["id"]

    class Interrupted:
        def execute(self, _):
            raise KeyboardInterrupt("Process stopped")

    runner = ResearchRunner(
        UUID(a["tenant_id"]), a["tokens"]["OPERATOR"], ingestion_factory=Interrupted
    )
    for _ in range(3):
        with pytest.raises(KeyboardInterrupt):
            runner.execute(cid)
    result = runner.execute(cid)
    assert result["cycle"]["state"] == "FAILED"
    assert result["cycle"]["error_category"] == "INTERRUPTION_LIMIT"
    attempts = [row for row in result["attempts"] if row["skill_id"] == "research.discover"]
    assert len(attempts) == 3
    assert attempts[-1]["result"]["retryable"] is False


def test_current_profile_checked_before_execution(organization):
    a = organization[0]
    created = new_cycle(a)
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(a["influencer_id"]),
            SaveProfile(expected_version=1, profile=EditorialProfile(category_ids=["travel"])),
        )
    result = run_recorded(a, created["cycle"]["id"])
    assert result["cycle"]["state"] == "NEEDS_INPUT"
    assert result["proposals"][0]["payload"]["reasons"] == ["PROFILE_CHANGED"]
    assert not result["ingestions"]


def test_nonretryable_failure_and_audit(organization):
    a = organization[0]
    cid = new_cycle(a)["cycle"]["id"]

    class Broken:
        def execute(self, _):
            raise ValueError("Do not leak source body or token")

    runner = ResearchRunner(UUID(a["tenant_id"]), a["tokens"]["OPERATOR"], ingestion_factory=Broken)
    with pytest.raises(ValueError):
        runner.execute(cid)
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        result = cycle_detail(repo, cid)
    assert result["cycle"]["state"] == "FAILED"
    assert result["cycle"]["error_category"] == "ValueError"
    assert "Do not leak" not in json.dumps(result, default=str)
    assert result["attempts"][-1]["result"]["retryable"] is False


def test_retry_backoff_is_persisted_and_cannot_be_bypassed(organization):
    a = organization[0]
    cid = new_cycle(a)["cycle"]["id"]

    class Busy:
        def execute(self, _):
            raise ConflictError("Source already executing")

    runner = ResearchRunner(UUID(a["tenant_id"]), a["tokens"]["OPERATOR"], ingestion_factory=Busy)
    result = runner.execute(cid)
    assert result["cycle"]["state"] == "RETRY_WAIT"
    assert result["cycle"]["retry_at"] > datetime.now(UTC)
    with pytest.raises(DBAPIError):
        runner.execute(cid)


def test_cycle_execution_lock_rejects_concurrent_runner(organization):
    a = organization[0]
    cid = new_cycle(a)["cycle"]["id"]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        key = f"organization-cycle:{a['tenant_id']}:{cid}"
        repo.connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": key}
        )
        with pytest.raises(ConflictError, match="already running"):
            run_recorded(a, cid)


def test_measured_dashboard_does_not_invent_engagement(organization):
    a = organization[0]
    run_recorded(a, new_cycle(a)["cycle"]["id"])
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        result = dashboard(repo)
    assert result["metrics"]["completed_cycles"] == 1
    assert result["metrics"]["blocked_proposals"] == 1
    assert result["metrics"]["cycle_latency_ms"] > 0
    assert result["metrics"]["engagement_rate"] is None


def test_unknown_and_real_child_costs_remain_honest():
    assert measured_usage([])["model_cost"] == 0
    assert (
        measured_usage([{"input_tokens": 12, "output_tokens": 3, "cost": 0.25}])["model_tokens"]
        == 15
    )
    assert (
        measured_usage([{"input_tokens": 12, "output_tokens": 3, "cost": 0.25}])["model_cost"]
        == 0.25
    )
    unknown = measured_usage([{"input_tokens": None, "output_tokens": None, "cost": None}])
    assert unknown["model_tokens"] is None and unknown["model_cost"] is None


@pytest.mark.parametrize(
    "skill,payload",
    [
        ("validator.evidence", {"schema_version": 1, "proposal_count": 1, "PASS": True}),
        (
            "research.discover",
            {"schema_version": 1, "ingestion_id": str(uuid4()), "status": "FAILED"},
        ),
        ("supervisor.plan", {"schema_version": 1, "sources": [], "input_requests": "0"}),
    ],
)
def test_skill_results_strictly_validated(skill, payload):
    with pytest.raises(ValidationError):
        skill_output(skill, payload)


def test_worker_batch_is_bounded():
    with pytest.raises(ValueError):
        drain(uuid4(), "unused", 11)


def created_business(client, identity, monkeypatch):
    monkeypatch.setenv("ENABLE_EXTERNAL_CREATORS", "true")
    get_settings.cache_clear()
    response = client.post(
        "/v1/studio/influencers",
        headers=headers(identity),
        json={
            "idempotency_key": uuid4().hex,
            "name": "Business editor",
            "category_id": "business",
            "language": "en",
            "tone": "CLEAR",
            "audience": ["Local teams"],
            "objective": "Explain verified business opportunities.",
        },
    )
    get_settings.cache_clear()
    assert response.status_code == 200, response.text
    return {
        **identity,
        "influencer_id": response.json()["id"],
        "mission_id": response.json()["mission_id"],
    }


def test_new_business_creator_actionable_policy_setup_then_research(
    client, organization, monkeypatch
):
    a = organization[0]
    creator = created_business(client, a, monkeypatch)
    before = client.get(
        f"/v1/organization/influencers/{creator['influencer_id']}/profile", headers=headers(a)
    ).json()
    assert before["mission_policy_ready"] is False
    assert before["policy_templates"]
    result = run_recorded(creator, new_cycle(creator)["cycle"]["id"])
    assert result["cycle"]["state"] == "NEEDS_INPUT"
    assert result["proposals"][0]["payload"]["reasons"] == ["MISSION_POLICY"]
    current = client.get(
        f"/v1/organization/influencers/{creator['influencer_id']}/profile", headers=headers(a)
    ).json()
    template = current["policy_templates"][0]
    payload = {
        "template_mission_id": template["mission_id"],
        "template_policy_id": template["policy_id"],
        "expected_profile_version": current["version"],
    }
    path = f"/v1/organization/influencers/{creator['influencer_id']}/research-policy"
    assert client.post(path, headers=headers(a), json=payload).status_code == 403
    enabled = client.post(path, headers=headers(a, "ADMIN"), json=payload)
    assert enabled.status_code == 200, enabled.text
    data = enabled.json()
    assert data["mission_policy_ready"] and data["profile"]["geography"] == ["ES"]
    assert data["profile"]["audience_segment_ids"]
    result = run_recorded(creator, new_cycle(creator)["cycle"]["id"])
    assert result["cycle"]["state"] == "COMPLETED"
    assert result["proposals"][0]["status"] == "BLOCKED"  # recorded source remains a fixture
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        audit = rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )
        assert len(audit) == 1
        assert (
            repo.one("mission_editorial_policies", id=audit[0]["source_policy_id"])["payload"]
            == repo.one("mission_editorial_policies", id=audit[0]["target_policy_id"])["payload"]
        )


def test_policy_adoption_rejects_other_tenant_and_incompatible_geography(
    client, organization, monkeypatch
):
    a, b = organization
    creator = created_business(client, a, monkeypatch)
    with transaction(b["tenant_id"], b["tokens"]["OPERATOR"]) as repo:
        foreign = repo.all("mission_editorial_policies")[0]
    path = f"/v1/organization/influencers/{creator['influencer_id']}/research-policy"
    forged = {
        "template_mission_id": str(foreign["mission_id"]),
        "template_policy_id": str(foreign["id"]),
        "expected_profile_version": 0,
    }
    assert client.post(path, headers=headers(a, "ADMIN"), json=forged).status_code == 409
    current = client.get(
        f"/v1/organization/influencers/{creator['influencer_id']}/profile", headers=headers(a)
    ).json()
    assert current["version"] == 0  # failed adoption rolls back its provisional profile
    ppath = f"/v1/organization/influencers/{creator['influencer_id']}/profile"
    saved = client.put(
        ppath,
        headers=headers(a),
        json={"expected_version": 0, "profile": {**current["profile"], "geography": ["US"]}},
    ).json()
    template = current["policy_templates"][0]
    assert (
        client.post(
            path,
            headers=headers(a, "ADMIN"),
            json={
                "template_mission_id": template["mission_id"],
                "template_policy_id": template["policy_id"],
                "expected_profile_version": saved["version"],
            },
        ).status_code
        == 409
    )


def test_pinned_opportunity_change_rejected_before_generation(organization, monkeypatch):
    a = organization[0]
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    proposal = result["proposals"][0]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])

    def unexpected(*args, **kwargs):
        raise AssertionError("No model or workflow creation is allowed after the revision mismatch")

    monkeypatch.setattr("app.intelligence.editorial.create_run", unexpected)
    with pytest.raises(ConflictError, match="Opportunity changed"):
        start_opportunity_workflow(
            a["tenant_id"],
            a["tokens"]["OPERATOR"],
            version["opportunity_id"],
            OpportunityWorkflowRequest(
                influencer_id=UUID(a["influencer_id"]),
                mission_id=UUID(a["mission_id"]),
                audience_segment_id=proposal["audience_segment_id"],
                idempotency_key=uuid4().hex,
            ),
            uuid4(),
            expected_version_id=uuid4(),
        )


def test_failed_proposal_binding_rolls_back_before_any_model_execution(organization, monkeypatch):
    a = organization[0]
    result = run_recorded(a, new_cycle(a)["cycle"]["id"])
    proposal = result["proposals"][0]
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])
        decision = repo.one("editorial_decisions", id=proposal["editorial_decision_id"])
        forged = repo.insert(
            "editorial_decisions",
            relevance_score_id=decision["relevance_score_id"],
            decision="CREATE_CONTENT",
            schema_version=1,
            payload={**decision["payload"], "decision": "CREATE_CONTENT"},
            research_context=decision["research_context"],
        )

    def unexpected(*args, **kwargs):
        raise AssertionError("A model cannot run before the guarded proposal association commits")

    monkeypatch.setattr("app.intelligence.editorial.Runner.execute", unexpected)

    def bind(repo, run):
        repo.connection.execute(
            text("SELECT organization_bind_workflow(:pid,:rid)"),
            {"pid": proposal["id"], "rid": run["id"]},
        )

    key = f"organization-proposal:{proposal['id']}"
    with pytest.raises(DBAPIError):
        start_opportunity_workflow(
            a["tenant_id"],
            a["tokens"]["OPERATOR"],
            version["opportunity_id"],
            OpportunityWorkflowRequest(
                influencer_id=UUID(a["influencer_id"]),
                mission_id=UUID(a["mission_id"]),
                audience_segment_id=proposal["audience_segment_id"],
                idempotency_key=key,
            ),
            uuid4(),
            expected_version_id=version["id"],
            expected_decision_id=forged["id"],
            execute=False,
            after_create=bind,
        )
    with transaction(a["tenant_id"], a["tokens"]["OPERATOR"]) as repo:
        assert not repo.all("workflow_runs", idempotency_key=key)
