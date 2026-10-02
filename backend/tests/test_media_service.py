"""No paid calls: service checkpoints and failures with synthetic SQL receipts."""

# Pytest discovers the explicitly imported fixtures; test arguments use those names.
# ruff: noqa: F811

import hashlib
import time
from uuid import UUID, uuid4

import pytest
from conftest import artifact_data, headers, revise
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_media_integration import (  # noqa: F401
    HUMAN_CHECKS,
    aged_media_prices,
    budget,
    complete,
    fail,
    finish,
    forbid_media_network,
    media_identities,
    media_parent,
    media_run,
    profile,
    profile_payload,
    records,
    reserve,
    row,
    sql,
    start,
    synthetic_result,
)

from app.config import get_settings
from app.db.repository import engine
from app.media import service
from app.media.files import MediaFileError
from app.media.timeline import TimelineError
from app.media_providers.http import ProviderError
from app.media_providers.schemas import SubmittedJob
from app.services.workflows import ConflictError


@pytest.fixture
def executor(monkeypatch, media_run, tmp_path):
    identity, _, run_id = media_run
    settings = get_settings().model_copy(
        update={
            "media_live_enabled": True,
            "media_storage_path": tmp_path / "media",
            "elevenlabs_api_key": SecretStr("test-not-a-real-key"),
            "heygen_api_key": SecretStr("test-not-a-real-key"),
        }
    )
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    monkeypatch.setattr(service.shutil, "which", lambda _: "test-executable")
    # These are orchestration-only receipts. Actual decoding is covered in test_media_files.
    monkeypatch.setattr(service.files, "validate_speech", lambda *args: 1.0)
    monkeypatch.setattr(service.files, "preflight_speech_layout", lambda *args: {})
    calls = []

    def invoke(directory, saved, job, *args):
        # Separate connection observes a committed RUNNING attempt before provider work.
        assert row(identity, "media_jobs", job["id"])["status"] == "RUNNING"
        assert row(identity, "skill_runs", job["skill_run_id"])["status"] == "RUNNING"
        calls.append(job["stage"])
        return synthetic_result(identity, run_id, job["stage"])

    monkeypatch.setattr(service, "_invoke", invoke)
    return calls


def execute(client, identity, run_id):
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 200, response.text
    for job in response.json()["jobs"]:
        assert not {
            "cost",
            "actual_cost",
            "expected_max_cost",
            "provider",
            "model",
            "provider_usage",
            "failure_request_id",
            "input",
            "output",
        }.intersection(job)
        if job.get("result"):
            assert not {
                "provider",
                "model",
                "provider_usage",
                "request_id",
                "output_url",
            }.intersection(job["result"])
    return response.json()


def ready(client, media_run, executor, database):
    identity, _, run_id = media_run
    first = execute(client, identity, run_id)
    assert first["status"] == "AVATAR_PENDING"
    with database.begin() as conn:
        conn.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:id"),
            {"id": run_id},
        )
    assert execute(client, identity, run_id)["status"] == "AVATAR_READY"
    return execute(client, identity, run_id)


def test_service_resumes_only_committed_checkpoints_and_redacts_provider_urls(
    client, media_run, executor, database
):
    identity, workflow, run_id = media_run
    final = ready(client, media_run, executor, database)
    assert final["status"] == "AWAITING_APPROVAL"
    assert executor == [
        "SPEECH",
        "IMAGE_UPLOAD",
        "AUDIO_UPLOAD",
        "AVATAR_SUBMIT",
        "AVATAR_POLL",
        "COMPOSE",
    ]
    assert final["approvals"] == []
    assert "never-fetched" not in str(final)
    history = client.get(f"/v1/workflow-runs/{workflow['id']}/artifacts", headers=headers(identity))
    assert "never-fetched" not in history.text
    execute(client, identity, run_id)
    assert len(executor) == 6
    assert len(records(identity, "media_jobs", run_id)) == 6


def test_execution_disabled_without_credentials_before_reservation(client, media_run, monkeypatch):
    identity, _, run_id = media_run
    monkeypatch.setattr(service, "dependencies", lambda: {"live_enabled": False})
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 409
    assert records(identity, "media_jobs", run_id) == []


def test_unsupported_portrait_fails_before_any_paid_reservation(
    client, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run

    def unsupported(*args):
        raise ConflictError("Speaking media requires an intact pinned PNG or JPEG portrait")

    monkeypatch.setattr(service, "_portrait", unsupported)
    assert (
        client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity)).status_code
        == 409
    )
    assert records(identity, "media_jobs", run_id) == [] and executor == []


def test_layout_preflight_fails_before_any_paid_reservation(
    client, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run

    def unsupported(*args):
        raise MediaFileError("UNSUPPORTED_GLYPH")

    monkeypatch.setattr(service.files, "preflight_layout", unsupported)
    response = client.post(f"/v1/media-runs/{run_id}/audition", headers=headers(identity))
    assert response.status_code == 409
    assert records(identity, "media_jobs", run_id) == [] and executor == []


def test_voice_audition_needs_no_heygen_and_stops_before_avatar_spend(
    client, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run
    settings = service.get_settings().model_copy(update={"heygen_api_key": None})
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    route = f"/v1/media-runs/{run_id}/audition"
    first = client.post(route, headers=headers(identity))
    assert first.status_code == 200 and first.json()["status"] == "SPEECH_READY"
    assert client.post(route, headers=headers(identity)).json()["status"] == "SPEECH_READY"
    assert executor == ["SPEECH"] and len(records(identity, "media_jobs", run_id)) == 1
    assert (
        client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity)).status_code
        == 409
    )
    assert executor == ["SPEECH"]


def test_speech_adapter_does_not_initialize_presenter_without_heygen_key(monkeypatch, tmp_path):
    settings = get_settings().model_copy(
        update={"elevenlabs_api_key": SecretStr("test-only"), "heygen_api_key": None}
    )
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    calls = []

    class Voice:
        def __init__(self, key):
            assert key == settings.elevenlabs_api_key

        def speech(self, script, voice_id, model):
            calls.append((script, voice_id, model))
            return "synthetic-response"

    def no_presenter(*args):
        raise AssertionError("Voice audition must not initialize HeyGen")

    monkeypatch.setattr(service, "ElevenLabs", Voice)
    monkeypatch.setattr(service, "HeyGen", no_presenter)
    monkeypatch.setattr(service.files, "store_speech", lambda *args: {"stored": args[1]})
    result = service._invoke(
        tmp_path,
        {"script": {"text": "Approved words"}},
        {"stage": "SPEECH"},
        {"voice_id": "chosen", "tts_model": "eleven_v3"},
        None,
        None,
        {},
    )
    assert result == {"stored": "synthetic-response"}
    assert calls == [("Approved words", "chosen", "eleven_v3")]


def test_voice_audition_can_explicitly_continue_without_repeating_speech(
    client, media_run, executor
):
    identity, _, run_id = media_run
    assert (
        client.post(f"/v1/media-runs/{run_id}/audition", headers=headers(identity)).json()["status"]
        == "SPEECH_READY"
    )
    assert execute(client, identity, run_id)["status"] == "AVATAR_PENDING"
    assert executor == ["SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD", "AVATAR_SUBMIT"]


def test_voice_audition_preserves_receipt_recovery_without_new_layout_check(
    client, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run
    job = row(identity, "media_jobs", reserve(identity, run_id, "SPEECH"))
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    service._receipt(directory, job, synthetic_result(identity, run_id, "SPEECH"))

    def must_not_run(*args):
        raise AssertionError("Receipt recovery must not depend on new layout preflight")

    monkeypatch.setattr(service.files, "preflight_layout", must_not_run)
    response = client.post(f"/v1/media-runs/{run_id}/audition", headers=headers(identity))
    assert response.json()["status"] == "SPEECH_READY" and executor == []


@pytest.mark.parametrize("category", ["SILENT_SPEECH_AUDIO", "INVALID_SPEECH_AUDIO"])
def test_recovered_speech_receipt_is_checked_before_success(
    client, media_run, executor, monkeypatch, category
):
    identity, _, run_id = media_run
    job = row(identity, "media_jobs", reserve(identity, run_id, "SPEECH"))
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    result = synthetic_result(identity, run_id, "SPEECH")
    service._receipt(directory, job, result)
    checked = []

    def reject(path, digest):
        checked.append((path, digest))
        raise MediaFileError(category)

    monkeypatch.setattr(service.files, "validate_speech", reject)
    response = client.post(f"/v1/media-runs/{run_id}/audition", headers=headers(identity))
    assert response.status_code == 200 and response.json()["status"] == "FAILED"
    assert checked == [(directory, result["audio_sha256"])]
    jobs = records(identity, "media_jobs", run_id)
    assert len(jobs) == 1 and jobs[0]["status"] == "FAILED"
    assert jobs[0]["error_category"] == "INVALID_MEDIA_OUTPUT" and executor == []


@pytest.mark.parametrize("category", ["SILENT_SPEECH_AUDIO", "INVALID_SPEECH_AUDIO"])
def test_existing_speech_is_rechecked_before_paid_avatar_reservation(
    client, media_run, executor, monkeypatch, category
):
    identity, _, run_id = media_run
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    expected = synthetic_result(identity, run_id, "SPEECH")["audio_sha256"]
    checked = []

    def reject(path, digest):
        checked.append(digest)
        raise MediaFileError(category)

    monkeypatch.setattr(service.files, "validate_speech", reject)
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 409
    assert checked == [expected] and executor == []
    jobs = records(identity, "media_jobs", run_id)
    assert len(jobs) == 3
    assert {job["stage"] for job in jobs} == {"SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"}
    assert row(identity, "media_runs", run_id)["status"] == "ASSETS_READY"


@pytest.mark.parametrize("checkpoint", ["SPEECH_READY", "ASSETS_READY"])
def test_timeline_revision_returns_safe_findings_before_upload_or_paid_avatar(
    client, media_run, executor, monkeypatch, checkpoint
):
    identity, _, run_id = media_run
    stages = (
        ["SPEECH"] if checkpoint == "SPEECH_READY" else ["SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"]
    )
    for stage in stages:
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )

    def reject(*args):
        raise service.files.MediaTimelineError(
            TimelineError(
                "FACT_CARD_READING_TIME", "fact-1", required_seconds=5.0, available_seconds=2.0
            )
        )

    monkeypatch.setattr(service.files, "preflight_speech_layout", reject)
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 200
    assert "FACT_CARD_READING_TIME" in response.text and "revise the script" in response.text
    assert executor == []
    assert len(records(identity, "media_jobs", run_id)) == len(stages)
    assert row(identity, "media_runs", run_id)["status"] == "BLOCKED"
    assert response.json()["error_category"] == "TIMELINE_REVISION_REQUIRED"


def test_paid_avatar_receives_exact_persisted_submission_contract(media_run, monkeypatch, tmp_path):
    identity, _, run_id = media_run
    for stage in ("SPEECH", "IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        finish(
            identity, reserve(identity, run_id, stage), synthetic_result(identity, run_id, stage)
        )
    job = row(identity, "media_jobs", reserve(identity, run_id, "AVATAR_SUBMIT"))
    settings = get_settings().model_copy(update={"heygen_api_key": SecretStr("test-only-key")})
    monkeypatch.setattr(service, "get_settings", lambda: settings)
    calls = []

    class Presenter:
        def __init__(self, key):
            pass

        def create(self, image, audio, *, submission):
            calls.append((image, audio, submission))
            assert (
                row(identity, "media_jobs", job["id"])["input"]["heygen_submission"] == submission
            )
            return SubmittedJob(request_id="synthetic-avatar", status="QUEUED")

    monkeypatch.setattr(service, "HeyGen", Presenter)
    result = service._invoke(
        tmp_path,
        row(identity, "media_runs", run_id),
        job,
        {},
        None,
        None,
        {
            stage: synthetic_result(identity, run_id, stage)
            for stage in ("IMAGE_UPLOAD", "AUDIO_UPLOAD")
        },
    )
    assert result["request_id"] == "synthetic-avatar"
    assert calls == [("synthetic-image", "synthetic-audio", job["input"]["heygen_submission"])]


def saved_audio(media_run):
    identity, _, run_id = media_run
    content = b"offline-synthetic-mp3" * 60
    digest = hashlib.sha256(content).hexdigest()
    result = synthetic_result(identity, run_id, "SPEECH")
    result.update(audio_sha256=digest, audio_size_bytes=len(content))
    finish(identity, reserve(identity, run_id, "SPEECH"), result)
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    (directory / "speech.mp3").write_bytes(content)
    return f"/v1/media-runs/{run_id}/audio/{digest}", content, directory


def test_voice_preview_is_hash_pinned_private_bounded_and_tenant_scoped(
    client, media_run, executor, media_identities
):
    identity, _, run_id = media_run
    route, content, directory = saved_audio(media_run)
    assert client.get(route).status_code == 401
    assert client.get(route, headers=headers(media_identities[1])).status_code == 404
    response = client.get(route, headers=headers(identity))
    assert response.status_code == 200 and response.content == content
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert (
        client.get(
            f"/v1/media-runs/{run_id}/audio/{'0' * 64}", headers=headers(identity)
        ).status_code
        == 409
    )
    assert (
        client.get(f"/v1/media-runs/{run_id}/audio/invalid", headers=headers(identity)).status_code
        == 422
    )
    (directory / "speech.mp3").write_bytes(b"changed")
    assert client.get(route, headers=headers(identity)).status_code == 409
    (directory / "speech.mp3").write_bytes(b"x" * 12_000_001)
    assert client.get(route, headers=headers(identity)).status_code == 409
    assert executor == []


@pytest.mark.parametrize("change", ["content", "profile", "run", "failed", "unknown"])
def test_voice_preview_rejects_stale_or_failed_dependencies(client, media_run, executor, change):
    identity, workflow, run_id = media_run
    route, _, _ = saved_audio(media_run)
    if change == "content":
        draft = artifact_data(client, identity, workflow)["content_asset_versions"][0]["payload"]
        revise(client, identity, workflow, draft)
    elif change == "profile":
        profile(identity, profile_payload(voice_id="changed-voice"))
    elif change == "run":
        start(identity, workflow, row(identity, "media_runs", run_id)["profile_id"])
    else:
        fail(identity, reserve(identity, run_id, "IMAGE_UPLOAD"), unknown=change == "unknown")
    assert client.get(route, headers=headers(identity)).status_code == 409


def test_audio_sql_wrapper_requires_context_current_speech_and_runtime_grant(
    media_run, media_identities, executor, database
):
    identity, _, run_id = media_run
    statement = "SELECT check_media_audio_access(:run)"
    with engine().connect() as connection, pytest.raises(DBAPIError) as denied:
        connection.execute(text(statement), {"run": run_id})
    assert denied.value.orig.sqlstate == "42501"
    with pytest.raises(DBAPIError) as missing:
        sql(media_identities[1], statement, {"run": run_id})
    assert missing.value.orig.sqlstate == "P0002"
    with pytest.raises(DBAPIError):
        sql(identity, statement, {"run": run_id})
    saved_audio(media_run)
    assert sql(identity, statement, {"run": run_id})["provider"] == "elevenlabs"
    with database.connect() as connection:
        assert connection.execute(
            text(
                "SELECT has_function_privilege('mediaos_runtime','public.check_media_audio_access(uuid)','EXECUTE')"
            )
        ).scalar_one()
        assert not connection.execute(
            text(
                "SELECT has_function_privilege('mediaos_runtime','private.check_media_current(media_runs)','EXECUTE')"
            )
        ).scalar_one()
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM pg_proc p, LATERAL aclexplode(p.proacl) a WHERE p.oid='public.check_media_audio_access(uuid)'::regprocedure AND a.grantee=0 AND a.privilege_type='EXECUTE'"
                )
            ).scalar_one()
            == 0
        )


def test_transient_compose_download_resumes_without_repeating_paid_stages(
    client, media_run, executor, monkeypatch, database
):
    identity, _, run_id = media_run
    original = service._invoke
    compose_attempts = 0

    def unavailable_once(directory, saved, job, *args):
        nonlocal compose_attempts
        if job["stage"] == "COMPOSE":
            compose_attempts += 1
            if compose_attempts == 1:
                raise service.files.MediaRetrievalError(retry_after_seconds=1)
        return original(directory, saved, job, *args)

    monkeypatch.setattr(service, "_invoke", unavailable_once)
    assert ready(client, media_run, executor, database)["status"] == "AVATAR_READY"
    failed = next(
        job for job in records(identity, "media_jobs", run_id) if job["stage"] == "COMPOSE"
    )
    assert failed["status"] == "FAILED" and failed["retryable"] and failed["actual_cost"] == 0
    time.sleep(1.05)
    assert execute(client, identity, run_id)["status"] == "AWAITING_APPROVAL"
    assert (
        compose_attempts == 2 and executor.count("SPEECH") == executor.count("AVATAR_SUBMIT") == 1
    )


@pytest.mark.parametrize(
    "category,retryable,state",
    [
        ("UNKNOWN_OUTCOME", False, "UNKNOWN_OUTCOME"),
        ("AUTHENTICATION", False, "FAILED"),
        ("RATE_LIMITED", True, "CREATED"),
    ],
)
def test_provider_failure_is_persisted_without_secret_or_duplicate(
    client, media_run, executor, monkeypatch, category, retryable, state
):
    identity, _, run_id = media_run

    def fail(*args):
        raise ProviderError(
            category,
            retryable,
            request_id="safe-provider-correlation-123",
            retry_after_seconds=120 if retryable else None,
        )

    monkeypatch.setattr(service, "_invoke", fail)
    failed = execute(client, identity, run_id)
    assert failed["status"] == state
    jobs = records(identity, "media_jobs", run_id)
    assert len(jobs) == 1
    assert jobs[0]["actual_cost"] is None
    assert jobs[0]["failure_request_id"] == "safe-provider-correlation-123"
    assert "failure_request_id" not in failed["jobs"][0]
    assert failed["jobs"][0]["error_category"] == jobs[0]["error_category"]
    if retryable:
        assert (jobs[0]["retry_at"] - jobs[0]["ended_at"]).total_seconds() >= 120
        assert (
            client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity)).status_code
            == 409
        )
    else:
        assert execute(client, identity, run_id)["status"] == state
    assert len(records(identity, "media_jobs", run_id)) == 1


def test_interrupted_generation_without_receipt_is_held(client, media_run, executor):
    identity, _, run_id = media_run
    reserve(identity, run_id, "SPEECH")
    result = execute(client, identity, run_id)
    assert result["status"] == "UNKNOWN_OUTCOME" and executor == []


def test_database_checkpoint_outage_recovers_receipt_without_paid_replay(
    client, media_run, executor, monkeypatch
):
    identity, _, run_id = media_run
    original = service._finish
    calls = 0

    def interrupted(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise DBAPIError("checkpoint", {}, RuntimeError("temporary test outage"))
        return original(*args)

    monkeypatch.setattr(service, "_finish", interrupted)
    response = client.post(f"/v1/media-runs/{run_id}/execute", headers=headers(identity))
    assert response.status_code == 503
    assert records(identity, "media_jobs", run_id)[0]["status"] == "RUNNING"
    assert execute(client, identity, run_id)["status"] == "SPEECH_READY"
    assert executor == ["SPEECH"]


def test_corrupt_recovery_receipt_does_not_strand_running_job(client, media_run, executor):
    identity, _, run_id = media_run
    job = row(identity, "media_jobs", reserve(identity, run_id, "SPEECH"))
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    (directory / f"receipt-{job['id']}.json").write_bytes(b'{"partial":')
    assert execute(client, identity, run_id)["status"] == "UNKNOWN_OUTCOME"
    assert executor == []
    assert row(identity, "media_jobs", job["id"])["status"] == "UNKNOWN_OUTCOME"


def test_interrupted_generation_with_receipt_recovers_without_provider_replay(
    client, media_run, executor
):
    identity, _, run_id = media_run
    job = row(identity, "media_jobs", reserve(identity, run_id, "SPEECH"))
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    service._receipt(directory, job, synthetic_result(identity, run_id, "SPEECH"))
    result = execute(client, identity, run_id)
    assert result["status"] == "SPEECH_READY" and executor == []
    assert row(identity, "media_jobs", job["id"])["status"] == "SUCCEEDED"


def test_expired_prices_preserve_receipt_recovery_without_new_paid_reservations(
    client, media_run, executor, database
):
    identity, _, run_id = media_run
    job = row(identity, "media_jobs", reserve(identity, run_id, "SPEECH"))
    directory = service.files.media_directory(
        service.get_settings().media_storage_path, UUID(identity["tenant_id"]), run_id
    )
    service._receipt(directory, job, synthetic_result(identity, run_id, "SPEECH"))
    with aged_media_prices(database):
        assert execute(client, identity, run_id)["status"] == "SPEECH_READY"
    assert executor == []
    assert len(records(identity, "media_jobs", run_id)) == 1
    assert row(identity, "media_jobs", job["id"])["status"] == "SUCCEEDED"


def test_review_checks_actual_bytes_and_export_needs_exact_approval(
    client, media_run, executor, database, monkeypatch
):
    identity, _, run_id = media_run
    final = ready(client, media_run, executor, database)
    payload = {
        "manifest_hash": final["manifest_hash"],
        "decision": "APPROVE",
        "checks": HUMAN_CHECKS,
    }
    assert (
        client.post(
            f"/v1/media-runs/{run_id}/review", headers=headers(identity, "APPROVER"), json=payload
        ).status_code
        == 409
    )
    assert records(identity, "media_approval_records", run_id) == []
    checked = []

    def validated(directory, manifest):
        checked.append(manifest["video_sha256"])
        return b"test-decoded-mp4"

    monkeypatch.setattr(service.files, "validate_final", validated)
    assert (
        client.get(
            f"/v1/media-runs/{run_id}/video?export=true", headers=headers(identity)
        ).status_code
        == 409
    )
    assert (
        client.get(f"/v1/media-runs/{run_id}/video", headers=headers(identity)).status_code == 200
    )
    assert (
        client.post(
            f"/v1/media-runs/{run_id}/review", headers=headers(identity), json=payload
        ).status_code
        == 403
    )
    approved = client.post(
        f"/v1/media-runs/{run_id}/review", headers=headers(identity, "APPROVER"), json=payload
    )
    assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
    assert len(checked) == 2
    assert (
        client.get(
            f"/v1/media-runs/{run_id}/video?export=true", headers=headers(identity)
        ).status_code
        == 200
    )

    def corrupted(*args):
        raise MediaFileError("MEDIA_INTEGRITY_FAILED")

    monkeypatch.setattr(service.files, "validate_final", corrupted)
    assert (
        client.get(
            f"/v1/media-runs/{run_id}/video?export=true", headers=headers(identity)
        ).status_code
        == 409
    )


def test_media_api_auth_scope_idempotency_and_input_contracts(client, media_run, media_identities):
    identity, workflow, run_id = media_run
    saved = row(identity, "media_runs", run_id)
    assert client.get("/v1/media-dependencies").status_code == 401
    assert (
        client.get(f"/v1/media-runs/{run_id}", headers=headers(media_identities[1])).status_code
        == 404
    )
    payload = {
        "profile_id": str(saved["profile_id"]),
        "selected_paths": saved["selected_paths"],
        "idempotency_key": saved["idempotency_key"],
    }
    route = f"/v1/workflow-runs/{workflow['id']}/media-runs"
    assert client.post(route, headers=headers(identity), json=payload).json()["id"] == str(run_id)
    payload["selected_paths"] = ["cta"]
    assert client.post(route, headers=headers(identity), json=payload).status_code == 409
    payload["idempotency_key"] = str(uuid4())
    payload["selected_paths"] = ["caption", "caption"]
    assert client.post(route, headers=headers(identity), json=payload).status_code == 422
