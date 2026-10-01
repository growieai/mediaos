import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.intelligence.connectors import BDNSConnector, EvidenceBuilder
from app.intelligence.editorial import workflow_evidence
from app.intelligence.http import FetchResult
from app.intelligence.schemas import DocumentRef
from app.models.schemas import SourceInput
from app.services.workflows import ConflictError


def source_input(text, facts):
    return SourceInput.model_validate_json(
        json.dumps(
            {
                "source_type": "OFFICIAL",
                "origin": "https://www.infosubvenciones.es/bdnstrans/api/convocatorias?numConv=929780",
                "title": "Recorded official-source whitespace regression",
                "publisher": "BDNS",
                "raw_content": text,
                "captured_at": datetime.now(UTC).isoformat(),
                "is_fixture": True,
                "evidence": [
                    {"start": f.start, "end": f.end, "statement": f.statement} for f in facts
                ],
            }
        ),
        strict=True,
    )


@pytest.mark.parametrize(
    "value",
    [
        "  Official statement.  ",
        "  \tOfficial\tstatement.\t  ",
        "  \u00a0Official statement.\u00a0  ",
    ],
)
def test_evidence_builder_preserves_source_whitespace_with_exact_publishable_span(value):
    builder = EvidenceBuilder()
    builder.add("title", value, "/descripcion")
    builder.add("closing_date", "2027-02-12", "/fechaFinSolicitud", "Deadline: ")

    assert builder.text == value + "\nDeadline: 2027-02-12\n"
    assert builder.facts[0].value == value
    assert builder.facts[0].statement == value.strip(" ")
    assert builder.facts[0].start == len(value) - len(value.lstrip(" "))
    assert builder.facts[0].end == len(value.rstrip(" "))
    assert all(builder.text[f.start : f.end] == f.statement for f in builder.facts)
    assert source_input(builder.text, builder.facts).raw_content == builder.text


def test_bdns_official_whitespace_survives_normalization_and_strict_workflow_source():
    document = json.loads(
        (Path(__file__).parent / "fixtures/official/bdns-929780.json").read_text(encoding="utf8")
    )
    # Official APIs may preserve spaces in titles and multiline deadline rules.
    document["descripcion"] = "  " + document["descripcion"] + "  "
    document["textFin"] = "  Hasta el 12 de febrero.\nPresentar solicitud electrónica.  "
    body = json.dumps(document, ensure_ascii=False)
    url = "https://www.infosubvenciones.es/bdnstrans/api/convocatorias?numConv=929780"
    fetched = FetchResult(
        url=url,
        body=body,
        media_type="application/json",
        captured_at=datetime.now(UTC),
        checksum=hashlib.sha256(body.encode()).hexdigest(),
        is_fixture=True,
    )
    normalized = BDNSConnector().normalize(fetched, DocumentRef(external_id="929780", url=url))

    assert normalized.source_text.startswith(document["descripcion"] + "\n")
    assert "Regla de cierre publicada: " + document["textFin"] + "\n" in normalized.source_text
    source = source_input(normalized.source_text, normalized.fields)
    assert source.raw_content == normalized.source_text
    assert source.is_fixture is True
    assert all(source.raw_content[f.start : f.end] == f.statement for f in source.evidence)


def test_whitespace_only_value_does_not_create_a_factual_claim():
    builder = EvidenceBuilder()
    builder.add("title", " \t\u00a0 ", "/descripcion")
    builder.add("closing_date", "2027-02-12", "/fechaFinSolicitud")

    assert builder.text == " \t\u00a0 \n2027-02-12\n"
    assert [fact.field for fact in builder.facts] == ["closing_date"]
    assert source_input(builder.text, builder.facts).raw_content == builder.text


def test_wrong_statement_still_fails_strict_workflow_source():
    builder = EvidenceBuilder()
    builder.add("title", "  Official statement.  ", "/descripcion")
    builder.facts[0] = builder.facts[0].model_copy(update={"statement": "Unsupported promise."})
    with pytest.raises(ValueError, match="statement must exactly match"):
        source_input(builder.text, builder.facts)


def test_legacy_snapshot_is_not_silently_rewritten_at_workflow_handoff():
    raw = "  Official statement.  \n"
    evidence = [{"start": 0, "end": len(raw) - 1, "statement": raw[:-1]}]
    source = {"raw_content": raw, "evidence_input": evidence}
    original = json.dumps(source, sort_keys=True)

    with pytest.raises(ConflictError, match="normalization is outdated; run fresh research"):
        workflow_evidence(source)
    assert json.dumps(source, sort_keys=True) == original


@pytest.mark.parametrize(
    "fact",
    [
        {"start": 0, "end": 19, "statement": "Unsupported promise"},
        {"start": True, "end": 19, "statement": "Official statement."},
        {"start": -1, "end": 19, "statement": "Official statement."},
        {"start": 0, "end": 999, "statement": "Official statement."},
        {"start": 0, "end": 0, "statement": ""},
    ],
)
def test_malformed_evidence_still_fails_closed_before_workflow_creation(fact):
    with pytest.raises(ConflictError, match="evidence could not be validated"):
        workflow_evidence({"raw_content": "Official statement.", "evidence_input": [fact]})
