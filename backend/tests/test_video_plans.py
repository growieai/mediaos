"""Full mock video planning contracts; no speech, presenter or text-model calls."""

# ruff: noqa: F811
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import ROUND_CEILING, Decimal
from uuid import UUID, uuid4

import pytest
from conftest import artifact_data, create, headers, request_data, revise
from sqlalchemy.exc import DBAPIError
from test_media_integration import (  # noqa: F401
    HUMAN_CHECKS,
    budget,
    budget_payload,
    complete,
    decision,
    fail,
    finish,
    forbid_media_network,
    media_identities,
    media_parent,
    profile,
    profile_payload,
    records,
    reserve,
    row,
    sql,
    start,
    synthetic_result,
)
from test_visual_workflow import approve_content

from app.config import get_settings
from app.db.repository import Repository, canonical_hash, transaction
from app.rendering.seed import seed_visual_config
from app.video import service
from app.video.schemas import CustomerPlanRequest, PlanRequest

CHECKS = dict.fromkeys(
    ("evidence", "creative_is_non_factual", "story", "shot_plan", "disclosure"), True
)


def assert_customer_operational_costs_hidden(value):
    """These office-hours fixtures contain no financial source claims."""
    if isinstance(value, dict):
        assert not {
            "cost",
            "expected_max_cost",
            "actual_cost",
            "provider_usage",
            "cost_events",
            "speech_usd",
            "presenter_usd",
            "total_usd",
            "model_policy_limit_usd",
            "policy_limit_usd",
            "spend_policies",
            "provider",
            "model",
        }.intersection(value)
        for nested in value.values():
            assert_customer_operational_costs_hidden(nested)
    elif isinstance(value, list):
        for nested in value:
            assert_customer_operational_costs_hidden(nested)


@pytest.fixture(autouse=True)
def mock_writer(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_mock_mode", True)


def request(**changes):
    return (
        CustomerPlanRequest(
            idempotency_key=str(uuid4()),
            audience="Local business teams",
            objective="Check the published office hours before visiting",
            target_duration_seconds=30,
        ).model_dump(mode="json")
        | changes
    )


def create_plan(client, parent, payload=None):
    identity, workflow, _ = parent
    response = client.post(
        f"/v1/workflow-runs/{workflow['id']}/video-plans",
        headers=headers(identity),
        json=payload or request(),
    )
    assert response.status_code == 200, response.text
    assert_customer_operational_costs_hidden(response.json())
    return response.json()


def collection(client, parent):
    identity, workflow, _ = parent
    response = client.get(
        f"/v1/workflow-runs/{workflow['id']}/video-plans", headers=headers(identity)
    )
    assert response.status_code == 200, response.text
    assert_customer_operational_costs_hidden(response.json())
    return response.json()


def review_payload(plan, **changes):
    return {
        "plan_hash": plan["plan_hash"],
        "decision": "APPROVE",
        "checks": CHECKS,
        "comment": "Reviewed exact source quotes and each creative block.",
    } | changes


def approve_plan(client, identity, plan):
    response = client.post(
        f"/v1/video-plans/{plan['id']}/review",
        headers=headers(identity, "APPROVER"),
        json=review_payload(plan),
    )
    assert response.status_code == 200, response.text
    return response.json()


def prepare_payload(plan, profile_id, **changes):
    return {
        "plan_hash": plan["plan_hash"],
        "profile_id": str(profile_id),
        "idempotency_key": str(uuid4()),
    } | changes


def prepare_media(client, parent, plan, payload=None):
    identity, _, profile_id = parent
    response = client.post(
        f"/v1/video-plans/{plan['id']}/media-runs",
        headers=headers(identity),
        json=payload or prepare_payload(plan, profile_id),
    )
    assert response.status_code == 200, response.text
    assert_customer_operational_costs_hidden(response.json())
    return response.json()


def start_only(parent, payload=None):
    identity, workflow, _ = parent
    supplied = request() if payload is None else payload
    typed_request = PlanRequest.model_validate_json(json.dumps(supplied), strict=True)
    value = typed_request.model_dump(mode="json", exclude={"idempotency_key"})
    return sql(
        identity,
        "SELECT start_video_plan(:w,CAST(:p AS jsonb),:k,:h)",
        {
            "w": UUID(workflow["id"]),
            "p": json.dumps(value),
            "k": typed_request.idempotency_key,
            "h": canonical_hash({"workflow_run_id": workflow["id"], "request": value}),
        },
    )


def test_complete_mock_plan_requires_separate_script_and_media_approval(client, media_parent):
    identity, workflow, profile_id = media_parent
    plan = create_plan(client, media_parent)
    assert plan["status"] == "AWAITING_APPROVAL" and plan["current"]
    assert plan["model_attempt"] is None and plan["approvals"] == []
    assert {step["stage"] for step in plan["steps"]} == {"BRIEF", "SCRIPT", "DIRECTOR", "VALIDATOR"}
    assert all(step["status"] == "SUCCEEDED" for step in plan["steps"])
    assert plan["payload"]["validation"]["creative_review_required"]
    assert plan["plan_hash"] == canonical_hash(plan["payload"])
    route = f"/v1/video-plans/{plan['id']}/media-runs"
    assert (
        client.post(
            route, headers=headers(identity), json=prepare_payload(plan, profile_id)
        ).status_code
        == 409
    )
    approved = approve_plan(client, identity, plan)
    media = prepare_media(client, media_parent, approved)
    assert media["status"] == "CREATED" and media["jobs"] == media["approvals"] == []
    assert media["video_plan_id"] == plan["id"] and media["plan_current"]
    assert media["script"] == plan["payload"]["script"]
    assert media["script"]["schema_version"] == 2
    assert media["script_hash"] == canonical_hash(media["script"])
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "SELECT approve_media_run(:r,:h,'APPROVE',CAST(:c AS jsonb),NULL)",
            {"r": UUID(media["id"]), "h": "0" * 64, "c": json.dumps(HUMAN_CHECKS)},
            role="APPROVER",
        )
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        skills = [
            s
            for s in repo.all("skill_runs", workflow_run_id=UUID(workflow["id"]))
            if s["skill_identifier"].startswith("video.")
        ]
        assert len(skills) == 4 and all(s["cost"] == 0 for s in skills)
        assert {s["provider"] for s in skills} == {"mock", "deterministic"}


def test_schema2_synthetic_media_preserves_script_and_requires_exact_final_approval(
    client, media_parent, database
):
    # Synthetic receipts prove database lineage and approval guards, not real MP4 quality.
    identity, _, _ = media_parent
    plan = approve_plan(client, identity, create_plan(client, media_parent))
    saved = prepare_media(client, media_parent, plan)
    mid = UUID(saved["id"])
    budget(identity)
    rendered = complete(identity, mid, database)
    assert rendered["status"] == "AWAITING_APPROVAL"
    assert rendered["video_plan_id"] == UUID(plan["id"])
    assert rendered["script"] == plan["payload"]["script"]
    assert rendered["script"]["schema_version"] == 2
    assert rendered["manifest"]["script_hash"] == saved["script_hash"]
    assert rendered["manifest"]["caption_text"] == plan["payload"]["script"]["text"]
    assert len(records(identity, "media_jobs", mid)) == 6
    assert records(identity, "media_approval_records", mid) == []
    for invalid in (
        {"role": "OPERATOR"},
        {"digest": "0" * 64},
        {"checks": HUMAN_CHECKS | {"lip_sync": False}},
    ):
        with pytest.raises(DBAPIError):
            decision(identity, mid, **invalid)
    approval_id = decision(identity, mid)
    final = row(identity, "media_runs", mid)
    approval = row(identity, "media_approval_records", approval_id)
    assert final["status"] == "APPROVED"
    assert approval["manifest_hash"] == rendered["manifest_hash"]
    assert final["script"] == saved["script"] and final["video_plan_id"] == UUID(plan["id"])
    assert len(records(identity, "media_approval_records", mid)) == 1


def test_estimate_accounts_for_safe_retry_measured_rounding_and_current_profile(
    client, media_parent, database
):
    identity, workflow, _ = media_parent
    rates = profile_payload(
        tts_usd_per_1000_characters="1.234567", avatar_usd_per_second="0.123456"
    )
    profile_id = profile(identity, rates)
    parent = identity, workflow, profile_id
    plan = approve_plan(client, identity, create_plan(client, parent))
    saved = prepare_media(client, parent, plan)
    mid = UUID(saved["id"])
    budget(identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(identity, reserve(identity, mid, stage), synthetic_result(identity, mid, stage))

    def estimate():
        response = client.get(f"/v1/media-runs/{mid}/estimate", headers=headers(identity))
        assert response.status_code == 200, response.text
        assert_customer_operational_costs_hidden(response.json())
        assert "policy_id" not in response.json()
        return response.json()

    def internal_estimate():
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            return service.estimate(repo, media_id=mid)

    measured = estimate()
    expected_speech = (Decimal(len(saved["script"]["text"])) * Decimal("1.234567") / 1000).quantize(
        Decimal("0.000001"), rounding=ROUND_CEILING
    )
    expected_presenter = Decimal(11) * Decimal("0.123456")
    assert measured["measured_duration_seconds"] == 10.25
    private_quote = internal_estimate()
    assert private_quote["measured_duration_seconds"] == measured["measured_duration_seconds"]
    assert Decimal(private_quote["speech_usd"]) == expected_speech
    assert Decimal(private_quote["presenter_usd"]) == expected_presenter
    assert Decimal(private_quote["total_usd"]) == expected_speech + expected_presenter
    job = reserve(identity, mid, "AVATAR_SUBMIT")
    assert row(identity, "media_jobs", job)["expected_max_cost"] == expected_presenter
    fail(identity, job, retryable=True, category="RATE_LIMIT")
    # The first reservation remains counted even when an explicit failure permits retry.
    retained = sum(j["expected_max_cost"] for j in records(identity, "media_jobs", mid))
    assert retained == expected_speech + expected_presenter
    budget(identity, budget_payload(per_run_usd=format(retained, ".6f")))
    retry_quote = estimate()
    assert not retry_quote["eligible"] and not retry_quote["execution_enabled"]
    internal_retry = internal_estimate()
    assert (
        "Estimated remaining generation exceeds the current spending ceiling."
        in internal_retry["blockers"]
    )
    assert internal_retry["eligible"] == retry_quote["eligible"]
    assert "Generation is temporarily unavailable. Contact support." in retry_quote["blockers"]
    assert not any("spending ceiling" in message for message in retry_quote["blockers"])
    assert "Live media generation is disabled." in retry_quote["blockers"]
    profile(identity, rates)
    assert "Select the latest voice and presenter profile." in estimate()["blockers"]
    seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "New test reference",
        "This is an AI creator.",
        reference_path="characters/sofia/references/v1/portrait.png",
        reference_metadata={"environment": "DISPOSABLE_TEST", "synthetic_receipts": True},
    )
    assert "Select the latest reviewed character reference." in estimate()["blockers"]
    assert len(records(identity, "media_jobs", mid)) == 4


@pytest.mark.parametrize("change", ["unknown_fact", "altered_quote", "missing_body"])
def test_unsupported_script_is_blocked_and_cannot_be_approved(client, media_parent, change):
    identity, workflow, profile_id = media_parent
    initial = create_plan(client, media_parent)
    proposal = deepcopy(initial["payload"]["script"])
    block = next(b for b in proposal["blocks"] if b["kind"] == "FACT")
    if change == "unknown_fact":
        block["fact_ids"] = [str(uuid4())]
    elif change == "altered_quote":
        block["text"] += " Guaranteed service for every visitor."
    else:
        block["role"] = "TAKEAWAY"
    proposal["text"] = "\n".join(b["text"] for b in proposal["blocks"])
    for shot in proposal["shots"]:
        if shot["block_id"] == block["id"] and shot["kind"] == "FACT_CARD":
            shot["overlay_text"] = block["text"]
    if change == "missing_body":
        rejected = client.post(
            f"/v1/workflow-runs/{workflow['id']}/video-plans",
            headers=headers(identity),
            json=request(proposal=proposal),
        )
        assert rejected.status_code == 422
        assert len(collection(client, media_parent)["plans"]) == 1
        return
    plan = create_plan(client, media_parent, request(proposal=proposal))
    assert plan["status"] == "BLOCKED"
    assert plan["payload"]["validation"]["findings"]
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/review",
            headers=headers(identity, "APPROVER"),
            json=review_payload(plan),
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/media-runs",
            headers=headers(identity),
            json=prepare_payload(plan, profile_id),
        ).status_code
        == 409
    )


def test_changed_disclosure_never_reaches_approval_or_media(client, media_parent):
    identity, workflow, _ = media_parent
    proposal = deepcopy(create_plan(client, media_parent)["payload"]["script"])
    proposal["disclosure"] = proposal["blocks"][-1]["text"] = "A different identity statement."
    proposal["text"] = "\n".join(b["text"] for b in proposal["blocks"])
    response = client.post(
        f"/v1/workflow-runs/{workflow['id']}/video-plans",
        headers=headers(identity),
        json=request(proposal=proposal),
    )
    assert response.status_code == 409
    current = collection(client, media_parent)["plans"][-1]
    assert current["status"] in {"CREATED", "FAILED"} and current["approvals"] == []
    assert (
        sql(
            identity,
            "SELECT count(*) FROM media_runs WHERE workflow_run_id=:w",
            {"w": UUID(workflow["id"])},
        )
        == 0
    )


def test_duration_revision_requires_new_script_not_human_override(client, media_parent):
    identity, _, _ = media_parent
    plan = create_plan(client, media_parent, request(target_duration_seconds=60))
    assert plan["status"] == "REVISION_REQUIRED"
    assert [f["code"] for f in plan["payload"]["validation"]["findings"]] == ["DURATION"]
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/review",
            headers=headers(identity, "APPROVER"),
            json=review_payload(plan),
        ).status_code
        == 409
    )


@pytest.mark.parametrize("check", list(CHECKS))
def test_every_independent_human_check_is_required(client, media_parent, check):
    identity, _, _ = media_parent
    plan = create_plan(client, media_parent)
    checks = CHECKS | {check: False}
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/review",
            headers=headers(identity, "APPROVER"),
            json=review_payload(plan, checks=checks),
        ).status_code
        == 422
    )
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "SELECT review_video_plan(:p,:h,'APPROVE',CAST(:c AS jsonb),NULL)",
            {"p": UUID(plan["id"]), "h": plan["plan_hash"], "c": json.dumps(checks)},
            role="APPROVER",
        )


def test_exact_review_hash_and_rejection_are_immutable(client, media_parent):
    identity, _, profile_id = media_parent
    plan = create_plan(client, media_parent)
    route = f"/v1/video-plans/{plan['id']}/review"
    assert (
        client.post(
            route,
            headers=headers(identity, "APPROVER"),
            json=review_payload(plan, plan_hash="0" * 64),
        ).status_code
        == 409
    )
    rejected = client.post(
        route, headers=headers(identity, "APPROVER"), json=review_payload(plan, decision="REJECT")
    )
    assert rejected.status_code == 200 and rejected.json()["status"] == "REJECTED"
    assert (
        client.post(
            route, headers=headers(identity, "APPROVER"), json=review_payload(plan)
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/media-runs",
            headers=headers(identity),
            json=prepare_payload(plan, profile_id),
        ).status_code
        == 409
    )


@pytest.mark.parametrize("mutation", ["latest_plan", "parent_revision"])
def test_stale_plan_and_saved_media_cannot_reserve_new_paid_work(client, media_parent, mutation):
    identity, workflow, _ = media_parent
    plan = approve_plan(client, identity, create_plan(client, media_parent))
    saved = prepare_media(client, media_parent, plan)
    if mutation == "latest_plan":
        create_plan(client, media_parent, request(angle="A revised audience angle"))
    else:
        draft = artifact_data(client, identity, workflow)["content_asset_versions"][0]["payload"]
        revise(client, identity, workflow, draft)
    current = next(p for p in collection(client, media_parent)["plans"] if p["id"] == plan["id"])
    assert not current["current"]
    budget(identity)
    with pytest.raises(DBAPIError):
        reserve(identity, UUID(saved["id"]), "SPEECH")
    assert records(identity, "media_jobs", UUID(saved["id"])) == []


@pytest.mark.parametrize("operation", ["read", "execute", "review", "media"])
def test_plan_cross_tenant_access_is_not_found(client, media_parent, media_identities, operation):
    identity, workflow, profile_id = media_parent
    plan = create_plan(client, media_parent)
    other = media_identities[1]
    if operation == "read":
        response = client.get(
            f"/v1/workflow-runs/{workflow['id']}/video-plans", headers=headers(other)
        )
    elif operation == "execute":
        response = client.post(f"/v1/video-plans/{plan['id']}/execute", headers=headers(other))
    elif operation == "review":
        response = client.post(
            f"/v1/video-plans/{plan['id']}/review",
            headers=headers(other, "APPROVER"),
            json=review_payload(plan),
        )
    else:
        response = client.post(
            f"/v1/video-plans/{plan['id']}/media-runs",
            headers=headers(other),
            json=prepare_payload(plan, profile_id),
        )
    assert response.status_code == 404
    assert sql(other, "SELECT count(*) FROM video_plans WHERE id=:p", {"p": UUID(plan["id"])}) == 0


def test_plan_roles_and_direct_database_approval_are_protected(client, media_parent):
    identity, workflow, _ = media_parent
    route = f"/v1/workflow-runs/{workflow['id']}/video-plans"
    assert client.get(route).status_code == 401
    assert (
        client.post(route, headers=headers(identity, "APPROVER"), json=request()).status_code == 403
    )
    plan = create_plan(client, media_parent)
    assert (
        client.post(
            f"/v1/video-plans/{plan['id']}/review",
            headers=headers(identity),
            json=review_payload(plan),
        ).status_code
        == 403
    )
    with pytest.raises(DBAPIError) as denied:
        sql(
            identity,
            "UPDATE video_plans SET status='APPROVED' WHERE id=:p RETURNING id",
            {"p": UUID(plan["id"])},
        )
    assert denied.value.orig.sqlstate == "42501"
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "SELECT review_video_plan(:p,:h,'APPROVE',CAST(:c AS jsonb),NULL)",
            {"p": UUID(plan["id"]), "h": plan["plan_hash"], "c": json.dumps(CHECKS)},
        )


def test_plan_idempotency_reuses_exact_results_and_rejects_changed_request(client, media_parent):
    identity, workflow, _ = media_parent
    payload = request()
    first = create_plan(client, media_parent, payload)
    second = create_plan(client, media_parent, payload)
    assert first["id"] == second["id"] and first["plan_hash"] == second["plan_hash"]
    assert len(second["steps"]) == 4
    changed = client.post(
        f"/v1/workflow-runs/{workflow['id']}/video-plans",
        headers=headers(identity),
        json=payload | {"objective": "Changed purpose"},
    )
    assert changed.status_code == 409


def test_concurrent_same_key_creates_one_plan_and_four_unique_steps(client, media_parent):
    payload = request()
    with ThreadPoolExecutor(max_workers=3) as pool:
        ids = list(pool.map(lambda _: start_only(media_parent, payload), range(3)))
    assert len(set(ids)) == 1
    identity, _, _ = media_parent
    finished = service.execute(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], ids[0])
    assert finished["status"] == "AWAITING_APPROVAL" and len(finished["steps"]) == 4


@pytest.mark.parametrize("stage", ["SCRIPT", "DIRECTOR"])
def test_interrupted_free_step_resumes_without_duplicate_checkpoints(
    client, media_parent, monkeypatch, stage
):
    identity, _, _ = media_parent
    pid = start_only(media_parent)
    name = "write_mock" if stage == "SCRIPT" else "direct"
    original = getattr(service.skills, name)

    class Interrupted(BaseException):
        pass

    def interrupt(*args):
        raise Interrupted()

    monkeypatch.setattr(service.skills, name, interrupt)
    with pytest.raises(Interrupted):
        service.execute(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], pid)
    assert (
        sql(
            identity,
            "SELECT status FROM video_plan_steps WHERE video_plan_id=:p AND stage=:s",
            {"p": pid, "s": stage},
        )
        == "RUNNING"
    )
    monkeypatch.setattr(service.skills, name, original)
    completed = service.execute(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], pid)
    assert completed["status"] == "AWAITING_APPROVAL"
    assert len(completed["steps"]) == len({s["stage"] for s in completed["steps"]}) == 4
    assert all(s["status"] == "SUCCEEDED" for s in completed["steps"])


def test_legacy_checkpoint_is_preserved_but_cannot_bypass_new_script_review(client, media_parent):
    identity, workflow, profile_id = media_parent
    budget(identity)
    legacy = start(identity, workflow, profile_id)
    original = row(identity, "media_runs", legacy)["script"]
    finish(
        identity, reserve(identity, legacy, "SPEECH"), synthetic_result(identity, legacy, "SPEECH")
    )
    plan = create_plan(client, media_parent)
    with pytest.raises(DBAPIError):
        reserve(identity, legacy, "IMAGE_UPLOAD")
    assert row(identity, "media_runs", legacy)["script"] == original
    assert original["schema_version"] == 1
    approved = approve_plan(client, identity, plan)
    new_media = prepare_media(client, media_parent, approved)
    assert new_media["script"]["schema_version"] == 2
    assert (
        row(identity, "media_jobs", reserve(identity, UUID(new_media["id"]), "SPEECH"))["input"][
            "script_hash"
        ]
        == new_media["script_hash"]
    )


@pytest.mark.parametrize("dangling_claim", [False, True])
def test_unused_research_fact_does_not_inherit_parent_content_approval(
    client, media_parent, monkeypatch, dangling_claim
):
    identity, _, profile_id = media_parent
    statements = [
        "The office opens at 09:00 on weekdays.",
        "The reception closes at 17:00 on weekdays.",
    ]
    raw = "\n".join(statements)
    payload = request_data(
        identity,
        raw_content=raw,
        evidence=[
            {"start": 0, "end": len(statements[0]), "statement": statements[0]},
            {"start": len(statements[0]) + 1, "end": len(raw), "statement": statements[1]},
        ],
    )
    workflow = approve_content(client, identity, create(client, identity, payload=payload))[
        "workflow"
    ]
    draft = artifact_data(client, identity, workflow)["content_asset_versions"][0]["payload"]
    unused = deepcopy(draft["slides"][1]["body"])
    draft["slides"] = draft["slides"][:1]
    if dangling_claim:
        original_checkpoint = Repository.checkpoint
        inserted = []

        def checkpoint(repo, run_id, state, artifact_id=None):
            if state == "CONTENT_COMPLETE" and run_id == UUID(workflow["id"]):
                asset = repo.one("content_asset_versions", id=artifact_id)
                # This allowed relational write names no actual approved content field.
                # It must not elevate the unused pack fact into the video evidence set.
                repo.insert(
                    "content_claims",
                    asset_version_id=asset["id"],
                    brief_id=asset["brief_id"],
                    research_version_id=asset["research_version_id"],
                    fact_id=UUID(unused["fact_ids"][0]),
                    field_path="slides.99.body",
                )
                inserted.append(artifact_id)
            return original_checkpoint(repo, run_id, state, artifact_id)

        with monkeypatch.context() as patch:
            patch.setattr(Repository, "checkpoint", checkpoint)
            revised = revise(client, identity, workflow, draft)
        assert len(inserted) == 1
    else:
        revised = revise(client, identity, workflow, draft)
    workflow = approve_content(client, identity, revised)["workflow"]
    parent = identity, workflow, profile_id
    allowed = collection(client, parent)["facts"]
    assert len(allowed) == 1 and unused["fact_ids"][0] not in {f["id"] for f in allowed}
    plan = create_plan(client, parent)
    proposal = deepcopy(plan["payload"]["script"])
    block = next(b for b in proposal["blocks"] if b["kind"] == "FACT")
    block.update(text=unused["text"], fact_ids=unused["fact_ids"])
    proposal["text"] = "\n".join(b["text"] for b in proposal["blocks"])
    for shot in proposal["shots"]:
        if shot["block_id"] == block["id"]:
            shot["overlay_text"] = block["text"]
    denied = create_plan(client, parent, request(proposal=proposal))
    assert denied["status"] == "BLOCKED"
    assert "UNSUPPORTED_CLAIM" in {f["code"] for f in denied["payload"]["validation"]["findings"]}


@pytest.mark.parametrize("stage", ["SCRIPT", "DIRECTOR"])
def test_failed_free_step_persists_safe_terminal_history(client, media_parent, monkeypatch, stage):
    identity, workflow, _ = media_parent
    pid = start_only(media_parent)
    calls = []

    def invalid(*args):
        calls.append(stage)
        raise ValueError("private diagnostic must not reach the response")

    monkeypatch.setattr(service.skills, "write_mock" if stage == "SCRIPT" else "direct", invalid)
    response = client.post(f"/v1/video-plans/{pid}/execute", headers=headers(identity))
    assert response.status_code == 409 and "private diagnostic" not in response.text
    plan = next(p for p in collection(client, media_parent)["plans"] if p["id"] == str(pid))
    assert plan["status"] == "FAILED" and plan["payload"] is None and plan["approvals"] == []
    failed = next(step for step in plan["steps"] if step["stage"] == stage)
    assert failed["status"] == "FAILED" and failed["ended_at"]
    assert "output" not in failed
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert repo.one("video_plan_steps", id=UUID(failed["id"]))["output"] is None
    skill = row(identity, "skill_runs", UUID(failed["skill_run_id"]))
    assert skill["status"] == "FAILED" and skill["error_category"] == "VIDEO_STEP_INVALID"
    assert not skill["retryable"] and skill["cost"] == 0
    resumed = client.post(f"/v1/video-plans/{pid}/execute", headers=headers(identity))
    assert resumed.status_code == 200 and resumed.json()["status"] == "FAILED"
    assert calls == [stage] and len(resumed.json()["steps"]) == len(plan["steps"])
    assert (
        sql(
            identity,
            "SELECT count(*) FROM media_jobs WHERE workflow_run_id=:w",
            {"w": UUID(workflow["id"])},
        )
        == 0
    )
