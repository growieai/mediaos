"""Fail closed on stale recovered receipts and malformed composition provenance."""

from copy import deepcopy

import pytest
from sqlalchemy.exc import DBAPIError
from test_generated_visuals_files import generated_sidecar
from test_generated_visuals_unit import ExecutionHarness, job, run

from app.generated_visuals import service
from app.media import files
from app.services.workflows import ConflictError


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


@pytest.mark.parametrize("value", ["", "*.cloudfront.net", "https://cdn.example/path", "127.0.0.1"])
def test_invalid_host_configuration_reports_unavailable_without_crashing_readiness(value):
    assert service._configured_hosts(value) is False


@pytest.mark.parametrize(
    "field,value",
    [("start", False), ("end", True), ("start", float("nan")), ("end", float("inf"))],
)
def test_generated_timing_requires_finite_numbers_not_boolean_aliases(field, value):
    sidecar = generated_sidecar()
    sidecar["shots"][0][field] = value
    with pytest.raises(files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        files._validate_generated_sidecar(
            sidecar, {"shots": [{"block_id": "hook", "start": 0.0, "end": 1.0}]}
        )


def test_generated_sidecar_schema_version_cannot_be_boolean():
    sidecar = generated_sidecar()
    sidecar["schema_version"] = True
    with pytest.raises(files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        files._validate_generated_sidecar(
            sidecar, {"shots": [{"block_id": "hook", "start": 0.0, "end": 1.0}]}
        )


def test_generated_window_cannot_be_zero_length_even_if_timeline_matches():
    sidecar = generated_sidecar()
    sidecar["shots"][0]["end"] = 0.0
    with pytest.raises(files.MediaFileError, match="GENERATED_PROVENANCE_MISMATCH"):
        files._validate_generated_sidecar(
            sidecar, {"shots": [{"block_id": "hook", "start": 0.0, "end": 0.0}]}
        )


def test_recovered_receipt_violating_current_policy_is_persisted_as_blocked(monkeypatch, tmp_path):
    active = job("IMAGE_UPLOAD", status="RUNNING")
    harness = ExecutionHarness(monkeypatch, tmp_path, run("IMAGE_APPROVED"), [active])
    harness.saved_receipt = {"schema_version": 1}

    class StalePolicy(Exception):
        sqlstate = "23514"

    def blocked(*args):
        raise DBAPIError(None, None, StalePolicy("stale approved revision"))

    monkeypatch.setattr(service, "_finish", blocked)
    harness.execute_run()
    assert harness.failures == [("POLICY_BLOCKED", {})]
    assert not harness.reservations
    assert not harness.invocations
    assert any("pg_advisory_unlock" in query for query in harness.sql)


def test_corrupt_paid_receipt_preserves_unknown_without_loading_damaged_portrait(
    monkeypatch, tmp_path
):
    active = job("IMAGE_GENERATE", status="RUNNING")
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), [active])

    def corrupted(*args):
        raise ConflictError("Invalid persisted receipt envelope")

    def portrait(*args):
        raise AssertionError("Portrait reads must not prevent interrupted-job classification")

    monkeypatch.setattr(service, "_receipt", corrupted)
    monkeypatch.setattr(service, "_portrait", portrait)
    harness.execute_run()
    assert harness.failures == [("PROCESS_INTERRUPTED", {"retryable": False, "unknown": True})]
    assert not harness.reservations
    assert not harness.invocations


def test_validation_uses_latest_completed_poll_not_repository_order(monkeypatch, tmp_path):
    invoke = service._invoke
    completed = job(
        "VIDEO_POLL", attempt=4, result={"status": "COMPLETED", "output_url": "exact-latest"}
    )
    old = job("VIDEO_POLL", attempt=2, result={"status": "COMPLETED", "output_url": "old"})
    waiting = job("VIDEO_POLL", attempt=5, result={"status": "RUNNING"})
    harness = ExecutionHarness(
        monkeypatch, tmp_path, run("GENERATING_VIDEO"), [completed, waiting, old]
    )
    from contextlib import nullcontext

    monkeypatch.setattr(service, "transaction", lambda *_: nullcontext(harness))
    observed = []
    monkeypatch.setattr(
        service.files, "normalize", lambda _, url, duration: observed.append(url) or {}
    )
    item = deepcopy(job("VIDEO_VALIDATE"))
    item["input"].update(image_sha256="b" * 64, duration_seconds=5)
    row = {**harness.row, "executor_token": "fixture-session"}
    invoke(harness.tenant_id, row, item, (b"fixture", "image/png"))
    assert observed == ["exact-latest"]
