"""Typed one-shot reserved worker checks without a database or provider network."""

import io
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image
from pydantic import SecretStr, ValidationError
from test_community_unit import character_config

from app.characters import service
from app.db.repository import canonical_hash
from app.media_providers.gemini import GeminiImageResult, GeminiUsage
from app.media_providers.http import ProviderError
from app.services.workflows import ConflictError


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


@pytest.fixture
def reserved(monkeypatch):
    tenant, run, influencer, character, visual = (uuid4() for _ in range(5))
    payload = {
        "schema_version": 1,
        "model": "gemini-3.1-flash-image",
        "character": character_config().model_dump(mode="json"),
        "direction": None,
        "policy_hash": "1" * 64,
        "request_hash": "2" * 64,
        "character_config_version_id": str(character),
        "visual_config_version_id": str(visual),
    }
    row = {
        "id": run,
        "tenant_id": tenant,
        "influencer_id": influencer,
        "character_config_version_id": character,
        "visual_config_version_id": visual,
        "status": "GENERATING",
        "mode": "GENERATE",
        "maximum_cost_usd": Decimal("4.20"),
        "input_hash": "2" * 64,
    }
    job = {
        "id": uuid4(),
        "tenant_id": tenant,
        "character_run_id": run,
        "influencer_id": influencer,
        "status": "RUNNING",
        "attempt": 1,
        "provider": "gemini",
        "model": "gemini-3.1-flash-image",
        "is_mock": False,
        "retryable": False,
        "expected_max_cost": Decimal("4.20"),
        "input": payload,
        "input_hash": canonical_hash(payload),
    }
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            character_generation_live_enabled=True, gemini_api_key=SecretStr("offline-placeholder")
        ),
    )
    buffer = io.BytesIO()
    Image.new("RGB", (768, 1376), (52, 84, 132)).save(buffer, "PNG")
    usage = GeminiUsage(prompt_token_count=60, candidates_token_count=1124, total_token_count=1184)
    calls, receipts = [], []

    class FakeAdapter:
        def generate_portrait(self, parameters):
            calls.append(parameters)
            return GeminiImageResult(
                image=buffer.getvalue(),
                mime_type="image/png",
                width=768,
                height=1376,
                usage=usage,
                model_version="gemini-3.1-flash-image",
                response_id="offline-only",
            )

    monkeypatch.setattr(service.files, "store", lambda _t, _i, _c: "3" * 64)
    monkeypatch.setattr(service, "_receipt", lambda _t, _r, _j, result: receipts.append(result))
    return tenant, row, job, FakeAdapter(), calls, receipts, usage


def test_exact_reserved_worker_saves_typed_portrait_and_receipt_without_approval(reserved):
    tenant, row, job, adapter, calls, receipts, _usage = reserved
    result = service.generate_reserved_portrait(tenant, row, job, adapter)
    assert len(calls) == 1 and receipts == [result]
    assert result["manifest"]["width"] == 768 and result["manifest"]["height"] == 1376
    assert row["status"] == "GENERATING" and job["status"] == "RUNNING"


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "UNKNOWN_OUTCOME"),
        ("attempt", 2),
        ("provider", "mock"),
        ("model", "unapproved-model"),
        ("is_mock", True),
        ("retryable", True),
        ("expected_max_cost", Decimal("0")),
        ("expected_max_cost", Decimal("4.21")),
        ("tenant_id", uuid4()),
        ("character_run_id", uuid4()),
        ("influencer_id", uuid4()),
        ("input_hash", "0" * 64),
    ],
)
def test_reserved_worker_rejects_wrong_job_before_provider_call(reserved, field, value):
    tenant, row, job, adapter, calls, receipts, _usage = reserved
    job[field] = value
    with pytest.raises(ConflictError):
        service.generate_reserved_portrait(tenant, row, job, adapter)
    assert calls == [] and receipts == []


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "UNKNOWN_OUTCOME"),
        ("mode", "UPLOAD"),
        ("tenant_id", uuid4()),
        ("input_hash", "0" * 64),
        ("character_config_version_id", uuid4()),
        ("visual_config_version_id", uuid4()),
    ],
)
def test_reserved_worker_rejects_wrong_run_before_provider_call(reserved, field, value):
    tenant, row, job, adapter, calls, receipts, _usage = reserved
    row[field] = value
    with pytest.raises(ConflictError):
        service.generate_reserved_portrait(tenant, row, job, adapter)
    assert calls == [] and receipts == []


def test_reserved_worker_rejects_untyped_input_before_provider_call(reserved):
    tenant, row, job, adapter, calls, receipts, _usage = reserved
    job["input"]["extra_instruction"] = "not-allowed"
    job["input_hash"] = canonical_hash(job["input"])
    with pytest.raises(ValidationError):
        service.generate_reserved_portrait(tenant, row, job, adapter)
    assert calls == [] and receipts == []


def test_reserved_worker_disabled_flag_prevents_provider_call(reserved, monkeypatch):
    tenant, row, job, adapter, calls, receipts, _usage = reserved
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            character_generation_live_enabled=False, gemini_api_key=SecretStr("offline-placeholder")
        ),
    )
    with pytest.raises(ConflictError):
        service.generate_reserved_portrait(tenant, row, job, adapter)
    assert calls == [] and receipts == []


def test_local_storage_failure_retains_valid_provider_usage(reserved, monkeypatch):
    tenant, row, job, adapter, calls, receipts, usage = reserved

    def fail(*_args):
        raise OSError("local failure")

    monkeypatch.setattr(service.files, "store", fail)
    with pytest.raises(ProviderError) as caught:
        service.generate_reserved_portrait(tenant, row, job, adapter)
    assert caught.value.category == "LOCAL_EXECUTION_FAILED" and caught.value.usage == usage
    assert len(calls) == 1 and receipts == []
