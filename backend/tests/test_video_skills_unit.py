"""Pure authored-shot/layout checks; no database, model, speech, or presenter calls."""

import json
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.media.files import MediaFileError
from app.models.schemas import Fact, ResearchPack
from app.video import skills
from app.video.schemas import VideoBrief, VideoScriptProposal


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


@pytest.fixture
def fonts():
    base = Path(__file__).parents[1] / "assets/fonts"
    return base / "Inter-Regular.ttf", base / "Inter-Bold.ttf"


def proposal(
    statement="La ayuda cubre hasta 4.000 euros para pequeñas empresas que cumplan los requisitos.",
):
    # Synthetic local evidence is never publishing approval.
    fact = Fact(
        id=uuid4(),
        source_snapshot_id=uuid4(),
        start=0,
        end=len(statement),
        statement=statement,
        verification_status="VERIFIED",
        confidence=1.0,
        fact_type="GENERAL",
    )
    brief = VideoBrief(
        audience="Small businesses",
        objective="Understand the source conditions",
        angle="",
        language="es-ES",
        target_duration_seconds=30,
        disclosure="Contenido creado por IA.",
        uncertainty=[],
    )
    return skills.write_mock(brief, ResearchPack(facts=[fact], verification_status="VERIFIED"))


def presenter_revision(script):
    value = script.model_dump(mode="json")
    value["shots"][1].update(
        kind="PRESENTER",
        purpose="Present the full conditions without an unreadable card.",
        overlay_text=None,
    )
    return VideoScriptProposal.model_validate_json(json.dumps(value), strict=True)


def test_mock_authors_its_fact_card_explicitly_before_direction():
    script = proposal()
    assert script.shots[1].kind == "FACT_CARD"
    assert script.shots[1].overlay_text == script.blocks[1].text
    assert skills.direct(script).model_dump_json() == script.model_dump_json()


@pytest.mark.parametrize("language", ["es-ES", "en-US"])
def test_trial_template_fits_one_complete_short_fact_and_disclosure(language):
    statement = (
        "Abierto de lunes a viernes." if language == "es-ES" else "Open Monday through Friday."
    )
    fact = Fact(
        id=uuid4(),
        source_snapshot_id=uuid4(),
        start=0,
        end=len(statement),
        statement=statement,
        verification_status="VERIFIED",
        confidence=1.0,
        fact_type="GENERAL",
    )
    brief = VideoBrief(
        audience="Visitors",
        objective="Check hours",
        angle="",
        language=language,
        target_duration_seconds=15,
        disclosure="Contenido creado por IA." if language == "es-ES" else "AI-created content.",
        uncertainty=[],
    )
    script = skills.write_mock(
        brief, ResearchPack(facts=[fact], verification_status="VERIFIED"), 150
    )
    assert len(script.text) <= 150
    assert [block.role for block in script.blocks] == [
        "HOOK",
        "BODY",
        "TAKEAWAY",
        "CTA",
        "DISCLOSURE",
    ]
    assert script.blocks[1].text == statement and script.blocks[1].fact_ids == [fact.id]
    assert script.blocks[-1].text == brief.disclosure


def test_trial_template_never_truncates_a_fact_that_cannot_fit():
    statement = "La ayuda exige cumplir todas las condiciones publicadas. " * 6
    statement = statement.strip()
    fact = Fact(
        id=uuid4(),
        source_snapshot_id=uuid4(),
        start=0,
        end=len(statement),
        statement=statement,
        verification_status="VERIFIED",
        confidence=1.0,
        fact_type="GENERAL",
    )
    brief = VideoBrief(
        audience="Teams",
        objective="Check conditions",
        angle="",
        language="es-ES",
        target_duration_seconds=15,
        disclosure="Contenido creado por IA.",
        uncertainty=[],
    )
    script = skills.write_mock(
        brief, ResearchPack(facts=[fact], verification_status="VERIFIED"), 150
    )
    assert len(script.text) > 150
    assert script.blocks[1].text == statement
    assert script.shots[1].overlay_text == statement


def test_director_preserves_exact_presenter_choice_purpose_and_evidence():
    script = presenter_revision(proposal())
    original = script.model_dump_json()
    directed = skills.direct(script)
    assert directed is not script
    assert directed.model_dump_json() == original == script.model_dump_json()
    assert directed.shots[1].kind == "PRESENTER" and directed.shots[1].overlay_text is None
    assert directed.blocks[1].text == script.blocks[1].text
    assert directed.blocks[1].fact_ids == script.blocks[1].fact_ids


@pytest.mark.parametrize("change", ["shortened", "missing", "reordered", "creative_card"])
def test_director_revalidates_typed_copies_without_repairing_invalid_shots(change):
    script = proposal()
    if change == "shortened":
        script.shots[1] = script.shots[1].model_copy(update={"overlay_text": "Partial claim."})
    elif change == "missing":
        script.shots.pop()
    elif change == "reordered":
        script.shots.reverse()
    else:
        script.shots[0] = script.shots[0].model_copy(update={"kind": "FACT_CARD"})
    with pytest.raises(ValidationError):
        skills.direct(script)


def test_readable_static_layout_does_not_claim_actual_timing_has_passed(fonts):
    assert skills.layout_findings(proposal(), *fonts) == []


def test_explicit_presenter_revision_resolves_card_overflow_without_changing_copy(fonts):
    script = proposal(("Detalle oficial con todas sus condiciones. " * 20).strip())
    finding = skills.layout_findings(script, *fonts)[0]
    assert finding.code == "FACT_CARD_OVERFLOW" and finding.field == "fact_1"
    revised = presenter_revision(script)
    assert skills.layout_findings(skills.direct(revised), *fonts) == []
    assert revised.text == script.text and revised.blocks == script.blocks


@pytest.mark.parametrize(
    "statement,kind,expected",
    [
        ("Dato oficial\U0010ffff", "FACT_CARD", "FACT_CARD_UNSUPPORTED_TEXT"),
        ("W" * 120, "FACT_CARD", "FACT_CARD_OVERFLOW"),
        ("W" * 120, "PRESENTER", "CAPTION_TOO_WIDE"),
    ],
)
def test_layout_findings_report_explicit_failure_without_silently_omitting_text(
    fonts, statement, kind, expected
):
    script = proposal(statement)
    if kind == "PRESENTER":
        script = presenter_revision(script)
    assert skills.layout_findings(script, *fonts)[0].code == expected


def test_missing_font_is_a_configuration_error_not_a_layout_pass(fonts):
    with pytest.raises(MediaFileError):
        skills.layout_findings(proposal(), fonts[0].with_name("test-missing-font.ttf"), fonts[1])
