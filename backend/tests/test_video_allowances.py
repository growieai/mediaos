"""Disposable SQL reservations and local fixtures; no provider or payment calls."""

# ruff: noqa: F811
from uuid import UUID, uuid4, uuid5

import pytest
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_billing_integration import (  # noqa: F401
    apply,
    billing_customer,
    configure_provider,
    provider_event,
)
from test_billing_integration import (
    reserve as reserve_usage,
)
from test_media_integration import (  # noqa: F401
    finish,
    media_identities,
    media_parent,
    media_run,
    records,
    reserve,
    row,
    sql,
    synthetic_result,
)
from test_media_service import executor  # noqa: F401
from test_video_plans import collection, create_plan, mock_writer, request  # noqa: F401

from app.billing.admin import enroll
from app.db.repository import Repository
from app.media import service
from app.media_providers.http import ProviderError


def enroll_media(database, identity, *, owner=False, environment="live"):
    with database.begin() as conn:
        return enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=uuid5(UUID(identity["tenant_id"]), "ADMIN"),
            owner_exempt=owner,
            environment=environment,
            reason="Disposable video allowance regression fixture",
        )


def allowance(identity, operation=None):
    return sql(
        identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": operation}
    )


def test_free_planning_uses_trial_duration_and_whole_facts(client, database, media_parent):
    identity, _, _ = media_parent
    enroll_media(database, identity)
    data = collection(client, media_parent)
    assert data["defaults"]["target_duration_seconds"] == 15
    assert data["allowance"]["max_narration_characters"] == 150
    assert data["allowance"]["can_plan"] and data["allowance"]["platform_managed"]
    plan = create_plan(client, media_parent, request(target_duration_seconds=15))
    fact_text = {fact["id"]: fact["statement"] for fact in data["facts"]}
    for block in plan["payload"]["script"]["blocks"]:
        if block["kind"] == "FACT":
            assert block["text"] == fact_text[block["fact_ids"][0]]
    assert plan["allowance"]["max_narration_characters"] == 150
    if len(plan["payload"]["script"]["text"]) > 150:
        assert plan["status"] == "REVISION_REQUIRED"
        assert "NARRATION_ALLOWANCE" in str(plan["payload"]["validation"]["findings"])
    assert plan["model_attempt"] is None


@pytest.mark.parametrize("reason", ["exhausted", "payment_review", "sandbox"])
def test_server_capabilities_explain_payment_blocks(database, media_parent, reason):
    identity, _, _ = media_parent
    account = enroll_media(
        database, identity, environment="sandbox" if reason == "sandbox" else "live"
    )
    if reason == "exhausted":
        reserve_usage(database, identity, kind="VIDEO")
    elif reason == "payment_review":
        with database.begin() as conn:
            conn.execute(
                text(
                    "UPDATE private.billing_accounts SET payment_review_required=true WHERE id=:id"
                ),
                {"id": account},
            )
    result = allowance(identity)
    assert result["can_generate"] is False and result["can_use_paid_model"] is False
    assert result["can_plan"] is (reason == "sandbox")
    assert result["blockers"]


def test_paid_allowance_and_inactive_subscription(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    iid = uuid4()
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO influencers(id,tenant_id,slug,name) VALUES(:id,:t,:slug,'Paid test')"
            ),
            {"id": iid, "t": billing_customer["tenant_id"], "slug": str(iid)},
        )
    paid = billing_customer | {"influencer_id": iid}
    current = allowance(paid)
    assert current["max_duration_seconds"] == 30 and current["max_narration_characters"] == 300
    assert current["can_plan"] and current["remaining"] == 10
    with database.begin() as conn:
        conn.execute(
            text("UPDATE private.billing_subscriptions SET status='past_due' WHERE id=:id"),
            {"id": event["data"]["id"]},
        )
    assert allowance(paid)["can_plan"] is False


def test_preflight_failure_releases_trial_but_retains_speech_cost(
    client, database, media_run, executor
):
    identity, _, run_id = media_run
    enroll_media(database, identity)
    speech = reserve(identity, run_id, "SPEECH")
    finish(
        identity, speech, synthetic_result(identity, run_id, "SPEECH") | {"duration_seconds": 16.0}
    )
    speech_before = row(identity, "media_jobs", speech)
    assert allowance(identity, run_id)["reservation_status"] == "RESERVED"
    # No live flag or credential is needed to record this definite local failure.
    result = client.post(f"/v1/media-runs/{run_id}/check-layout", headers=headers(identity))
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "BLOCKED"
    assert result.json()["error_category"] == "SPEECH_DURATION_EXCEEDED"
    assert allowance(identity, run_id)["reservation_status"] == "RELEASED"
    assert allowance(identity)["remaining"] == 1
    speech_after = row(identity, "media_jobs", speech)
    assert speech_after["expected_max_cost"] == speech_before["expected_max_cost"] > 0
    assert speech_after["actual_cost"] == speech_before["actual_cost"]
    assert executor == []
    assert len(records(identity, "media_jobs", run_id)) == 1
    with database.begin() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT count(*) FROM private.billing_audit WHERE tenant_id=:t AND event_type='USAGE_RELEASED'"
                ),
                {"t": identity["tenant_id"]},
            ).scalar_one()
            == 1
        )


@pytest.mark.parametrize("checkpoint", ["running", "submitted", "unknown"])
def test_failure_guard_cannot_release_uncertain_or_submitted_generation(
    database, media_run, checkpoint
):
    identity, _, run_id = media_run
    enroll_media(database, identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    avatar = reserve(identity, run_id, "AVATAR_SUBMIT")
    if checkpoint == "submitted":
        finish(identity, avatar, synthetic_result(identity, run_id, "AVATAR_SUBMIT"))
    elif checkpoint == "unknown":
        from test_media_integration import fail

        fail(identity, avatar, unknown=True)
    with pytest.raises(DBAPIError):
        sql(
            identity, "SELECT block_media_preflight(:r,'TIMELINE_REVISION_REQUIRED')", {"r": run_id}
        )
    assert allowance(identity, run_id)["reservation_status"] in {"RESERVED", "UNKNOWN_OUTCOME"}


def test_owner_free_completion_uses_reserved_unit_without_new_paid_execution(
    client, database, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run
    enroll_media(database, identity, owner=True)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    with database.begin() as conn:
        conn.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:id"),
            {"id": run_id},
        )
    settings = service.get_settings().model_copy(
        update={"media_live_enabled": False, "elevenlabs_api_key": None}
    )
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    response = client.get(f"/v1/media-runs/{run_id}", headers=headers(identity))
    assert response.json()["preflight"]["auto_resume"] is True
    assert response.json()["preflight"]["allowance"]["reservation_status"] == "RESERVED"
    response = client.post(f"/v1/media-runs/{run_id}/resume-free", headers=headers(identity))
    assert response.status_code == 200 and response.json()["status"] == "AVATAR_READY"
    settings.heygen_api_key = None
    response = client.post(f"/v1/media-runs/{run_id}/resume-free", headers=headers(identity))
    assert response.status_code == 200 and response.json()["status"] == "AWAITING_APPROVAL"
    assert executor == ["AVATAR_POLL", "COMPOSE"]


def test_free_resume_cannot_start_voice_or_paid_presenter(client, media_run, executor):
    identity, _, run_id = media_run
    response = client.post(f"/v1/media-runs/{run_id}/resume-free", headers=headers(identity))
    assert response.status_code == 409
    assert executor == [] and records(identity, "media_jobs", run_id) == []


@pytest.mark.parametrize(
    "category", ["AUTHENTICATION", "NOT_FOUND", "INVALID_OUTPUT", "POLICY_BLOCKED"]
)
def test_failed_observation_of_accepted_avatar_holds_trial(
    client, database, media_run, executor, monkeypatch, category
):
    identity, _, run_id = media_run
    enroll_media(database, identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    with database.begin() as conn:
        conn.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:r"),
            {"r": run_id},
        )
    if category == "POLICY_BLOCKED":
        from test_media_integration import fail

        fail(identity, reserve(identity, run_id, "AVATAR_POLL"), category=category)
    else:

        def reject(*args):
            raise ProviderError(category)

        monkeypatch.setattr(service, "_invoke", reject)
        result = client.post(f"/v1/media-runs/{run_id}/resume-free", headers=headers(identity))
        assert result.status_code == 200, result.text
    assert row(identity, "media_runs", run_id)["status"] == "UNKNOWN_OUTCOME"
    assert allowance(identity, run_id)["reservation_status"] == "UNKNOWN_OUTCOME"
    assert allowance(identity)["remaining"] == 0
    assert not allowance(identity)["can_generate"]


def test_exact_provider_terminal_failure_releases_trial(database, media_run):
    identity, _, run_id = media_run
    enroll_media(database, identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    with database.begin() as conn:
        conn.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:r"),
            {"r": run_id},
        )
    result = synthetic_result(identity, run_id, "AVATAR_POLL") | {
        "status": "FAILED",
        "output_url": None,
        "duration_seconds": None,
        "error_category": "PROVIDER_TERMINAL",
    }
    finish(identity, reserve(identity, run_id, "AVATAR_POLL"), result)
    assert allowance(identity, run_id)["reservation_status"] == "RELEASED"
    assert allowance(identity)["remaining"] == 1


@pytest.mark.parametrize("category", ["POLICY_BLOCKED", "INVALID_MEDIA_OUTPUT"])
def test_submission_receipt_failure_keeps_trial_and_cost_reserved(database, media_run, category):
    from test_media_integration import fail

    identity, _, run_id = media_run
    enroll_media(database, identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    avatar = reserve(identity, run_id, "AVATAR_SUBMIT")
    before = row(identity, "media_jobs", avatar)
    fail(identity, avatar, category=category)
    after = row(identity, "media_jobs", avatar)
    assert after["status"] == "UNKNOWN_OUTCOME" and not after["retryable"]
    assert (
        after["input"] == before["input"]
        and after["expected_max_cost"] == before["expected_max_cost"] > 0
    )
    assert row(identity, "media_runs", run_id)["status"] == "UNKNOWN_OUTCOME"
    assert allowance(identity, run_id)["reservation_status"] == "UNKNOWN_OUTCOME"
    assert allowance(identity)["remaining"] == 0


def test_accepted_avatar_receipt_survives_currentness_race(
    client, database, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run
    enroll_media(database, identity)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    real_invoke = service._invoke

    def accepted_then_stale(directory, saved, job, *args):
        accepted = real_invoke(directory, saved, job, *args)
        assert job["stage"] == "AVATAR_SUBMIT" and accepted["request_id"]
        # Simulate a concurrent approved-content revision after provider acceptance.
        # Maintenance writes only the disposable test row; no provider is called.
        with database.begin() as conn:
            # Workflow state writes audit a named principal even on the fixture's
            # maintenance connection. Model the concurrent authenticated operator.
            Repository(conn, UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"])
            conn.execute(
                text("UPDATE workflow_runs SET state='REVISION_REQUIRED' WHERE id=:id"),
                {"id": saved["workflow_run_id"]},
            )
        return accepted

    monkeypatch.setattr(service, "_invoke", accepted_then_stale)
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "UNKNOWN_OUTCOME"
    avatar = next(
        job for job in records(identity, "media_jobs", run_id) if job["stage"] == "AVATAR_SUBMIT"
    )
    assert avatar["status"] == "UNKNOWN_OUTCOME" and avatar["expected_max_cost"] > 0
    assert avatar["failure_request_id"] == "synthetic-avatar"
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    assert service._receipt(directory, avatar)["request_id"] == "synthetic-avatar"
    assert allowance(identity, run_id)["reservation_status"] == "UNKNOWN_OUTCOME"
    assert executor == ["AVATAR_SUBMIT"]


def test_expired_paid_subscription_can_only_complete_previously_reserved_video(
    client, database, media_run, executor
):
    identity, _, run_id = media_run
    aid = uuid4()
    customer = "ctm_" + uuid4().hex[:26]
    subscription = "sub_" + uuid4().hex[:26]
    params = {
        "a": aid,
        "t": identity["tenant_id"],
        "i": identity["influencer_id"],
        "owner": uuid5(UUID(identity["tenant_id"]), "ADMIN"),
        "c": customer,
        "s": subscription,
    }
    # Maintenance-only synthetic paid seat; no checkout or webhook is claimed.
    with database.begin() as conn:
        for statement in (
            "INSERT INTO private.billing_accounts(id,owner_principal_id,environment) VALUES(:a,:owner,'live')",
            "INSERT INTO private.billing_tenants(tenant_id,account_id) VALUES(:t,:a)",
            "INSERT INTO private.billing_customers(environment,customer_id,account_id) VALUES('live',:c,:a)",
            "INSERT INTO private.billing_subscriptions(id,account_id,environment,customer_id,price_id,status,quantity,period_start,period_end,event_at,event_hash,event_id) VALUES(:s,:a,'live',:c,'synthetic-price','active',1,now()-interval '1 hour',now()+interval '1 day',now(),'synthetic','synthetic')",
            "INSERT INTO private.billing_slots(account_id,tenant_id,influencer_id,plan,subscription_id) VALUES(:a,:t,:i,'PAID',:s)",
        ):
            conn.execute(text(statement), params)
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    with database.begin() as conn:
        conn.execute(
            text(
                "UPDATE private.billing_subscriptions SET status='past_due',period_end=now()-interval '1 second' WHERE id=:s"
            ),
            params,
        )
        conn.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:r"),
            {"r": run_id},
        )
    assert allowance(identity)["can_plan"] is False
    assert allowance(identity, run_id)["can_generate"] is False
    for expected in ("AVATAR_READY", "AWAITING_APPROVAL"):
        response = client.post(f"/v1/media-runs/{run_id}/resume-free", headers=headers(identity))
        assert response.status_code == 200 and response.json()["status"] == expected, response.text
    assert executor == ["AVATAR_POLL", "COMPOSE"]
    assert allowance(identity, run_id)["reservation_status"] == "SETTLED"
