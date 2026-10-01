"""Local controlled transports prove ranking never substitutes for evidence or QA."""

from uuid import UUID, uuid4, uuid5

import pytest
import test_organization as organization_helpers
from pydantic import ValidationError
from test_story_coordinator import generate, source_document, transport_factory

from app.db.repository import transaction
from app.intelligence.schemas import EditorialDecision, RelevanceScore, ScoreWeights
from app.organization import service
from app.organization.schemas import EditorialProfile, SaveProfile, StoryResearchRequest
from app.organization.service import (
    create_cycle,
    create_proposal_workflow,
    editorial_rank,
    save_profile,
)

organization = organization_helpers.organization


def configure_audiences(identity, *codes):
    ids = [uuid5(UUID(identity["tenant_id"]), "audience:" + code) for code in codes]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        save_profile(
            repo,
            UUID(identity["influencer_id"]),
            SaveProfile(
                expected_version=0,
                profile=EditorialProfile(
                    category_ids=["business"], geography=["ES"], audience_segment_ids=ids
                ),
            ),
        )
    return ids


@pytest.mark.parametrize(
    "title,tied",
    [("Programa de comercio", False), ("Programa para empresas y comercio", True)],
)
def test_qualified_audience_is_not_hidden_by_higher_or_equal_unknown_score(
    organization, monkeypatch, title, tied
):
    identity = organization[0]
    retail, generic = configure_audiences(identity, "PREMIUM_RETAIL", "GENERIC_SMB")
    doc = source_document(title=title)
    doc["sectores"] = [{"codigo": "G", "descripcion": "Comercio"}]
    original = service.evaluate
    assessed = {}

    def blocked_first(*args):
        evaluations = original(*args)
        assessed.update({item["audience_segment"]["id"]: item for item in evaluations})
        return sorted(evaluations, key=lambda item: item["audience_segment"]["id"] != retail)

    monkeypatch.setattr(service, "evaluate", blocked_first)
    output = generate(identity, factory=transport_factory(identity, [doc]))
    assert assessed[retail]["score"]["payload"]["eligibility"] == "UNKNOWN"
    assert assessed[retail]["decision"]["decision"] == "HUMAN_REVIEW"
    assert assessed[generic]["score"]["payload"]["eligibility"] == "POTENTIALLY_ELIGIBLE"
    assert assessed[generic]["decision"]["decision"] == "CREATE_CONTENT"
    retail_score = assessed[retail]["score"]["payload"]["final_score"]
    generic_score = assessed[generic]["score"]["payload"]["final_score"]
    assert retail_score == generic_score if tied else retail_score > generic_score
    assert output.status == "READY_FOR_REVIEW", output.model_dump(mode="json")
    assert output.workflow.state == "AWAITING_APPROVAL"
    selected = next(
        item for item in output.cycle.proposals if item["id"] == output.selected_proposal_id
    )
    assert selected["audience_segment_id"] == generic
    assert selected["editorial_decision_id"] == assessed[generic]["decision"]["id"]
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        binding = repo.one("workflow_opportunities", workflow_run_id=output.workflow.id)
        assert binding["audience_segment_id"] == generic
        assert binding["editorial_decision_id"] == selected["editorial_decision_id"]
        assert binding["opportunity_version_id"] == selected["opportunity_version_id"]
        assert repo.one("qa_reports", id=output.workflow.qa_report_id)["status"] == "PASS"
        assert not repo.all("approval_records", workflow_run_id=output.workflow.id)


def test_no_qualified_audience_preserves_blocked_fallback(organization):
    identity = organization[0]
    configure_audiences(identity, "GENERIC_SMB", "PREMIUM_RETAIL")
    doc = source_document(title="Programa para empresas y comercio")
    doc["tiposBeneficiarios"] = [{"descripcion": "Applicant type not established"}]
    output = generate(identity, factory=transport_factory(identity, [doc]))
    assert output.status == "NEEDS_INPUT"
    assert output.workflow is None and output.selected_proposal_id is None
    assert len(output.cycle.proposals) == 1
    assert output.cycle.proposals[0]["status"] == "BLOCKED"
    assert output.blockers[0].code == "EVIDENCE_VALIDATION_BLOCKED"
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        assert not repo.all("workflow_runs")
        assert not repo.all("approval_records")


def test_blocked_opportunities_do_not_crowd_out_qualified_story_limit(organization):
    identity = organization[0]
    audience = configure_audiences(identity, "PREMIUM_RETAIL")[0]
    qualified = source_document(title="Apoyo local")
    qualified["sectores"] = [{"codigo": "47", "descripcion": "Actividad registrada"}]
    blocked = [source_document(title="Programa de comercio") for _ in range(2)]
    for doc in blocked:
        doc["sectores"] = [{"codigo": "G", "descripcion": "Actividad registrada"}]
    request = StoryResearchRequest(
        influencer_id=UUID(identity["influencer_id"]),
        idempotency_key=uuid4().hex,
        max_stories=1,
    )
    detail = create_cycle(
        UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"], request, uuid4()
    )
    output = transport_factory(identity, [*blocked, qualified])().execute(detail["cycle"]["id"])
    assert len(output["proposals"]) == 1
    selected = output["proposals"][0]
    assert selected["status"] == "VERIFIED"
    assert selected["audience_segment_id"] == audience
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        version = repo.one("opportunity_versions", id=selected["opportunity_version_id"])
        opportunity = repo.one("opportunities", id=version["opportunity_id"])
        assert opportunity["canonical_external_id"] == "ES:BDNS:" + qualified["codigoBDNS"]
        assessments = repo.all(
            "relevance_scores",
            mission_id=UUID(identity["mission_id"]),
            audience_segment_id=audience,
        )
        qualified_score = next(
            item["payload"]["final_score"]
            for item in assessments
            if item["opportunity_version_id"] == version["id"]
        )
        assert all(
            item["payload"]["final_score"] > qualified_score
            for item in assessments
            if item["opportunity_version_id"] != version["id"]
        )
    run = create_proposal_workflow(
        identity["tenant_id"], identity["tokens"]["OPERATOR"], selected["id"], uuid4()
    )
    assert run["state"] == "AWAITING_APPROVAL"


def evaluation(audience_id, version_id, score=60.0):
    return {
        "audience_segment": {"id": audience_id},
        "score": {
            "opportunity_version_id": version_id,
            "payload": RelevanceScore(
                eligibility="POTENTIALLY_ELIGIBLE",
                components={},
                weights=ScoreWeights(),
                final_score=score,
                reasons=[],
            ).model_dump(mode="json"),
        },
        "decision": {
            "payload": EditorialDecision(
                decision="CREATE_CONTENT",
                reasons=[],
                recommended_angle="Review the source",
                mission_objective="Explain verified programmes",
                content_mix={"useful_opportunity": 1.0},
            ).model_dump(mode="json")
        },
    }


def test_equal_qualified_scores_have_stable_audience_and_opportunity_order():
    low, high = UUID(int=1), UUID(int=2)
    first = evaluation(low, low)
    second = evaluation(low, high)
    third = evaluation(high, low)
    assert sorted([third, second, first], key=editorial_rank) == [first, second, third]
    assert sorted([second, first, third], key=editorial_rank) == [first, second, third]


@pytest.mark.parametrize("payload", ["score", "decision"])
def test_selection_rejects_invalid_typed_assessment(payload):
    item = evaluation(uuid4(), uuid4())
    item[payload]["payload"]["invented_field"] = "Must fail closed"
    with pytest.raises(ValidationError):
        editorial_rank(item)
