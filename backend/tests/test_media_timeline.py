"""Pure timing/layout fixtures; no providers, environment configuration, or database."""

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import ImageFont

from app.media import files, timeline
from app.media_providers.schemas import Alignment


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


FACT = "La ayuda cubre hasta 4.000 euros para pequeñas empresas que cumplan los requisitos."


def script_plan(fact=FACT):
    # Test-only synthetic claim; never a source or publishing approval.
    blocks = [
        {
            "id": "hook",
            "kind": "CREATIVE",
            "role": "HOOK",
            "text": "Revisa los detalles.",
            "fact_ids": [],
        },
        {"id": "body", "kind": "FACT", "role": "BODY", "text": fact, "fact_ids": [str(uuid4())]},
        {
            "id": "takeaway",
            "kind": "CREATIVE",
            "role": "TAKEAWAY",
            "text": "Comprueba si encaja.",
            "fact_ids": [],
        },
        {
            "id": "cta",
            "kind": "CREATIVE",
            "role": "CTA",
            "text": "Consulta la fuente.",
            "fact_ids": [],
        },
        {
            "id": "disclosure",
            "kind": "CREATIVE",
            "role": "DISCLOSURE",
            "text": "Contenido creado por IA.",
            "fact_ids": [],
        },
    ]
    return {
        "schema_version": 2,
        "language": "es-ES",
        "text": "\n".join(block["text"] for block in blocks),
        "disclosure": blocks[-1]["text"],
        "blocks": blocks,
        "shots": [
            {
                "block_id": block["id"],
                "kind": "FACT_CARD" if block["kind"] == "FACT" else "PRESENTER",
                "purpose": "Explain the exact approved block.",
                "overlay_text": block["text"] if block["kind"] == "FACT" else None,
            }
            for block in blocks
        ],
    }


def align(script, durations=None, pause=0.05):
    starts, ends = [], []
    now = 0.0
    for index, block in enumerate(script["blocks"]):
        length = len(block["text"])
        duration = durations[index] if durations else length * 0.06
        for character in range(length):
            starts.append(now + character * duration / length)
            ends.append(now + (character + 1) * duration / length)
        now += duration
        if index + 1 < len(script["blocks"]):
            starts.append(now)
            ends.append(now + pause)
            now += pause
    return Alignment(
        characters=list(script["text"]),
        character_start_times_seconds=starts,
        character_end_times_seconds=ends,
    ), now


@pytest.fixture
def fonts():
    base = Path(__file__).parents[1] / "assets/fonts"
    return base / "Inter-Regular.ttf", base / "Inter-Bold.ttf"


def sidecar(script, alignment, duration, fonts):
    layout, loaded = files._prepare_layout(script, *fonts)
    cues = files._captions(script["text"], alignment, loaded["caption"])
    planned, cards = files._readable_cutaways(script, alignment, duration, loaded["fact"])
    return {
        "schema_version": 3,
        "script": script,
        "text": script["text"],
        "cues": cues,
        "cutaways": cards,
        "layout": layout,
        "timeline": planned,
        "text_layouts": {
            "captions": [
                files._text_plan(cue["text"], "caption", loaded["caption"]) for cue in cues
            ],
            "facts": [files._text_plan(card["text"], "fact", loaded["fact"]) for card in cards],
            "disclosure": files._text_plan(
                script["disclosure"], "disclosure", loaded["disclosure"]
            ),
        },
    }


def test_five_line_fact_uses_full_498_second_speech_interval(fonts):
    script = script_plan()
    alignment, duration = align(script)
    saved = sidecar(script, alignment, duration, fonts)
    card = saved["cutaways"][0]
    assert len(FACT) == 83
    assert len(saved["text_layouts"]["facts"][0]["lines"]) == 5
    assert card["end"] - card["start"] == pytest.approx(4.98)
    assert card["minimum_read_seconds"] == pytest.approx(4.15)
    assert card["text"] == FACT and card["fact_ids"] == script["blocks"][1]["fact_ids"]
    assert saved["timeline"]["findings"] == []
    files._validate_layout(saved, alignment)


def test_short_card_can_use_following_pause_but_never_next_block():
    script = script_plan("Dato breve.")
    alignment, duration = align(script, durations=[1.0, 0.7, 1.0, 1.0, 1.0], pause=0.5)
    result = timeline.build_timeline(script, alignment, duration)
    card, next_shot = result.shots[1:3]
    assert card.end - card.start == 1.0
    assert card.end > card.speech_end and card.end <= next_shot.start
    assert all(0 <= shot.start < shot.end <= duration for shot in result.shots)
    assert all(
        left.end <= right.start for left, right in zip(result.shots, result.shots[1:], strict=False)
    )


def test_fast_fact_requires_revision_instead_of_silent_omission(fonts):
    script = script_plan()
    alignment, duration = align(script, durations=[1.0, 2.0, 1.0, 1.0, 1.0])
    with pytest.raises(files.MediaTimelineError) as error:
        files._readable_cutaways(script, alignment, duration, ImageFont.truetype(str(fonts[1]), 72))
    finding = error.value.findings[0]
    assert finding["code"] == "FACT_CARD_READING_TIME" and finding["block_id"] == "body"
    assert finding["required_seconds"] == 4.15 and finding["available_seconds"] == 2.05
    assert str(error.value) == "MEDIA_TIMELINE_REVISION_REQUIRED"


@pytest.mark.parametrize("fact", ["Dato aprobado. " * 30, "W" * 120])
def test_overflow_card_blocks_before_speech_with_an_explicit_reason(fonts, fact):
    script = script_plan(fact)
    with pytest.raises(files.MediaTimelineError) as error:
        files.preflight_layout(script, *fonts)
    assert error.value.findings[0]["code"] == "FACT_CARD_OVERFLOW"
    assert error.value.findings[0]["block_id"] == "body"


@pytest.mark.parametrize(
    "mutation", ["missing", "duplicate", "unknown", "new_copy", "creative_card"]
)
def test_shot_plan_cannot_silently_lose_or_invent_a_fact_card(mutation):
    script = script_plan()
    if mutation == "missing":
        script["shots"].pop(1)
    elif mutation == "duplicate":
        script["shots"][1] = deepcopy(script["shots"][0])
    elif mutation == "unknown":
        script["shots"][1]["block_id"] = "invented"
    elif mutation == "new_copy":
        script["shots"][1]["overlay_text"] = "Una ayuda garantizada."
    else:
        script["shots"][0]["kind"] = "FACT_CARD"
    with pytest.raises(timeline.TimelineError) as error:
        timeline.script_plan(script)
    assert error.value.findings[0]["code"] in {"INVALID_SHOT_PLAN", "FACT_CARD_PROVENANCE"}


def test_presenter_fact_is_an_explicit_shot_choice_not_an_omission():
    script = script_plan()
    script["shots"][1].update(kind="PRESENTER", overlay_text=None)
    alignment, duration = align(script)
    result = timeline.build_timeline(script, alignment, duration)
    assert not timeline.cutaways(result)
    assert result.shots[1].kind == "PRESENTER" and result.shots[1].fact_ids


@pytest.mark.parametrize("mutation", ["text", "disclosure", "fact_ids", "block_id", "role"])
def test_invalid_block_identity_is_a_revision(mutation):
    script = script_plan()
    if mutation == "text":
        script["text"] += " Added."
    elif mutation == "disclosure":
        script["disclosure"] = "Changed."
    elif mutation == "fact_ids":
        script["blocks"][1]["fact_ids"] = []
    elif mutation == "block_id":
        script["blocks"][1]["id"] = "hook"
    else:
        script["blocks"][-1]["role"] = "BODY"
    with pytest.raises(timeline.TimelineError, match="MEDIA_TIMELINE_REVISION_REQUIRED"):
        timeline.script_plan(script)


@pytest.mark.parametrize("duration", [0, -1, 301, float("nan"), True])
def test_timeline_rejects_invalid_actual_duration(duration):
    script = script_plan()
    alignment, _ = align(script)
    with pytest.raises(timeline.TimelineError) as error:
        timeline.build_timeline(script, alignment, duration)
    assert error.value.findings[0]["code"] == "TIMELINE_DURATION"


def test_alignment_cannot_exceed_audio_or_overlap_blocks():
    script = script_plan()
    alignment, duration = align(script)
    with pytest.raises(timeline.TimelineError) as error:
        timeline.build_timeline(script, alignment, duration - 0.2)
    assert error.value.findings[0]["code"] == "TIMELINE_DURATION"
    index = len(script["blocks"][0]["text"]) - 1
    ends = list(alignment.character_end_times_seconds)
    ends[index] = ends[index + 2]
    # Keep the wire alignment monotonic while allowing overlapping block envelopes.
    ends[index + 1] = ends[index + 2]
    overlapping = alignment.model_copy(update={"character_end_times_seconds": ends})
    with pytest.raises(timeline.TimelineError) as error:
        timeline.build_timeline(script, overlapping, duration)
    assert error.value.findings[0]["code"] == "TIMELINE_OVERLAP"


@pytest.mark.parametrize(
    "mutation",
    ["drop_card", "shorten_card", "fact_ids", "shot_end", "duration", "preset", "findings"],
)
def test_new_sidecar_pins_exact_timeline_and_cannot_relabel_a_failure_as_pass(fonts, mutation):
    script = script_plan()
    alignment, duration = align(script)
    saved = sidecar(script, alignment, duration, fonts)
    if mutation == "drop_card":
        saved["cutaways"] = []
        saved["text_layouts"]["facts"] = []
    elif mutation == "shorten_card":
        saved["cutaways"][0]["end"] -= 1
    elif mutation == "fact_ids":
        saved["cutaways"][0]["fact_ids"] = [str(uuid4())]
    elif mutation == "shot_end":
        saved["timeline"]["shots"][1]["end"] -= 1
    elif mutation == "duration":
        saved["timeline"]["duration_seconds"] = 1.0
    elif mutation == "preset":
        saved["timeline"]["reading_characters_per_second"] = 80
    else:
        saved["timeline"]["findings"] = [{"code": "ignored"}]
    with pytest.raises(files.MediaFileError):
        files._validate_layout(saved, alignment)


def test_legacy_fact_card_timing_does_not_change_under_new_preset(fonts):
    fact_id = str(uuid4())
    disclosure = "Contenido creado por IA."
    legacy = {
        "schema_version": 1,
        "blocks": [{"path": "slides.0.body", "kind": "FACT", "text": FACT, "fact_ids": [fact_id]}],
        "disclosure": disclosure,
        "text": FACT + "\n" + disclosure,
    }
    alignment = Alignment(
        characters=list(legacy["text"]),
        character_start_times_seconds=[index * 0.06 for index in range(len(legacy["text"]))],
        character_end_times_seconds=[(index + 1) * 0.06 for index in range(len(legacy["text"]))],
    )
    historical = files._cutaways(legacy, alignment, ImageFont.truetype(str(fonts[1]), 72))
    assert historical[0]["end"] == 2.0 and historical[0]["template_version"] == "fact-card-v1"
    new_timeline, new_cards = files._readable_cutaways(
        legacy, alignment, len(legacy["text"]) * 0.06, ImageFont.truetype(str(fonts[1]), 72)
    )
    assert new_cards[0]["end"] == pytest.approx(4.98)
    assert new_timeline["version"] == "speech-readable-v1"


@pytest.mark.parametrize("mode", ["valid", "fast", "wrong_text", "receipt_duration"])
def test_actual_speech_preflight_checks_pinned_inputs_and_measured_timing(fonts, monkeypatch, mode):
    script = script_plan()
    durations = [1.0, 2.0, 1.0, 1.0, 1.0] if mode == "fast" else None
    alignment, duration = align(script, durations=durations)
    if mode == "wrong_text":
        changed = list(alignment.characters)
        changed[0] = "X"
        alignment = alignment.model_copy(update={"characters": changed})
    payloads = {
        "speech.mp3": b"synthetic-audio",
        "alignment.json": alignment.model_dump_json().encode(),
    }
    speech = {
        "audio_sha256": files._hash(payloads["speech.mp3"]),
        "alignment_sha256": files._hash(payloads["alignment.json"]),
        "duration_seconds": duration + (1 if mode == "receipt_duration" else 0),
    }
    reads = []

    def load(directory, name, expected_hash, limit):
        assert files._hash(payloads[name]) == expected_hash
        assert len(payloads[name]) <= limit
        reads.append(name)
        return payloads[name]

    monkeypatch.setattr(files, "load_blob", load)
    monkeypatch.setattr(files, "_file", lambda directory, name: directory / name)
    monkeypatch.setattr(files, "_probe", lambda path, kind: (duration, {}))
    if mode == "valid":
        result = files.preflight_speech_layout(Path("test-only"), script, speech, *fonts)
        assert result["duration_seconds"] == duration
        assert result["shots"][1]["end"] - result["shots"][1]["start"] == pytest.approx(4.98)
    else:
        with pytest.raises(files.MediaFileError) as error:
            files.preflight_speech_layout(Path("test-only"), script, speech, *fonts)
        if mode == "receipt_duration":
            assert str(error.value) == "MEDIA_INTEGRITY_FAILED"
        else:
            assert isinstance(error.value, files.MediaTimelineError)
            expected = "FACT_CARD_READING_TIME" if mode == "fast" else "TIMELINE_ALIGNMENT_MISMATCH"
            assert error.value.findings[0]["code"] == expected
    assert reads == ["speech.mp3", "alignment.json"]


def test_unsupported_planned_fact_is_an_explicit_revision(fonts):
    script = script_plan("Dato aprobado\U0010ffff")
    with pytest.raises(files.MediaTimelineError) as error:
        files.preflight_layout(script, *fonts)
    assert error.value.findings[0]["code"] == "FACT_CARD_UNSUPPORTED_TEXT"
