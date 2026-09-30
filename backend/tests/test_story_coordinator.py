"""Disposable DB contracts. Synthetic HTTP is local; no official/model provider is contacted."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5

import httpx
import pytest
import test_organization as organization_helpers
from conftest import headers
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_billing_integration import reserve as reserve_quota
from test_organization import created_business, run_recorded

from app.billing.admin import enroll
from app.config import get_settings
from app.db.repository import transaction
from app.intelligence.http import OfficialHTTP, SourceUnavailable
from app.intelligence.ingestion import IngestionRunner
from app.organization import service, stories
from app.organization.schemas import (
    ConfigureResearchDefault,
    EditorialProfile,
    SaveProfile,
    StoryGenerationRequest,
    StoryResearchRequest,
)
from app.organization.service import ResearchRunner, create_cycle, profile, rows, save_profile
from app.services.workflows import Runner

organization = organization_helpers.organization


def story_request(identity, **changes):
    return StoryGenerationRequest(
        creator_id=UUID(identity["influencer_id"]), idempotency_key=uuid4().hex, **changes
    )


def source_document(*, days=10, title="Programa para empresas y pymes"):
    today = datetime.now(UTC).date()
    return {
        "codigoBDNS": str(10**10 + uuid4().int % 10**10),
        "descripcion": title,
        "organo": {"nivel1": "Administración de prueba"},
        "fechaRecepcion": today.isoformat(),
        "fechaInicioSolicitud": (today - timedelta(days=2)).isoformat(),
        "fechaFinSolicitud": (today + timedelta(days=days)).isoformat(),
        "tiposBeneficiarios": [{"descripcion": "PYMES"}],
        "regiones": [{"descripcion": "ES - España"}],
        "sectores": [],
        "presupuestoTotal": 75000,
    }


def transport_factory(identity, docs=None, calls=None):
    """Exercise trusted transport/parser/DB validation without treating recorded fixtures as live."""
    docs = docs if docs is not None else [source_document()]
    by_code = {item["codigoBDNS"]: item for item in docs}
    calls = calls if calls is not None else []

    def respond(request):
        calls.append(str(request.url))
        if request.url.host == "www.boe.es":
            return httpx.Response(200, json={})
        if "busqueda" in request.url.path:
            return httpx.Response(
                200,
                json={"content": [{"numeroConvocatoria": code} for code in by_code], "last": True},
            )
        return httpx.Response(200, json=by_code[request.url.params["numConv"]])

    def factory():
        return ResearchRunner(
            UUID(identity["tenant_id"]),
            identity["tokens"]["OPERATOR"],
            ingestion_factory=lambda: IngestionRunner(
                identity["tenant_id"],
                identity["ingestor"],
                OfficialHTTP(
                    ["www.infosubvenciones.es", "www.boe.es"],
                    transport=httpx.MockTransport(respond),
                    sleep=lambda _: None,
                ),
            ),
        )

    return factory


def generate(identity, request=None, factory=None):
    return stories.generate_story(
        UUID(identity["tenant_id"]),
        identity["tokens"]["OPERATOR"],
        request or story_request(identity),
        uuid4(),
        research_factory=factory or transport_factory(identity),
    )


def default_request(identity, **changes):
    with transaction(identity["tenant_id"], identity["tokens"]["ADMIN"]) as repo:
        policy = max(
            repo.all("mission_editorial_policies", mission_id=UUID(identity["mission_id"])),
            key=lambda item: item["version"],
        )
    return ConfigureResearchDefault.model_validate(
        {
            "category_id": "business",
            "country": "ES",
            "template_mission_id": UUID(identity["mission_id"]),
            "template_policy_id": policy["id"],
            "audience_segment_ids": [uuid5(UUID(identity["tenant_id"]), "audience:GENERIC_SMB")],
            "expected_version": 0,
            "enabled": True,
            **changes,
        }
    )


def configure_default(identity, data=None):
    with transaction(identity["tenant_id"], identity["tokens"]["ADMIN"]) as repo:
        return service.configure_research_default(repo, data or default_request(identity))


@pytest.mark.parametrize(
    "change",
    [
        {"topic": " padded "},
        {"topic": "hidden\ntext"},
        {"topic": 2},
        {"idempotency_key": ""},
        {"execution_mode": "OPENAI"},
        {"allow_model_spend": True},
    ],
)
def test_story_request_rejects_implicit_paid_mode_and_invalid_input(change):
    with pytest.raises(ValidationError):
        StoryGenerationRequest.model_validate_json(
            json.dumps({"creator_id": str(uuid4()), "idempotency_key": "same", **change})
        )


def test_official_story_reaches_review_with_exact_lineage_and_no_auto_approval(
    organization, monkeypatch
):
    identity = organization[0]
    monkeypatch.setenv("AI_MOCK_MODE", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unusable-test-key")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.ai.runtime.execute_creator",
        lambda *args: pytest.fail("Persisted deterministic choice must prohibit paid writing"),
    )
    try:
        output = generate(identity)
        assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
        assert output.workflow.state == "AWAITING_APPROVAL"
        assert output.cycle.cycle["request"]["execution_mode"] == "DETERMINISTIC"
        assert output.selected_proposal_id is not None and not output.blockers
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            run = repo.one("workflow_runs", id=output.workflow.id)
            assert run["asset_version_id"] and run["research_version_id"] and run["qa_report_id"]
            assert not repo.all("approval_records", workflow_run_id=run["id"])
            assert not repo.all("text_ai_attempts", workflow_run_id=run["id"])
            assert {
                row["provider"] for row in repo.all("skill_runs", workflow_run_id=run["id"])
            } == {"deterministic"}
            assert all(
                row["cost"] == 0 for row in repo.all("cost_events", workflow_run_id=run["id"])
            )
            binding = repo.one("workflow_opportunities", workflow_run_id=run["id"])
            selected = next(
                item for item in output.cycle.proposals if item["id"] == output.selected_proposal_id
            )
            assert binding["opportunity_version_id"] == selected["opportunity_version_id"]
    finally:
        get_settings.cache_clear()


def test_story_replay_does_not_discover_or_create_another_workflow(organization):
    identity = organization[0]
    request = story_request(identity)
    calls = []
    factory = transport_factory(identity, calls=calls)
    first = generate(identity, request, factory)
    count = len(calls)
    second = generate(identity, request, factory)
    assert second.workflow == first.workflow
    assert second.selected_proposal_id == first.selected_proposal_id
    assert len(calls) == count
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert len(rows(repo, "organization_cycles")) == 1
        assert len(rows(repo, "organization_proposal_workflows")) == 1


def test_story_same_key_changed_input_conflicts_before_more_discovery(organization):
    identity = organization[0]
    request = story_request(identity)
    first = generate(identity, request)
    with pytest.raises(DBAPIError):
        generate(
            identity,
            request.model_copy(update={"topic": "different"}),
            lambda: pytest.fail("No discovery"),
        )
    assert first.cycle.cycle["request"]["topic"] == ""


def test_story_concurrent_same_key_has_one_cycle_selection_and_workflow(organization):
    identity = organization[0]
    request = story_request(identity)
    factory = transport_factory(identity)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: generate(identity, request, factory), range(2)))
    assert len({output.cycle.cycle["id"] for output in results}) == 1
    assert {output.status for output in results} <= {"READY_FOR_REVIEW", "RETRY_WAIT"}
    final = generate(identity, request, factory)
    assert final.status == "READY_FOR_REVIEW"
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert len(rows(repo, "organization_proposal_workflows")) == 1


def test_coordinator_selects_highest_current_verified_score_deterministically(organization):
    identity = organization[0]
    output = generate(
        identity,
        factory=transport_factory(
            identity,
            [
                source_document(days=28, title="Programa para empresas de servicios"),
                source_document(days=7, title="Convocatoria de innovación para pymes"),
            ],
        ),
    )
    eligible = [item for item in output.cycle.proposals if item["status"] == "VERIFIED"]
    assert len(eligible) == 2
    expected = min(
        eligible,
        key=lambda item: (-item["payload"]["score"], item["proposal_key"], str(item["id"])),
    )
    assert output.selected_proposal_id == expected["id"]


def test_process_interruption_after_binding_resumes_free_through_generic_workflow_api(
    organization, monkeypatch
):
    identity = organization[0]
    request = story_request(identity)
    original = Runner.execute
    monkeypatch.setattr(Runner, "execute", lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        generate(identity, request)
    monkeypatch.setattr(Runner, "execute", original)
    monkeypatch.setenv("AI_MOCK_MODE", "false")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-unusable-test-key")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.ai.runtime.execute_creator", lambda *args: pytest.fail("No model call on resume")
    )
    try:
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            binding = rows(repo, "organization_proposal_workflows")[0]
        resumed = Runner(identity["tenant_id"], identity["tokens"]["OPERATOR"]).execute(
            binding["workflow_run_id"]
        )
        assert resumed["state"] == "AWAITING_APPROVAL"
        assert generate(identity, request).workflow.id == resumed["id"]
    finally:
        get_settings.cache_clear()


def test_recorded_fixtures_remain_blocked_without_workflow(organization):
    identity = organization[0]

    class Recorded:
        def execute(self, cycle_id):
            return run_recorded(identity, cycle_id)

    output = generate(identity, factory=Recorded)
    assert output.status == "NEEDS_INPUT" and output.workflow is None
    assert output.blockers[0].code == "EVIDENCE_VALIDATION_BLOCKED"
    assert output.cycle.proposals[0]["status"] == "BLOCKED"


def test_unsupported_category_returns_action_without_contacting_source(organization):
    identity = organization[0]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(identity["influencer_id"]),
            SaveProfile(expected_version=0, profile=EditorialProfile(category_ids=["beauty"])),
        )
    calls = []
    output = generate(identity, factory=transport_factory(identity, calls=calls))
    assert output.status == "NEEDS_INPUT" and output.blockers[0].code == "SOURCE_COVERAGE"
    assert output.blockers[0].action == "ADD_SOURCE" and not calls


def test_saved_retry_time_prevents_premature_source_replay(organization):
    identity = organization[0]

    class Unavailable:
        def execute(self, _):
            raise SourceUnavailable("Provider body and credentials must remain hidden")

    request = story_request(identity)

    def factory():
        return ResearchRunner(
            UUID(identity["tenant_id"]),
            identity["tokens"]["OPERATOR"],
            ingestion_factory=Unavailable,
        )

    first = generate(identity, request, factory)
    assert first.status == "RETRY_WAIT" and first.blockers[0].retry_at > datetime.now(UTC)
    again = generate(identity, request, lambda: pytest.fail("No call before retry time"))
    assert again.blockers == first.blockers
    assert "credentials" not in again.model_dump_json()


def test_terminal_research_failure_is_safe_and_persisted(organization):
    identity = organization[0]

    class Broken:
        def execute(self, _):
            raise ValueError("raw-source-secret")

    request = story_request(identity)
    output = generate(
        identity,
        request,
        lambda: ResearchRunner(
            UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], ingestion_factory=Broken
        ),
    )
    assert output.status == "FAILED" and output.cycle.cycle["state"] == "FAILED"
    assert "raw-source-secret" not in output.model_dump_json()
    assert (
        generate(identity, request, lambda: pytest.fail("No failed cycle replay")).status
        == "FAILED"
    )


def test_api_permission_cross_tenant_and_strict_input(client, organization):
    identity, other = organization
    data = story_request(identity).model_dump(mode="json")
    endpoint = "/v1/organization/story-generations"
    assert (
        client.post(endpoint, headers=headers(identity, "APPROVER"), json=data).status_code == 403
    )
    assert client.post(endpoint, headers=headers(other), json=data).status_code == 404
    assert (
        client.post(
            endpoint, headers=headers(identity), json=data | {"execution_mode": "OPENAI"}
        ).status_code
        == 422
    )


def test_quota_exhaustion_is_actionable_before_discovery(database, organization):
    identity = organization[0]
    with database.begin() as conn:
        enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=uuid5(UUID(identity["tenant_id"]), "ADMIN"),
            environment="sandbox",
            reason="Disposable quota guard test",
        )
    for _ in range(3):
        reserve_quota(database, identity)
    output = generate(identity, factory=lambda: pytest.fail("No source call while exhausted"))
    assert output.status == "NEEDS_INPUT" and output.blockers[0].code == "CAROUSEL_LIMIT_REACHED"
    assert output.cycle.cycle["state"] == "QUEUED"
    assert not output.cycle.ingestions


def test_default_requires_admin_and_exact_owned_compatible_policy(client, organization):
    identity, other = organization
    data = default_request(identity)
    endpoint = "/v1/organization/research-defaults"
    assert (
        client.post(
            endpoint, headers=headers(identity), json=data.model_dump(mode="json")
        ).status_code
        == 403
    )
    assert (
        client.post(
            endpoint, headers=headers(other, "ADMIN"), json=data.model_dump(mode="json")
        ).status_code
        == 409
    )
    assert (
        client.post(
            endpoint,
            headers=headers(identity, "ADMIN"),
            json=data.model_dump(mode="json") | {"country": "US"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            endpoint,
            headers=headers(identity, "ADMIN"),
            json=data.model_dump(mode="json") | {"category_id": "beauty"},
        ).status_code
        == 409
    )


def test_new_business_creator_uses_reviewed_default_without_user_metadata(
    client, organization, monkeypatch
):
    identity = organization[0]
    binding = configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        before = profile(repo, UUID(creator["influencer_id"]))
        assert before["research_default"]["ready"] and before["version"] == 0
        assert not repo.all("mission_editorial_policies", mission_id=UUID(creator["mission_id"]))
    output = generate(creator)
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        after = profile(repo, UUID(creator["influencer_id"]))
        assert after["profile"]["geography"] == ["ES"] and after["mission_policy_ready"]
        adoption = rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )
        assert len(adoption) == 1 and adoption[0]["default_binding_id"] == binding["id"]
        assert not repo.all("approval_records", workflow_run_id=output.workflow.id)


def test_configured_spain_default_never_overwrites_explicit_us_geography(
    client, organization, monkeypatch
):
    identity = organization[0]
    configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        saved = save_profile(
            repo,
            UUID(creator["influencer_id"]),
            SaveProfile(
                expected_version=0,
                profile=EditorialProfile(
                    category_ids=["business"], geography=["US"], topics=["Local services"]
                ),
            ),
        )
        assert not saved["research_default"]["ready"]
    calls = []
    output = generate(creator, factory=transport_factory(creator, calls=calls))
    assert output.status == "NEEDS_INPUT" and output.blockers[0].code == "GEOGRAPHY"
    assert not calls
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert profile(repo, UUID(creator["influencer_id"]))["profile"]["geography"] == ["US"]
        assert not rows(
            repo, "organization_policy_adoptions", influencer_id=UUID(creator["influencer_id"])
        )


def test_default_disable_is_immutable_and_revokes_pending_adoption(
    client, organization, monkeypatch
):
    identity = organization[0]
    binding = configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    configure_default(identity, default_request(identity, expected_version=1, enabled=False))
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not profile(repo, UUID(creator["influencer_id"]))["research_default"]["ready"]
    with (
        pytest.raises(DBAPIError),
        transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
    ):
        repo.connection.execute(
            text("SELECT organization_apply_default(:iid,:binding)"),
            {"iid": creator["influencer_id"], "binding": binding["id"]},
        )
    with (
        pytest.raises(DBAPIError),
        transaction(identity["tenant_id"], identity["tokens"]["ADMIN"]) as repo,
    ):
        repo.connection.execute(
            text("UPDATE organization_research_defaults SET enabled=true WHERE id=:id"),
            {"id": binding["id"]},
        )


def test_stale_research_default_revision_conflicts(organization):
    identity = organization[0]
    data = default_request(identity)
    configure_default(identity, data)
    with pytest.raises(DBAPIError):
        configure_default(identity, data)


def test_same_key_does_not_reconfigure_a_saved_profile_after_default_added(
    client, organization, monkeypatch
):
    identity = organization[0]
    creator = created_business(client, identity, monkeypatch)
    request = story_request(creator)
    first = generate(creator, request)
    configure_default(identity)
    # A request already saved without a policy remains exact historical research.
    again = generate(creator, request)
    assert again.cycle.cycle["id"] == first.cycle.cycle["id"]
    assert again.cycle.cycle["profile_id"] == first.cycle.cycle["profile_id"]
    assert again.blockers[0].code == "MISSION_POLICY"
    saved = create_cycle(
        UUID(identity["tenant_id"]),
        identity["tokens"]["OPERATOR"],
        StoryResearchRequest(
            influencer_id=UUID(creator["influencer_id"]), idempotency_key=uuid4().hex
        ),
        uuid4(),
    )
    assert first.status == "NEEDS_INPUT"
    # A new key may apply the explicitly configured default; the older cycle is unchanged.
    assert saved["cycle"]["profile_id"] != first.cycle.cycle["profile_id"]


def test_stale_profile_prevents_draft_from_completed_cycle(organization, monkeypatch):
    identity = organization[0]
    request = story_request(identity)
    original = stories.create_proposal_workflow
    monkeypatch.setattr(
        stories,
        "create_proposal_workflow",
        lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    with pytest.raises(KeyboardInterrupt):
        generate(identity, request)
    monkeypatch.setattr(stories, "create_proposal_workflow", original)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        current = profile(repo, UUID(identity["influencer_id"]))
        save_profile(
            repo,
            UUID(identity["influencer_id"]),
            SaveProfile(
                expected_version=current["version"],
                profile=EditorialProfile.model_validate_json(
                    json.dumps({**current["profile"], "topics": ["New direction"]})
                ),
            ),
        )
    output = generate(identity, request)
    assert output.status == "NEEDS_INPUT" and output.workflow is None
    assert output.blockers[0].code == "PROFILE_CHANGED"


def test_new_conflict_skips_higher_ranked_proposal_before_creating_workflow(
    organization, monkeypatch
):
    identity = organization[0]
    request = story_request(identity)
    factory = transport_factory(
        identity,
        [
            source_document(days=8, title="Programa prioritario para empresas"),
            source_document(days=25, title="Convocatoria alternativa para pymes"),
        ],
    )
    original = stories.create_proposal_workflow
    monkeypatch.setattr(
        stories,
        "create_proposal_workflow",
        lambda *args: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    with pytest.raises(KeyboardInterrupt):
        generate(identity, request, factory)
    monkeypatch.setattr(stories, "create_proposal_workflow", original)
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        proposals = rows(repo, "organization_proposals")
        highest = min(
            proposals,
            key=lambda item: (-item["payload"]["score"], item["proposal_key"], str(item["id"])),
        )
        version = repo.one("opportunity_versions", id=highest["opportunity_version_id"])
    with transaction(identity["tenant_id"], identity["ingestor"]) as repo:
        # Synthetic conflict record tests selection currentness without altering immutable evidence.
        repo.connection.execute(
            text(
                "INSERT INTO verification_conflicts(tenant_id,opportunity_id,field,left_snapshot_id,right_snapshot_id,left_value,right_value) "
                "VALUES(:tenant,:opportunity,'title',:source,:source,'\"left\"'::jsonb,'\"right\"'::jsonb)"
            ),
            {
                "tenant": identity["tenant_id"],
                "opportunity": version["opportunity_id"],
                "source": version["source_snapshot_id"],
            },
        )
    output = generate(identity, request, factory)
    assert output.status == "READY_FOR_REVIEW"
    assert output.selected_proposal_id != highest["id"]


def test_new_policy_version_invalidates_default_until_admin_reviews_again(
    client, database, organization, monkeypatch
):
    identity = organization[0]
    binding = configure_default(identity)
    creator = created_business(client, identity, monkeypatch)
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO mission_editorial_policies(tenant_id,mission_id,version,schema_version,payload) "
                "SELECT tenant_id,mission_id,version+1,schema_version,payload FROM mission_editorial_policies WHERE id=:id"
            ),
            {"id": binding["template_policy_id"]},
        )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not profile(repo, UUID(creator["influencer_id"]))["research_default"]["ready"]
    with (
        pytest.raises(DBAPIError),
        transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
    ):
        repo.connection.execute(
            text("SELECT organization_apply_default(:iid,:binding)"),
            {"iid": creator["influencer_id"], "binding": binding["id"]},
        )


def test_default_configuration_concurrent_expected_version_has_one_winner(organization):
    identity = organization[0]
    data = default_request(identity)

    def attempt():
        try:
            return configure_default(identity, data)["id"]
        except DBAPIError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: attempt(), range(2)))
    assert sum(value is not None for value in outcomes) == 1


def test_database_preserves_free_choice_and_blocks_paid_text_insert(database, organization):
    identity = organization[0]
    output = generate(identity)
    assert output.workflow is not None
    with pytest.raises(DBAPIError, match="deterministic text execution"), database.begin() as conn:
        # A reservation's transaction reaches this same BEFORE INSERT guard before provider I/O.
        conn.execute(
            text("INSERT INTO text_ai_attempts(tenant_id,workflow_run_id) VALUES(:tenant,:run)"),
            {
                "tenant": identity["tenant_id"],
                "run": output.workflow.id,
            },
        )
    with pytest.raises(DBAPIError, match="identity is immutable"), database.begin() as conn:
        conn.execute(
            text("UPDATE organization_cycles SET request=request-'execution_mode' WHERE id=:id"),
            {"id": output.cycle.cycle["id"]},
        )


def test_explicit_second_proposal_cannot_create_second_coordinated_workflow(organization):
    identity = organization[0]
    output = generate(
        identity,
        factory=transport_factory(
            identity,
            [
                source_document(days=8, title="Programa para empresas industriales"),
                source_document(days=9, title="Convocatoria para pymes culturales"),
            ],
        ),
    )
    other = next(
        item
        for item in output.cycle.proposals
        if item["id"] != output.selected_proposal_id and item["status"] == "VERIFIED"
    )
    with pytest.raises(DBAPIError):
        service.create_proposal_workflow(
            identity["tenant_id"], identity["tokens"]["OPERATOR"], other["id"], uuid4()
        )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert len(rows(repo, "organization_proposal_workflows")) == 1
        assert len(repo.all("workflow_runs")) == 1


def test_null_or_paid_execution_mode_rejected_by_database(organization):
    identity = organization[0]
    request = story_request(identity)
    saved = create_cycle(
        UUID(identity["tenant_id"]),
        identity["tokens"]["OPERATOR"],
        StoryResearchRequest(
            influencer_id=request.creator_id, idempotency_key=request.idempotency_key
        ),
        uuid4(),
    )
    for mode in (None, "OPENAI", 1):
        with (
            pytest.raises(DBAPIError),
            transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo,
        ):
            repo.connection.execute(
                text(
                    "SELECT organization_create_cycle(:pid,:key,CAST(:data AS jsonb),:correlation)"
                ),
                {
                    "pid": saved["cycle"]["profile_id"],
                    "key": uuid4().hex,
                    "data": json.dumps({**saved["cycle"]["request"], "execution_mode": mode}),
                    "correlation": uuid4(),
                },
            )
