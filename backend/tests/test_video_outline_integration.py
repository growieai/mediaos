"""Disposable PostgreSQL quota/lineage contracts, with no paid or external calls."""

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event
from uuid import UUID, uuid4, uuid5

import pytest
import test_organization as organization_helpers
from conftest import headers
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_billing_integration import reserve as reserve_usage
from test_creation_intent_integration import cycle, request_for, save_intent
from test_media_integration import budget, finish, profile, reserve, sql, synthetic_result
from test_media_integration import forbid_media_network as forbid_network_fixture
from test_story_coordinator import generate, story_request, transport_factory
from test_text_ai_integration import configure
from test_visual_workflow import approve_content

from app.ai.structured import SelectionSettings
from app.billing.admin import enroll
from app.billing.purposes import workflow_output_purposes
from app.config import get_settings
from app.db.repository import canonical_hash, transaction
from app.intelligence import editorial
from app.intelligence.editorial import start_opportunity_workflow
from app.intelligence.schemas import OpportunityWorkflowRequest
from app.organization.schemas import EditorialProfile, ResearchRequest, SaveProfile
from app.organization.service import create_cycle, create_proposal_workflow, save_profile
from app.organization.service import profile as editorial_profile
from app.rendering.seed import seed_visual_config
from app.services.workflows import ConflictError, Runner
from app.video import model
from app.video import service as video_service
from app.video.schemas import (
    CustomerPlanRequest,
    PlanDecision,
    PlanRequest,
    PrepareMedia,
    VideoBrief,
)

organization = organization_helpers.organization
forbid_media_network = forbid_network_fixture


def enroll_customer(database, identity, *, environment="live"):
    with database.begin() as conn:
        return enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=uuid5(UUID(identity["tenant_id"]), "ADMIN"),
            environment=environment,
            reason="Disposable video-outline quota regression",
        )


def usage(database, identity):
    with database.begin() as conn:
        return list(
            conn.execute(
                text(
                    "SELECT kind,operation_id,status FROM private.billing_usage "
                    "WHERE tenant_id=:tenant ORDER BY created_at,id"
                ),
                {"tenant": UUID(identity["tenant_id"])},
            ).mappings()
        )


def outline(identity):
    preferences = save_intent(identity)
    request = request_for(identity, preferences)
    output = generate(identity, request)
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    assert output.workflow.output_purpose == "VIDEO_OUTLINE"
    return output, request


def marker(identity, workflow_id):
    return sql(
        identity,
        "SELECT count(*) FROM workflow_output_purposes WHERE workflow_run_id=:id",
        {"id": workflow_id},
    )


def captured(identity, *, bind_in_creation=False):
    preferences = save_intent(identity)
    detail = cycle(identity, request_for(identity, preferences))
    detail = transport_factory(identity)().execute(detail["cycle"]["id"])
    proposal = next(item for item in detail["proposals"] if item["status"] == "VERIFIED")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])

    def bind_during_creation(repo, run):
        repo.connection.execute(
            text("SELECT organization_bind_workflow(:proposal,:workflow)"),
            {"proposal": proposal["id"], "workflow": run["id"]},
        )

    run = start_opportunity_workflow(
        identity["tenant_id"],
        identity["tokens"]["OPERATOR"],
        version["opportunity_id"],
        OpportunityWorkflowRequest(
            influencer_id=UUID(identity["influencer_id"]),
            mission_id=UUID(identity["mission_id"]),
            audience_segment_id=proposal["audience_segment_id"],
            idempotency_key=f"organization-proposal:{proposal['id']}",
        ),
        uuid4(),
        expected_version_id=proposal["opportunity_version_id"],
        expected_decision_id=proposal["editorial_decision_id"],
        execute=False,
        after_create=bind_during_creation if bind_in_creation else None,
    )
    assert run["state"] == "SOURCE_CAPTURED"
    assert marker(identity, run["id"]) == int(bind_in_creation)
    return run, proposal, detail


def bind(identity, run, proposal):
    sql(
        identity,
        "SELECT organization_bind_workflow(:proposal,:workflow)",
        {"proposal": proposal["id"], "workflow": run["id"]},
    )


@pytest.mark.parametrize("mode", ["AUTO", "CEO"])
def test_exhausted_carousels_do_not_block_available_video_outline(database, organization, mode):
    identity = organization[0]
    enroll_customer(database, identity)
    for _ in range(3):
        reserve_usage(database, identity)
    before = usage(database, identity)
    preferences = save_intent(identity, mode)
    output = generate(identity, request_for(identity, preferences))
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    assert output.workflow.output_purpose == "VIDEO_OUTLINE"
    assert usage(database, identity) == before
    assert marker(identity, output.workflow.id) == 1
    assert not sql(
        identity,
        "SELECT EXISTS(SELECT 1 FROM approval_records WHERE workflow_run_id=:id)",
        {"id": output.workflow.id},
    )


def test_exhausted_video_blocks_outline_before_source_calls(database, organization):
    identity = organization[0]
    enroll_customer(database, identity)
    reserve_usage(database, identity, kind="VIDEO")
    preferences = save_intent(identity)
    output = generate(
        identity,
        request_for(identity, preferences),
        lambda: pytest.fail("No source call after video allowance exhaustion"),
    )
    assert output.status == "NEEDS_INPUT"
    assert output.blockers[0].code == "VIDEO_ALLOWANCE_EXHAUSTED"
    assert output.cycle.cycle["state"] == "QUEUED" and not output.cycle.ingestions
    assert [row["kind"] for row in usage(database, identity)] == ["VIDEO"]


def test_ceo_suggested_topics_exact_selection_uses_video_not_exhausted_carousel_allowance(
    database, organization
):
    identity = organization[0]
    enroll_customer(database, identity)
    for _ in range(3):
        reserve_usage(database, identity)
    before = usage(database, identity)
    preferences = save_intent(identity, "CEO", "VIDEO")
    request = ResearchRequest(
        influencer_id=UUID(identity["influencer_id"]),
        idempotency_key=uuid4().hex,
        creation_mode="CEO",
        preferred_output_format="VIDEO",
        expected_profile_version=preferences["version"],
        topic_selection="SUGGESTIONS",
    )
    created = create_cycle(identity["tenant_id"], identity["tokens"]["OPERATOR"], request, uuid4())
    assert created["cycle"]["request"]["topic_selection"] == "SUGGESTIONS"
    detail = transport_factory(identity)().execute(created["cycle"]["id"])
    selected = next(item for item in detail["proposals"] if item["status"] == "VERIFIED")
    run = create_proposal_workflow(
        identity["tenant_id"], identity["tokens"]["OPERATOR"], selected["id"], uuid4()
    )
    assert run["state"] == "AWAITING_APPROVAL" and marker(identity, run["id"]) == 1
    assert usage(database, identity) == before
    replay = create_proposal_workflow(
        identity["tenant_id"], identity["tokens"]["OPERATOR"], selected["id"], uuid4()
    )
    assert replay["id"] == run["id"] and usage(database, identity) == before


def test_sql_rechecks_video_allowance_before_outline_research(database, organization):
    identity = organization[0]
    enroll_customer(database, identity)
    run, _, _ = captured(identity, bind_in_creation=True)
    reserve_usage(database, identity, kind="VIDEO")
    with pytest.raises(DBAPIError, match="Available video allowance"):
        sql(identity, "SELECT checkpoint(:id,'RESEARCHING',NULL)", {"id": run["id"]})
    assert (
        sql(identity, "SELECT state FROM workflow_runs WHERE id=:id", {"id": run["id"]})
        == "SOURCE_CAPTURED"
    )
    assert (
        sql(
            identity, "SELECT count(*) FROM skill_runs WHERE workflow_run_id=:id", {"id": run["id"]}
        )
        == 0
    )


def test_same_key_and_preference_change_preserve_outline_and_zero_carousel_usage(
    database, organization
):
    identity = organization[0]
    enroll_customer(database, identity)
    first, request = outline(identity)
    save_intent(identity, "CEO", "CAROUSEL")
    replay = generate(identity, request, lambda: pytest.fail("No repeated research"))
    assert replay.workflow.id == first.workflow.id
    assert replay.workflow.output_purpose == "VIDEO_OUTLINE"
    assert marker(identity, first.workflow.id) == 1 and usage(database, identity) == []
    with pytest.raises(DBAPIError):
        generate(identity, request.model_copy(update={"preferred_output_format": "CAROUSEL"}))


@pytest.mark.parametrize("explicit_carousel", [False, True])
def test_legacy_and_explicit_carousel_flows_keep_original_usage(
    database, organization, explicit_carousel
):
    identity = organization[0]
    enroll_customer(database, identity)
    # A saved VIDEO preference without an explicit request must not reclassify legacy work.
    preferences = save_intent(identity, output_format="CAROUSEL" if explicit_carousel else "VIDEO")
    request = request_for(identity, preferences) if explicit_carousel else story_request(identity)
    output = generate(identity, request)
    assert output.status == "READY_FOR_REVIEW"
    assert output.workflow.output_purpose is None and marker(identity, output.workflow.id) == 0
    assert [
        (item["kind"], item["operation_id"], item["status"]) for item in usage(database, identity)
    ] == [("CAROUSEL", output.workflow.id, "SETTLED")]


def test_runtime_cannot_insert_update_delete_or_call_private_marker_guard(organization):
    identity = organization[0]
    output, _ = outline(identity)
    for statement, parameters in (
        (
            "UPDATE workflow_output_purposes SET purpose='VIDEO_OUTLINE' WHERE workflow_run_id=:id",
            {"id": output.workflow.id},
        ),
        (
            "DELETE FROM workflow_output_purposes WHERE workflow_run_id=:id",
            {"id": output.workflow.id},
        ),
        (
            "INSERT INTO workflow_output_purposes SELECT * FROM workflow_output_purposes WHERE workflow_run_id=:id",
            {"id": output.workflow.id},
        ),
        (
            "SELECT private.is_video_outline(:tenant,:id)",
            {"tenant": identity["tenant_id"], "id": output.workflow.id},
        ),
    ):
        with pytest.raises(DBAPIError):
            sql(identity, statement, parameters)
    assert marker(identity, output.workflow.id) == 1


def test_marker_and_binding_are_cross_tenant_inaccessible(client, organization):
    identity, other = organization
    output, _ = outline(identity)
    assert marker(other, output.workflow.id) == 0
    with transaction(other["tenant_id"], other["tokens"]["OPERATOR"]) as repo:
        assert workflow_output_purposes(repo, [output.workflow.id]) == {}
    with pytest.raises(DBAPIError):
        sql(
            other,
            "SELECT organization_bind_workflow(:proposal,:workflow)",
            {
                "proposal": output.selected_proposal_id,
                "workflow": output.workflow.id,
            },
        )
    assert (
        client.get(f"/v1/workflow-runs/{output.workflow.id}", headers=headers(other)).status_code
        == 404
    )


def test_stale_profile_cannot_bind_prospective_marker(organization):
    identity = organization[0]
    run, proposal, _ = captured(identity)
    save_intent(identity, "CEO", "VIDEO")
    with pytest.raises(DBAPIError, match="Current exact proposal"):
        bind(identity, run, proposal)
    with pytest.raises(ConflictError, match="preferences changed"):
        create_proposal_workflow(
            identity["tenant_id"], identity["tokens"]["OPERATOR"], proposal["id"], uuid4()
        )
    assert marker(identity, run["id"]) == 0


def test_direct_sql_binding_serializes_with_concurrent_profile_change(database, organization):
    identity = organization[0]
    run, proposal, _ = captured(identity)
    started = Event()
    binding_pid = []

    def concurrent_bind():
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            binding_pid.append(
                repo.connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
            )
            started.set()
            repo.connection.execute(
                text("SELECT organization_bind_workflow(:proposal,:workflow)"),
                {"proposal": proposal["id"], "workflow": run["id"]},
            )

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {
                    "key": f"organization-profile:{identity['tenant_id']}:{identity['influencer_id']}"
                },
            )
            future = pool.submit(concurrent_bind)
            assert started.wait(5)
            deadline = time.monotonic() + 5
            waiting = False
            while time.monotonic() < deadline:
                with database.begin() as admin:
                    waiting = admin.execute(
                        text("SELECT wait_event='advisory' FROM pg_stat_activity WHERE pid=:pid"),
                        {"pid": binding_pid[0]},
                    ).scalar_one()
                if waiting:
                    break
                time.sleep(0.01)
            assert waiting, "Direct SQL binding must wait for the same profile lock"
            current = editorial_profile(repo, UUID(identity["influencer_id"]))
            payload = {
                **current["profile"],
                "creation_mode": "CEO",
                "preferred_output_format": "VIDEO",
            }
            save_profile(
                repo,
                UUID(identity["influencer_id"]),
                SaveProfile(
                    expected_version=current["version"],
                    profile=EditorialProfile.model_validate_json(json.dumps(payload)),
                ),
            )
        with pytest.raises(DBAPIError):
            future.result(timeout=10)
    assert marker(identity, run["id"]) == 0


def test_same_proposal_concurrency_cannot_self_deadlock_the_creation_profile_lock(
    organization, monkeypatch
):
    identity = organization[0]
    preferences = save_intent(identity)
    created = cycle(identity, request_for(identity, preferences))
    detail = transport_factory(identity)().execute(created["cycle"]["id"])
    proposal = next(item for item in detail["proposals"] if item["status"] == "VERIFIED")
    original = editorial.create_run
    bounded_bindings = []

    def bounded_create(tenant, token, request, correlation, after_create=None):
        def bounded_bind(repo, run):
            # Bound the actual B-connection lock wait. A regressed session key
            # must fail this test promptly rather than hanging the whole suite.
            repo.connection.execute(text("SET LOCAL lock_timeout='2000ms'"))
            bounded_bindings.append(run["id"])
            if after_create:
                after_create(repo, run)

        return original(tenant, token, request, correlation, after_create=bounded_bind)

    monkeypatch.setattr(editorial, "create_run", bounded_create)

    def prepare():
        try:
            return create_proposal_workflow(
                identity["tenant_id"], identity["tokens"]["OPERATOR"], proposal["id"], uuid4()
            )
        except ConflictError:
            return None  # The exact proposal execution lock legitimately asks for retry.

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(prepare) for _ in range(2)]
        completed = [future.result(timeout=20) for future in futures]
    successful = [run for run in completed if run is not None]
    assert successful and all(run["state"] == "AWAITING_APPROVAL" for run in successful)
    assert len({run["id"] for run in successful}) == 1
    assert bounded_bindings and set(bounded_bindings) == {successful[0]["id"]}
    assert marker(identity, successful[0]["id"]) == 1


def test_already_billed_workflow_cannot_be_reclassified_or_refunded(database, organization):
    identity = organization[0]
    enroll_customer(database, identity)
    run, proposal, _ = captured(identity)
    # Simulate a legacy unmarked run: its original state/usage triggers remain authoritative.
    complete = Runner(identity["tenant_id"], identity["tokens"]["OPERATOR"]).execute(run["id"])
    assert complete["state"] == "AWAITING_APPROVAL"
    before = usage(database, identity)
    with pytest.raises(DBAPIError, match="Current exact proposal"):
        bind(identity, run, proposal)
    assert marker(identity, run["id"]) == 0 and usage(database, identity) == before
    assert before[0]["kind"] == "CAROUSEL" and before[0]["status"] == "SETTLED"


def test_even_unbilled_old_source_captured_run_cannot_receive_a_video_exemption(
    database, organization
):
    identity = organization[0]
    enroll_customer(database, identity)
    run, proposal, _ = captured(identity)
    with pytest.raises(DBAPIError, match="New exact deterministic video outline"):
        bind(identity, run, proposal)
    assert marker(identity, run["id"]) == 0 and usage(database, identity) == []


def test_future_timestamp_and_later_capture_cannot_spoof_original_creation_transaction(
    database, organization, monkeypatch
):
    identity = organization[0]
    enroll_customer(database, identity)
    old_ids = []

    def two_transaction_capture(tenant, token, request, correlation, after_create=None):
        # Deliberately construct an older CREATED workflow using only runtime
        # permissions. Its supplied future timestamp must never grant an exemption.
        with transaction(tenant, token) as repo:
            version = max(
                repo.all("influencer_versions", influencer_id=request.influencer_id),
                key=lambda row: row["version"],
            )
            run = repo.insert(
                "workflow_runs",
                influencer_id=request.influencer_id,
                influencer_version_id=version["id"],
                mission_id=request.mission_id,
                created_by=repo.principal_id,
                idempotency_key=request.idempotency_key,
                canonical_input_hash=canonical_hash(
                    request.model_dump(mode="json", exclude={"idempotency_key"})
                ),
                correlation_id=correlation,
                created_at=datetime.now(UTC) + timedelta(hours=1),
            )
            old_ids.append(run["id"])
        with transaction(tenant, token) as repo:
            source = request.source.model_dump(mode="python", exclude={"evidence"})
            snapshot = repo.insert(
                "source_snapshots",
                workflow_run_id=run["id"],
                **source,
                checksum=hashlib.sha256(request.source.raw_content.encode()).hexdigest(),
                evidence_input=[row.model_dump(mode="json") for row in request.source.evidence],
                environment=get_settings().app_env,
                created_by=repo.principal_id,
            )
            repo.checkpoint(run["id"], "SOURCE_CAPTURED", snapshot["id"])
            # Prove the former timestamp + current-row-xmin checks would pass,
            # while the protected original creation audit belongs to another tx.
            assert repo.connection.execute(
                text(
                    "SELECT created_at>=transaction_timestamp() AND xmin::text::bigint=txid_current()%4294967296 "
                    "FROM workflow_runs WHERE id=:id"
                ),
                {"id": run["id"]},
            ).scalar_one()
            assert not repo.connection.execute(
                text(
                    "SELECT xmin::text::bigint=txid_current()%4294967296 FROM audit_events "
                    "WHERE workflow_run_id=:id AND event_type='STATE_TRANSITION' AND from_state IS NULL AND to_state='CREATED'"
                ),
                {"id": run["id"]},
            ).scalar_one()
            if after_create:
                after_create(repo, repo.one("workflow_runs", id=run["id"]))
            return repo.one("workflow_runs", id=run["id"])

    monkeypatch.setattr(editorial, "create_run", two_transaction_capture)
    with pytest.raises(DBAPIError, match="New exact deterministic video outline"):
        captured(identity, bind_in_creation=True)
    assert len(old_ids) == 1 and marker(identity, old_ids[0]) == 0
    assert (
        sql(identity, "SELECT state FROM workflow_runs WHERE id=:id", {"id": old_ids[0]})
        == "CREATED"
    )
    assert usage(database, identity) == []
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "INSERT INTO audit_events(tenant_id,workflow_run_id,actor_id,event_type,from_state,to_state,correlation_id) "
            "VALUES(:tenant,:id,context_principal(),'STATE_TRANSITION',NULL,'CREATED',:correlation) RETURNING id",
            {"tenant": identity["tenant_id"], "id": old_ids[0], "correlation": uuid4()},
        )


def test_story_get_list_and_studio_preserve_separate_purpose(client, organization):
    identity = organization[0]
    output, _ = outline(identity)
    fetched = client.get(f"/v1/workflow-runs/{output.workflow.id}", headers=headers(identity))
    assert fetched.status_code == 200 and fetched.json()["output_purpose"] == "VIDEO_OUTLINE"
    listed = client.get("/v1/workflow-runs", headers=headers(identity))
    assert listed.status_code == 200
    assert (
        next(row for row in listed.json() if row["id"] == str(output.workflow.id))["output_purpose"]
        == "VIDEO_OUTLINE"
    )
    overview = client.get("/v1/studio/overview", headers=headers(identity))
    assert overview.status_code == 200
    assert (
        next(row for row in overview.json()["workflows"] if row["id"] == str(output.workflow.id))[
            "output_purpose"
        ]
        == "VIDEO_OUTLINE"
    )


def test_render_start_review_and_export_fail_closed_even_for_approved_outline(
    client, database, organization
):
    identity = organization[0]
    visual = seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "Test identity",
        "This is an AI creator.",
    )
    output, _ = outline(identity)
    run = output.workflow.model_dump(mode="json")
    approve_content(client, identity, run)
    with pytest.raises(DBAPIError, match="Private video outline"):
        sql(
            identity,
            "SELECT start_render(:run,:asset,:visual,:key,:hash)",
            {
                "run": output.workflow.id,
                "asset": output.workflow.asset_version_id,
                "visual": visual,
                "key": uuid4().hex,
                "hash": "a" * 64,
            },
        )
    # A maintenance-injected synthetic row proves downstream guards independently
    # of creation. No PNG is rendered and no publishing/provider call is made.
    rendered = uuid4()
    manifest = {"schema_version": 1}
    digest = canonical_hash(manifest)
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO render_runs(id,tenant_id,workflow_run_id,asset_version_id,research_version_id,qa_report_id,"
                "visual_config_version_id,created_by,correlation_id,idempotency_key,input_hash,status,manifest,manifest_hash,ended_at) "
                "VALUES(:id,:tenant,:workflow,:asset,:research,:qa,:visual,:actor,:correlation,:key,:hash,'PASS',CAST(:manifest AS jsonb),:digest,clock_timestamp())"
            ),
            {
                "id": rendered,
                "tenant": identity["tenant_id"],
                "workflow": output.workflow.id,
                "asset": output.workflow.asset_version_id,
                "research": output.workflow.research_version_id,
                "qa": output.workflow.qa_report_id,
                "visual": visual,
                "actor": uuid5(UUID(identity["tenant_id"]), "ADMIN"),
                "correlation": uuid4(),
                "key": uuid4().hex,
                "hash": "a" * 64,
                "manifest": json.dumps(manifest),
                "digest": digest,
            },
        )
    with pytest.raises(DBAPIError, match="Private video outline"):
        sql(
            identity,
            "SELECT decide_render(:id,:hash,'APPROVE',NULL)",
            {"id": rendered, "hash": digest},
            role="APPROVER",
        )
    with pytest.raises(DBAPIError, match="Private video outline"):
        sql(identity, "SELECT check_render_export(:id)", {"id": rendered})


def prepare_writer(client, database, identity, *, environment="live", policy_changes=None):
    policy = configure(client, identity, **(policy_changes or {}))
    enroll_customer(database, identity, environment=environment)
    output, _ = outline(identity)
    approve_content(client, identity, output.workflow.model_dump(mode="json"))
    request = PlanRequest(
        idempotency_key=uuid4().hex,
        audience="Business owners",
        objective="Review the original conditions",
        target_duration_seconds=15,
        allow_model_spend=True,
        model_policy_id=UUID(policy["id"]),
        model_policy_limit_usd=policy["payload"]["per_run_usd"],
    )
    payload = request.model_dump(mode="json", exclude={"idempotency_key"})
    pid = sql(
        identity,
        "SELECT start_video_plan(:workflow,CAST(:request AS jsonb),:key,:hash)",
        {
            "workflow": output.workflow.id,
            "request": json.dumps(payload),
            "key": request.idempotency_key,
            "hash": canonical_hash({"workflow_run_id": output.workflow.id, "request": payload}),
        },
    )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        workflow = repo.one("workflow_runs", id=output.workflow.id)
        config, research, asset = video_service.context(repo, workflow)
    brief = VideoBrief(
        audience=request.audience,
        objective=request.objective,
        angle="",
        target_duration_seconds=15,
        language=asset["language"],
        disclosure=asset["disclosure"],
        uncertainty=[],
        opportunity_context=research.opportunity_context,
    )
    step = sql(identity, "SELECT start_video_step(:plan,'BRIEF','{}'::jsonb)", {"plan": pid})
    sql(
        identity,
        "SELECT finish_video_step(:step,CAST(:result AS jsonb))",
        {"step": step, "result": brief.model_dump_json()},
    )
    settings = SelectionSettings(
        api_key=SecretStr("disposable-not-a-real-api-key"),
        model=policy["payload"]["model"],
        max_output_tokens=policy["payload"]["max_output_tokens"],
        max_input_bytes=policy["payload"]["max_input_bytes"],
    )
    prepared = model.OpenAIVideoAdapter(settings).prepare(brief, research, config)
    return output, pid, policy, prepared


def reserve_writer(identity, pid, policy, payload):
    return sql(
        identity,
        "SELECT reserve_video_model_attempt(:plan,:policy,CAST(:request AS jsonb),:hash)",
        {
            "plan": pid,
            "policy": UUID(policy["id"]),
            "request": json.dumps(payload),
            "hash": canonical_hash(payload),
        },
    )


def test_paid_video_writer_retains_spend_and_one_attempt_guards_without_carousel_unit(
    client, database, organization
):
    identity = organization[0]
    output, pid, policy, payload = prepare_writer(client, database, identity)
    reserve_writer(identity, pid, policy, payload)
    assert usage(database, identity) == []
    assert (
        sql(
            identity,
            "SELECT count(*) FROM video_model_attempts WHERE video_plan_id=:id",
            {"id": pid},
        )
        == 1
    )
    assert (
        sql(
            identity,
            "SELECT count(*) FROM cost_events WHERE workflow_run_id=:id AND provider='openai'",
            {"id": output.workflow.id},
        )
        == 1
    )
    with pytest.raises(DBAPIError):
        reserve_writer(identity, pid, policy, payload)


@pytest.mark.parametrize(
    "environment,changes", [("sandbox", {}), ("live", {"per_run_usd": "0.000001"})]
)
def test_outline_paid_writer_still_rejects_sandbox_and_spend_overflow(
    client, database, organization, environment, changes
):
    identity = organization[0]
    _, pid, policy, payload = prepare_writer(
        client, database, identity, environment=environment, policy_changes=changes
    )
    with pytest.raises(DBAPIError):
        reserve_writer(identity, pid, policy, payload)
    assert usage(database, identity) == []
    assert (
        sql(
            identity,
            "SELECT count(*) FROM video_model_attempts WHERE video_plan_id=:id",
            {"id": pid},
        )
        == 0
    )


@pytest.mark.parametrize(
    "identifier,step_key",
    [("content.carousel", "content.carousel"), ("video.write_script", "video:unowned:SCRIPT")],
)
def test_outline_cannot_spoof_paid_writer_to_avoid_quota(
    database, organization, identifier, step_key
):
    identity = organization[0]
    enroll_customer(database, identity)
    output, _ = outline(identity)
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "INSERT INTO skill_runs(tenant_id,workflow_run_id,step_key,skill_identifier,skill_version,input_schema_version,"
            "output_schema_version,provider,model,adapter,attempt,input_hash,status,is_mock) "
            "VALUES(:tenant,:workflow,:key,:identifier,'1',1,1,'openai','fake-model','fake-adapter',1,:hash,'RUNNING',false) RETURNING id",
            {
                "tenant": identity["tenant_id"],
                "workflow": output.workflow.id,
                "key": step_key,
                "identifier": identifier,
                "hash": "a" * 64,
            },
        )
    assert usage(database, identity) == []


def test_video_media_stages_share_one_unit_without_outline_carousel_consumption(
    client, database, organization
):
    identity = organization[0]
    identity["visual_id"] = seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "Test identity",
        "This is an AI creator.",
        reference_path="characters/sofia/references/v1/portrait.png",
        reference_metadata={"environment": "DISPOSABLE_TEST", "synthetic_receipts": True},
    )
    profile_id = profile(identity)
    budget(identity)
    enroll_customer(database, identity)
    output, _ = outline(identity)
    approve_content(client, identity, output.workflow.model_dump(mode="json"))
    plan = video_service.create_for_customer(
        identity["tenant_id"],
        identity["tokens"]["OPERATOR"],
        output.workflow.id,
        CustomerPlanRequest(
            idempotency_key=uuid4().hex,
            audience="Business owners",
            objective="Check the source",
            target_duration_seconds=15,
        ),
    )
    assert plan["status"] == "AWAITING_APPROVAL", plan
    video_service.review(
        identity["tenant_id"],
        identity["tokens"]["APPROVER"],
        plan["id"],
        PlanDecision(
            plan_hash=plan["plan_hash"],
            decision="APPROVE",
            checks={
                "evidence": True,
                "creative_is_non_factual": True,
                "story": True,
                "shot_plan": True,
                "disclosure": True,
            },
        ),
    )
    run = video_service.prepare(
        identity["tenant_id"],
        identity["tokens"]["OPERATOR"],
        plan["id"],
        PrepareMedia(
            plan_hash=plan["plan_hash"],
            profile_id=profile_id,
            idempotency_key=uuid4().hex,
        ),
    )
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"):
        finish(
            identity,
            reserve(identity, run["id"], stage),
            synthetic_result(identity, run["id"], stage),
        )
        assert [
            (item["kind"], item["operation_id"], item["status"])
            for item in usage(database, identity)
        ] == [("VIDEO", run["id"], "RESERVED")]
