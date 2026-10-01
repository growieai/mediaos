"""Post metrics preserve exact observed counters; missing or unsupported values stay unknown."""

import copy
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.db.repository import canonical_hash
from app.services.workflows import ConflictError
from app.studio.insights import ObservedMetrics, PostInsights, PublishedPostInsights, published_post


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def record(observed=True):
    captured_at = datetime(2026, 10, 1, tzinfo=UTC)
    raw = {"data": [], "private_url": "https://provider.example/private?token=hidden"}
    payload = {
        "schema_version": 1,
        "media_id": "10003",
        "captured_at": captured_at.isoformat(),
        "api_version": "v25.0",
        "raw": raw,
        "raw_hash": canonical_hash(raw),
        "metrics": {"reach": 0, "saved": None, "comments": 12, "viral_index": 99},
        "definitions": {
            "reach": "Lifetime reach",
            "saved": "Lifetime saves",
            "viral_index": "Unsupported",
        },
    }
    return {
        "publish_run_id": uuid4(),
        "workflow_run_id": uuid4(),
        "influencer_id": uuid4(),
        "influencer_name": "Creator",
        "title": "Source title",
        "username": "public_username",
        "post_id": "10003",
        "api_version": "v25.0",
        "published_at": captured_at - timedelta(days=1),
        "snapshot_id": uuid4() if observed else None,
        "snapshot_payload": payload if observed else None,
        "snapshot_hash": canonical_hash(payload) if observed else None,
        "captured_at": captured_at if observed else None,
    }


def test_zero_unknown_missing_definition_and_unsupported_metric_are_distinct():
    result = published_post(record())
    assert result.observation_status == "OBSERVED" and result.provenance == "PLATFORM"
    assert result.metrics.reach == 0
    assert result.metrics.saved is None and result.metrics.comments is None
    assert result.metrics.likes is None and result.metrics.views is None
    serialized = result.model_dump_json()
    assert (
        "viral_index" not in serialized
        and "private_url" not in serialized
        and "hidden" not in serialized
    )


def test_published_post_without_observation_has_unknown_counters():
    result = published_post(record(observed=False))
    assert result.observation_status == "NOT_OBSERVED"
    assert result.snapshot_id is result.captured_at is result.provenance is None
    assert all(value is None for value in result.metrics.model_dump().values())
    assert result.definitions == {}


@pytest.mark.parametrize(
    "field,value",
    [
        ("media_id", "wrong"),
        ("api_version", "v24.0"),
        ("raw_hash", "0" * 64),
        ("captured_at", "2026-10-02T00:00:00+00:00"),
    ],
)
def test_saved_snapshot_identity_api_hash_and_time_are_exact(field, value):
    row = record()
    row["snapshot_payload"][field] = value
    row["snapshot_hash"] = canonical_hash(row["snapshot_payload"])
    with pytest.raises(ConflictError, match="integrity validation"):
        published_post(row)


def test_snapshot_hash_tampering_is_rejected():
    row = record()
    row["snapshot_payload"]["metrics"]["reach"] = 100
    with pytest.raises(ConflictError, match="integrity validation"):
        published_post(row)


@pytest.mark.parametrize("value", [-1, True, "123", 1.5, 9007199254740992])
def test_invalid_or_javascript_unsafe_observed_counter_fails_closed(value):
    row = record()
    row["snapshot_payload"]["metrics"]["reach"] = value
    row["snapshot_hash"] = canonical_hash(row["snapshot_payload"])
    with pytest.raises(ConflictError, match="integrity validation"):
        published_post(row)


def test_unobserved_contract_cannot_claim_counter_or_snapshot():
    data = published_post(record(observed=False)).model_dump()
    for changes in (
        {"metrics": ObservedMetrics(reach=1)},
        {"snapshot_id": uuid4()},
        {"provenance": "PLATFORM"},
        {"observation_status": "OBSERVED"},
    ):
        with pytest.raises(ValidationError):
            PublishedPostInsights.model_validate(data | changes)


def test_response_has_no_predicted_or_provider_execution_fields_and_is_bounded():
    post = published_post(record())
    response = PostInsights(posts=[post])
    assert response.network_performed is False and response.limit == 50
    with pytest.raises(ValidationError):
        PostInsights(posts=[copy.deepcopy(post) for _ in range(51)])
    with pytest.raises(ValidationError):
        ObservedMetrics(viral_index=99)
