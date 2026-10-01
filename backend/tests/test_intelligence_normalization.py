"""Immutable normalization recovery in disposable PostgreSQL; no live/provider calls."""

from uuid import UUID, uuid4

import pytest
import test_organization as organization_helpers
from conftest import headers
from test_story_coordinator import source_document, transport_factory

from app.db.repository import transaction
from app.intelligence import ingestion
from app.intelligence.connectors import EvidenceBuilder
from app.intelligence.schemas import ExtractedField
from app.organization.schemas import StoryResearchRequest
from app.organization.service import create_cycle, create_proposal_workflow
from app.services.workflows import ConflictError

organization = organization_helpers.organization


def legacy_add(self, field, value, locator, label="", unit=None):
    """Reproduce the deployed revision-1 parser without mutating persisted data."""
    if value is None or value == [] or value == "":
        return
    display = "; ".join(value) if isinstance(value, list) else str(value)
    statement = f"{label}{display}"
    start = len(self.text)
    self.text += statement + "\n"
    if len(statement) <= 2000:
        self.facts.append(
            ExtractedField(
                field=field,
                value=value if isinstance(value, list) else str(value),
                statement=statement,
                start=start,
                end=start + len(statement),
                locator=locator,
                unit=unit,
            )
        )


def research(identity, document):
    cycle = create_cycle(
        identity["tenant_id"],
        identity["tokens"]["OPERATOR"],
        StoryResearchRequest(
            influencer_id=UUID(identity["influencer_id"]), idempotency_key=uuid4().hex
        ),
        uuid4(),
    )
    return transport_factory(identity, [document])().execute(cycle["cycle"]["id"])


def test_legacy_whitespace_replay_creates_immutable_revision_and_fresh_reviewable_story(
    client, organization, monkeypatch
):
    identity = organization[0]
    document = source_document(title="  Programa oficial para empresas y pymes  ")
    document["textFin"] = "La solicitud termina en la fecha registrada.  "
    with monkeypatch.context() as legacy:
        legacy.setattr(ingestion, "NORMALIZATION_REVISION", 1)
        legacy.setattr(EvidenceBuilder, "add", legacy_add)
        first = research(identity, document)
    assert first["cycle"]["state"] == "COMPLETED"
    old_proposal = next(p for p in first["proposals"] if p["status"] == "VERIFIED")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        old_version = repo.one("opportunity_versions", id=old_proposal["opportunity_version_id"])
        old_snapshot = repo.one("source_snapshots", id=old_version["source_snapshot_id"])
        raw = repo.one("raw_source_documents", id=old_snapshot["raw_document_id"])
        original_facts = {
            fact["id"]: fact
            for fact in repo.all("opportunity_facts", source_snapshot_id=old_snapshot["id"])
        }
        assert old_snapshot["normalization_revision"] == 1
        assert old_snapshot["evidence_input"][0]["statement"] == document["descripcion"]
        original_links = repo.all("source_links", source_snapshot_id=old_snapshot["id"])

    failed = client.post(
        f"/v1/organization/proposals/{old_proposal['id']}/workflow", headers=headers(identity)
    )
    assert failed.status_code == 409, failed.text
    assert "Source normalization is outdated" in failed.text
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not repo.all("workflow_runs")

    fresh = research(identity, document)
    new_proposal = next(p for p in fresh["proposals"] if p["status"] == "VERIFIED")
    assert new_proposal["opportunity_version_id"] != old_proposal["opportunity_version_id"]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        new_version = repo.one("opportunity_versions", id=new_proposal["opportunity_version_id"])
        new_snapshot = repo.one("source_snapshots", id=new_version["source_snapshot_id"])
        assert new_snapshot["normalization_revision"] == 2
        assert new_snapshot["metadata"]["normalization_revision"] == "2"
        assert new_snapshot["raw_document_id"] == raw["id"]
        assert new_snapshot["parent_snapshot_id"] == old_snapshot["parent_snapshot_id"]
        assert new_snapshot["raw_content"] == old_snapshot["raw_content"]
        assert new_snapshot["checksum"] == old_snapshot["checksum"]
        assert set(new_version["payload"]["source_hashes"]) == {str(new_snapshot["id"])}
        assert repo.one("source_snapshots", id=old_snapshot["id"]) == old_snapshot
        assert repo.one("raw_source_documents", id=raw["id"]) == raw
        assert repo.one("opportunity_versions", id=old_version["id"]) == old_version
        assert repo.all("source_links", source_snapshot_id=old_snapshot["id"]) == original_links
        assert {
            fact["id"]: fact
            for fact in repo.all("opportunity_facts", source_snapshot_id=old_snapshot["id"])
        } == original_facts
        assert all(
            fact["extractor_version"] == "bdns-1:normalization-2"
            and new_snapshot["raw_content"][fact["span_start"] : fact["span_end"]]
            == fact["statement"]
            for fact in repo.all("opportunity_facts", source_snapshot_id=new_snapshot["id"])
        )

    with pytest.raises(ConflictError, match="Opportunity changed; find fresh stories"):
        create_proposal_workflow(
            identity["tenant_id"], identity["tokens"]["OPERATOR"], old_proposal["id"], uuid4()
        )
    drafted = create_proposal_workflow(
        identity["tenant_id"], identity["tokens"]["OPERATOR"], new_proposal["id"], uuid4()
    )
    assert drafted["state"] == "AWAITING_APPROVAL"
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        copy = repo.one("source_snapshots", id=drafted["source_snapshot_id"])
        assert copy["normalization_revision"] == 2
        assert copy["evidence_input"] == new_snapshot["evidence_input"]
        assert copy["checksum"] == new_snapshot["checksum"]
        assert copy["parent_snapshot_id"] == new_snapshot["id"]
        assert repo.one("qa_reports", id=drafted["qa_report_id"])["status"] == "PASS"
        assert not repo.all("approval_records", workflow_run_id=drafted["id"])

    again = research(identity, document)
    assert all(p["opportunity_version_id"] == new_version["id"] for p in again["proposals"])
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert (
            len(repo.all("source_snapshots", raw_document_id=raw["id"], workflow_run_id=None)) == 3
        )
        assert (
            len(repo.all("opportunity_versions", opportunity_id=old_version["opportunity_id"])) == 2
        )
        assert len(repo.all("raw_source_documents", document_key=document["codigoBDNS"])) == 1


def test_existing_normalization_revision_rejects_different_evidence_without_overwrite(
    organization, monkeypatch
):
    identity = organization[0]
    document = source_document(title="  Programa oficial para empresas y pymes  ")
    first = research(identity, document)
    proposal = next(p for p in first["proposals"] if p["status"] == "VERIFIED")
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])
        snapshot = repo.one("source_snapshots", id=version["source_snapshot_id"])
        facts = repo.all("opportunity_facts", source_snapshot_id=snapshot["id"])

    monkeypatch.setattr(EvidenceBuilder, "add", legacy_add)
    failed = research(identity, document)
    assert failed["cycle"]["state"] == "FAILED"
    assert failed["cycle"]["error_category"] == "NormalizationConflict"
    assert failed["proposals"] == []
    failed_attempts = [
        attempt
        for attempt in failed["attempts"]
        if attempt["result"] and attempt["result"]["status"] == "FAILED"
    ]
    assert len(failed_attempts) == 1
    assert failed_attempts[0]["skill_id"] == "research.discover"
    assert failed_attempts[0]["result"]["error_category"] == "NormalizationConflict"
    assert failed_attempts[0]["result"]["retryable"] is False
    assert failed_attempts[0]["result"]["retry_at"] is None
    assert any(
        run["status"] == "FAILED" and run["error_category"] == "NormalizationConflict"
        for run in failed["ingestions"]
    )

    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert repo.one("source_snapshots", id=snapshot["id"]) == snapshot
        assert repo.all("opportunity_facts", source_snapshot_id=snapshot["id"]) == facts
        assert len(repo.all("opportunity_versions", opportunity_id=version["opportunity_id"])) == 1
        assert len(repo.all("source_links", source_snapshot_id=snapshot["id"])) == 1
        assert not repo.all("workflow_runs")
