"""Persisted recovery contracts; synthetic receipts only, never a paid provider call."""

# Pytest discovers the explicitly imported fixtures.
# ruff: noqa: F811

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_media_integration import (  # noqa: F401
    budget,
    budget_payload,
    fail,
    finish,
    forbid_media_network,
    media_identities,
    media_parent,
    media_run,
    prepare_until,
    records,
    reserve,
    row,
    sql,
    synthetic_result,
)

from app.db.repository import canonical_hash
from app.media_providers.heygen import checked_submission, submission_payload


def make_poll_due(database, run_id):
    with database.begin() as connection:
        connection.execute(
            text("UPDATE media_runs SET next_poll_at=now()-interval '1 second' WHERE id=:id"),
            {"id": run_id},
        )


@pytest.mark.parametrize("last_observation", ["COMPLETED", "NETWORK"])
def test_more_than_ninety_observations_remain_resumable_without_new_spend(
    media_run, database, last_observation
):
    identity, _, run_id = media_run
    prepare_until(identity, run_id, database, "AVATAR_POLL")
    initial = row(identity, "media_runs", run_id)
    submission = next(
        j for j in records(identity, "media_jobs", run_id) if j["stage"] == "AVATAR_SUBMIT"
    )
    assert (initial["next_poll_at"] - submission["ended_at"]).total_seconds() == 5
    budget(identity, budget_payload(enabled=False))
    for attempt in range(1, 92):
        make_poll_due(database, run_id)
        job_id = reserve(identity, run_id, "AVATAR_POLL")
        pending = synthetic_result(identity, run_id, "AVATAR_POLL")
        pending.update(status="RUNNING", output_url=None, duration_seconds=None)
        finish(identity, job_id, pending)
        saved, job = row(identity, "media_runs", run_id), row(identity, "media_jobs", job_id)
        assert saved["status"] == "AVATAR_PENDING" and saved["ended_at"] is None
        assert (saved["next_poll_at"] - job["ended_at"]).total_seconds() == min(
            300, 5 * 2 ** min(attempt - 1, 6)
        )
        with pytest.raises(DBAPIError):
            reserve(identity, run_id, "AVATAR_POLL")
    make_poll_due(database, run_id)
    job_id = reserve(identity, run_id, "AVATAR_POLL")
    assert row(identity, "media_jobs", job_id)["attempt"] == 92
    if last_observation == "COMPLETED":
        finish(identity, job_id, synthetic_result(identity, run_id, "AVATAR_POLL"))
        assert row(identity, "media_runs", run_id)["status"] == "AVATAR_READY"
    else:
        sql(identity, "SELECT fail_media_job(:job,'NETWORK',true,false,1200,NULL)", {"job": job_id})
        failed, saved = row(identity, "media_jobs", job_id), row(identity, "media_runs", run_id)
        assert failed["retryable"] and saved["status"] == "AVATAR_PENDING"
        assert (failed["retry_at"] - failed["ended_at"]).total_seconds() == 1200
        assert saved["next_poll_at"] == failed["retry_at"]
        with pytest.raises(DBAPIError):
            reserve(identity, run_id, "AVATAR_POLL")
    jobs = records(identity, "media_jobs", run_id)
    assert sum(j["stage"] == "AVATAR_SUBMIT" for j in jobs) == 1
    assert sum(j["stage"] == "SPEECH" for j in jobs) == 1
    assert all(j["expected_max_cost"] == 0 for j in jobs if j["stage"] == "AVATAR_POLL")


def test_submission_contract_is_committed_hashed_and_reused_only_for_safe_retry(
    media_run, database
):
    identity, _, run_id = media_run
    prepare_until(identity, run_id, database, "AVATAR_SUBMIT")
    first = row(identity, "media_jobs", reserve(identity, run_id, "AVATAR_SUBMIT"))
    contract = first["input"]["heygen_submission"]
    expected = submission_payload("synthetic-image", "synthetic-audio")
    checked_submission(contract, expected)
    assert contract["payload"] == expected
    assert contract["request_hash"] == canonical_hash(expected)
    assert first["input_hash"] == canonical_hash(first["input"])
    assert row(identity, "skill_runs", first["skill_run_id"])["input_hash"] == first["input_hash"]
    assert datetime.fromisoformat(contract["expires_at"]) - datetime.fromisoformat(
        contract["first_reserved_at"]
    ) == timedelta(hours=24)
    sql(
        identity,
        "SELECT fail_media_job(:job,'RATE_LIMITED',true,false,1,NULL)",
        {"job": first["id"]},
    )
    with pytest.raises(DBAPIError):
        reserve(identity, run_id, "AVATAR_SUBMIT")
    time.sleep(1.1)
    second = row(identity, "media_jobs", reserve(identity, run_id, "AVATAR_SUBMIT"))
    assert second["input"]["heygen_submission"] == contract
    assert second["input_hash"] == first["input_hash"]
    assert second["request_id"] != first["request_id"]
    assert second["expected_max_cost"] == first["expected_max_cost"] > 0


def test_unknown_avatar_submission_cannot_replay_even_with_pinned_key(media_run, database):
    identity, _, run_id = media_run
    prepare_until(identity, run_id, database, "AVATAR_SUBMIT")
    job = row(identity, "media_jobs", reserve(identity, run_id, "AVATAR_SUBMIT"))
    assert job["input"]["heygen_submission"]["idempotency_key"]
    fail(identity, job["id"], unknown=True, category="UNKNOWN_OUTCOME")
    for stage in ("AVATAR_SUBMIT", "AVATAR_POLL"):
        with pytest.raises(DBAPIError):
            reserve(identity, run_id, stage)
    assert row(identity, "media_runs", run_id)["status"] == "UNKNOWN_OUTCOME"
    assert len(records(identity, "media_jobs", run_id)) == 4


@pytest.mark.parametrize("stage", ["AVATAR_SUBMIT", "AVATAR_POLL"])
def test_concurrent_recovery_reservations_create_one_committed_job(media_run, database, stage):
    identity, _, run_id = media_run
    prepare_until(identity, run_id, database, stage)
    if stage == "AVATAR_POLL":
        make_poll_due(database, run_id)

    def attempt(_):
        try:
            return reserve(identity, run_id, stage)
        except DBAPIError as error:
            assert error.orig.sqlstate == "23514"
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = list(pool.map(attempt, range(3)))
    assert sum(job is not None for job in jobs) == 1
    assert sum(j["stage"] == stage for j in records(identity, "media_jobs", run_id)) == 1


def test_submission_identity_cannot_be_injected_mutated_or_read_cross_tenant(
    media_run, media_identities, database
):
    identity, _, run_id = media_run
    prepare_until(identity, run_id, database, "AVATAR_SUBMIT")
    with pytest.raises(DBAPIError):
        reserve(identity, run_id, "AVATAR_SUBMIT", heygen_submission={"idempotency_key": "caller"})
    job = row(identity, "media_jobs", reserve(identity, run_id, "AVATAR_SUBMIT"))
    with database.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(
            text("UPDATE media_jobs SET input=input-'heygen_submission' WHERE id=:id"),
            {"id": job["id"]},
        )
    assert records(media_identities[1], "media_jobs", run_id) == []
    assert row(identity, "media_jobs", job["id"])["input"] == job["input"]
