"""Immutable parser revisions retain the exact original capture and tenant boundaries."""
# ruff: noqa: F811 -- imported pytest fixtures are selected by parameter name.

from uuid import UUID

import pytest
import test_organization as organization_helpers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_intelligence import document, ingest, intelligence  # noqa: F401
from test_story_coordinator import generate

from app.db.repository import transaction

organization = organization_helpers.organization


def snapshots(identity):
    data = document()
    ingest(identity, {data["codigoBDNS"]: data})
    with transaction(identity["tenant"], identity["ingestor"]) as repo:
        opportunity = repo.one(
            "opportunities", canonical_external_id="ES:BDNS:" + data["codigoBDNS"]
        )
        link = repo.one("source_links", opportunity_id=opportunity["id"])
        normalized = repo.one("source_snapshots", id=link["source_snapshot_id"])
        raw = repo.one("source_snapshots", id=normalized["parent_snapshot_id"])
        return raw, normalized


def clone(repo, original, revision):
    # This uses the restricted trusted-ingestor INSERT boundary, not an admin mutation.
    fields = (
        "workflow_run_id",
        "raw_document_id",
        "source_definition_id",
        "representation",
        "parent_snapshot_id",
        "source_type",
        "origin",
        "canonical_url",
        "title",
        "publisher",
        "raw_content",
        "checksum",
        "captured_at",
        "classification",
        "is_fixture",
        "metadata",
        "evidence_input",
        "environment",
    )
    return repo.insert(
        "source_snapshots",
        **{field: original[field] for field in fields},
        normalization_revision=revision,
        created_by=repo.principal_id,
    )


def test_same_raw_capture_supports_distinct_immutable_normalized_revisions(intelligence):
    identity = intelligence[0]
    raw, normalized = snapshots(identity)
    with transaction(identity["tenant"], identity["ingestor"]) as repo:
        # Revision1 represents the preserved earlier parser output; neither row is overwritten.
        legacy = clone(repo, normalized, 1)
        recovered = clone(repo, normalized, 3)
        records = repo.all(
            "source_snapshots",
            raw_document_id=raw["raw_document_id"],
            representation="NORMALIZED",
            workflow_run_id=None,
        )
        assert sorted(item["normalization_revision"] for item in records) == [1, 2, 3]
        assert legacy["id"] != recovered["id"] and recovered["id"] != normalized["id"]
        assert all(item["parent_snapshot_id"] == raw["id"] for item in records)
        assert all(item["raw_document_id"] == raw["raw_document_id"] for item in records)
        assert repo.one("source_snapshots", id=raw["id"])["normalization_revision"] == 1
        assert repo.one("source_snapshots", id=normalized["id"]) == normalized


def test_normalization_revision_duplicate_is_rejected_by_database(intelligence):
    identity = intelligence[0]
    _, normalized = snapshots(identity)
    with pytest.raises(DBAPIError) as error:
        with transaction(identity["tenant"], identity["ingestor"]) as repo:
            clone(repo, normalized, normalized["normalization_revision"])
    assert error.value.orig.sqlstate == "23505"


@pytest.mark.parametrize("revision", [0, 1001])
def test_normalization_revision_bounds_are_enforced(intelligence, revision):
    identity = intelligence[0]
    _, normalized = snapshots(identity)
    with pytest.raises(DBAPIError) as error:
        with transaction(identity["tenant"], identity["ingestor"]) as repo:
            clone(repo, normalized, revision)
    assert error.value.orig.sqlstate == "23514"


def test_raw_capture_cannot_claim_new_normalization_revision(intelligence):
    identity = intelligence[0]
    raw, _ = snapshots(identity)
    with pytest.raises(DBAPIError) as error:
        with transaction(identity["tenant"], identity["ingestor"]) as repo:
            clone(repo, raw, 2)
    assert error.value.orig.sqlstate == "23514"


def test_runtime_and_administrator_cannot_rewrite_existing_revision(intelligence, database):
    identity = intelligence[0]
    _, normalized = snapshots(identity)
    for token in (identity["ingestor"], identity["tokens"]["ADMIN"]):
        with pytest.raises(DBAPIError) as error:
            with transaction(identity["tenant"], token) as repo:
                repo.connection.execute(
                    text("UPDATE source_snapshots SET normalization_revision=3 WHERE id=:id"),
                    {"id": normalized["id"]},
                )
        assert error.value.orig.sqlstate == "42501"
    # The new immutable-revision trigger also stops accidental maintenance updates.
    with pytest.raises(DBAPIError) as error:
        with database.begin() as conn:
            conn.execute(
                text("UPDATE source_snapshots SET normalization_revision=3 WHERE id=:id"),
                {"id": normalized["id"]},
            )
    assert error.value.orig.sqlstate == "23514"
    with transaction(identity["tenant"], identity["ingestor"]) as repo:
        assert repo.one("source_snapshots", id=normalized["id"]) == normalized


def test_cross_tenant_cannot_read_reference_or_modify_normalization(intelligence):
    identity, other = intelligence
    _, normalized = snapshots(identity)
    with transaction(other["tenant"], other["ingestor"]) as repo:
        assert repo.all("source_snapshots", id=normalized["id"]) == []
    with pytest.raises(DBAPIError):
        with transaction(other["tenant"], other["ingestor"]) as repo:
            clone(repo, normalized, 3)
    with pytest.raises(DBAPIError):
        with transaction(other["tenant"], other["ingestor"]) as repo:
            repo.connection.execute(
                text("UPDATE source_snapshots SET normalization_revision=3 WHERE id=:id"),
                {"id": normalized["id"]},
            )


def test_guarded_opportunity_workflow_inherits_exact_normalized_revision(organization):
    identity = organization[0]
    result = generate(identity)
    assert result.status == "READY_FOR_REVIEW", result.model_dump(mode="json")
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        copy = repo.one("source_snapshots", id=result.workflow.source_snapshot_id)
        original = repo.one("source_snapshots", id=copy["parent_snapshot_id"])
        assert copy["normalization_revision"] == original["normalization_revision"] == 2
        assert copy["representation"] == original["representation"] == "NORMALIZED"
        assert copy["evidence_input"] == original["evidence_input"]
        assert copy["checksum"] == original["checksum"]
        assert not repo.all("approval_records", workflow_run_id=result.workflow.id)
