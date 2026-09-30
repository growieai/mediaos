"""Versioned, deterministic shot timing from exact narration character alignment.

The reading rule is an editorial preset, not a perceptual quality certification.
Older captions sidecars must keep their original timeline validator.
"""

import math
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.media_providers.schemas import Alignment

TIMELINE_VERSION: Final = "speech-readable-v1"
READING_CHARACTERS_PER_SECOND: Final = 20
MINIMUM_CARD_SECONDS: Final = 1.0


class TimelineModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Block(TimelineModel):
    block_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    kind: Literal["FACT", "CREATIVE"]
    text: str = Field(min_length=1, max_length=5000)
    fact_ids: list[str] = Field(max_length=100)
    role: Literal["HOOK", "BODY", "TAKEAWAY", "CTA", "DISCLOSURE"]


class Shot(TimelineModel):
    block_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    kind: Literal["PRESENTER", "FACT_CARD"]
    purpose: str = Field(min_length=1, max_length=500)
    overlay_text: str | None = Field(default=None, max_length=5000)


class TimedShot(TimelineModel):
    block_id: str
    kind: Literal["PRESENTER", "FACT_CARD"]
    purpose: str
    start: float = Field(ge=0, le=300)
    end: float = Field(gt=0, le=300)
    speech_end: float = Field(ge=0, le=300)
    overlay_text: str | None
    fact_ids: list[str]
    minimum_read_seconds: float = Field(ge=0, le=300)


class Timeline(TimelineModel):
    schema_version: Literal[1] = 1
    version: Literal["speech-readable-v1"] = TIMELINE_VERSION
    duration_seconds: float = Field(gt=0, le=300)
    reading_characters_per_second: Literal[20] = READING_CHARACTERS_PER_SECOND
    minimum_card_seconds: float = Field(default=MINIMUM_CARD_SECONDS, ge=1, le=1)
    gap_kind: Literal["PRESENTER"] = "PRESENTER"
    shots: list[TimedShot] = Field(min_length=1, max_length=21)
    findings: list[dict] = Field(default_factory=list, max_length=0)


MESSAGES = {
    "INVALID_SCRIPT": "The narration blocks must match the complete approved script and disclosure.",
    "INVALID_SHOT_PLAN": "Each narration block needs one valid, purposeful shot.",
    "FACT_CARD_PROVENANCE": "A fact card must show the exact fact block and preserve its evidence IDs.",
    "TIMELINE_ALIGNMENT_MISMATCH": "Narration timing must match every approved character.",
    "TIMELINE_DURATION": "Every shot must fit inside the measured speech duration.",
    "TIMELINE_OVERLAP": "Narration blocks must have ordered, non-overlapping timing.",
    "FACT_CARD_READING_TIME": "The fact card needs more reading time; revise the script or delivery pace.",
    "FACT_CARD_OVERFLOW": "The planned fact card does not fit; revise the approved card text or shot plan.",
    "FACT_CARD_UNSUPPORTED_TEXT": "The planned fact card contains unsupported text; revise it before generation.",
}


class TimelineError(ValueError):
    def __init__(self, code: str, block_id: str | None = None, **timing: float):
        self.findings = [{"code": code, "message": MESSAGES[code], "block_id": block_id, **timing}]
        super().__init__("MEDIA_TIMELINE_REVISION_REQUIRED")


def script_plan(script: dict) -> tuple[list[Block], list[Shot]]:
    """Normalize legacy excerpts or a v2 authored plan without inventing factual copy."""
    try:
        version = script.get("schema_version", 1)
        if type(version) is not int or version not in (1, 2):
            raise ValueError()
        raw_blocks = script["blocks"]
        if not isinstance(raw_blocks, list) or not 1 <= len(raw_blocks) <= (
            10 if version == 1 else 20
        ):
            raise ValueError()
        blocks = []
        for raw in raw_blocks:
            block = Block(
                block_id=raw["path"] if version == 1 else raw["id"],
                kind=raw["kind"],
                text=raw["text"],
                fact_ids=raw["fact_ids"],
                role="BODY" if version == 1 else raw["role"],
            )
            if not block.text.strip():
                raise ValueError()
            if len(set(block.fact_ids)) != len(block.fact_ids) or any(
                str(UUID(value)) != value for value in block.fact_ids
            ):
                raise ValueError()
            if (block.kind == "FACT") != bool(block.fact_ids):
                raise ValueError()
            blocks.append(block)
        if version == 1:
            blocks.append(
                Block(
                    block_id="disclosure",
                    kind="CREATIVE",
                    text=script["disclosure"],
                    fact_ids=[],
                    role="DISCLOSURE",
                )
            )
        if (
            len({block.block_id for block in blocks}) != len(blocks)
            or "\n".join(block.text for block in blocks) != script["text"]
            or len(script["text"]) > 5000
            or [block.role for block in blocks].count("DISCLOSURE") != 1
            or blocks[-1].role != "DISCLOSURE"
            or blocks[-1].kind != "CREATIVE"
            or blocks[-1].text != script["disclosure"]
        ):
            raise ValueError()
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TimelineError("INVALID_SCRIPT") from None

    try:
        if version == 1:
            shots = [
                Shot(
                    block_id=block.block_id,
                    kind="FACT_CARD" if block.kind == "FACT" else "PRESENTER",
                    purpose="Show the approved fact."
                    if block.kind == "FACT"
                    else "Present the approved narration.",
                    overlay_text=block.text if block.kind == "FACT" else None,
                )
                for block in blocks
            ]
        else:
            shots = [Shot.model_validate(raw) for raw in script["shots"]]
        if len(shots) != len(blocks) or {shot.block_id for shot in shots} != {
            block.block_id for block in blocks
        }:
            raise ValueError()
        shots_by_id = {shot.block_id: shot for shot in shots}
        shots = [shots_by_id[block.block_id] for block in blocks]
        for block, shot in zip(blocks, shots, strict=True):
            if not shot.purpose.strip():
                raise ValueError()
            if shot.kind == "FACT_CARD":
                if block.kind != "FACT" or shot.overlay_text not in (None, block.text):
                    raise TimelineError("FACT_CARD_PROVENANCE", block.block_id)
            elif shot.overlay_text is not None:
                raise ValueError()
    except TimelineError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError):
        raise TimelineError("INVALID_SHOT_PLAN") from None
    return blocks, shots


def build_timeline(script: dict, alignment: Alignment, duration: float) -> Timeline:
    blocks, shots = script_plan(script)
    if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 < duration <= 300:
        raise TimelineError("TIMELINE_DURATION")
    if "".join(alignment.characters) != script["text"]:
        raise TimelineError("TIMELINE_ALIGNMENT_MISMATCH")
    intervals: list[tuple[float, float]] = []
    offset = 0
    for block in blocks:
        start = alignment.character_start_times_seconds[offset]
        end = alignment.character_end_times_seconds[offset + len(block.text) - 1]
        if not 0 <= start < end <= duration:
            raise TimelineError("TIMELINE_DURATION", block.block_id)
        if intervals and start < intervals[-1][1]:
            raise TimelineError("TIMELINE_OVERLAP", block.block_id)
        intervals.append((start, end))
        offset += len(block.text) + 1

    timed = []
    for index, (block, shot, interval) in enumerate(zip(blocks, shots, intervals, strict=True)):
        start, speech_end = interval
        end, minimum_read = speech_end, 0.0
        if shot.kind == "FACT_CARD":
            minimum_read = max(
                MINIMUM_CARD_SECONDS,
                len(" ".join(block.text.split())) / READING_CHARACTERS_PER_SECOND,
            )
            end = max(speech_end, start + minimum_read)
            available_end = intervals[index + 1][0] if index + 1 < len(intervals) else duration
            if end > available_end + 1e-9:
                raise TimelineError(
                    "FACT_CARD_READING_TIME",
                    block.block_id,
                    required_seconds=round(minimum_read, 6),
                    available_seconds=round(available_end - start, 6),
                )
            end = min(end, available_end)
        timed.append(
            TimedShot(
                block_id=block.block_id,
                kind=shot.kind,
                purpose=shot.purpose,
                start=float(start),
                end=float(end),
                speech_end=float(speech_end),
                overlay_text=block.text if shot.kind == "FACT_CARD" else None,
                fact_ids=block.fact_ids,
                minimum_read_seconds=minimum_read,
            )
        )
    return Timeline(duration_seconds=float(duration), shots=timed)


def cutaways(timeline: Timeline) -> list[dict]:
    return [
        {
            "template_version": "fact-card-v2",
            "block_id": shot.block_id,
            "text": shot.overlay_text,
            "fact_ids": shot.fact_ids,
            "start": shot.start,
            "end": shot.end,
            "minimum_read_seconds": shot.minimum_read_seconds,
        }
        for shot in timeline.shots
        if shot.kind == "FACT_CARD"
    ]


def validate_timeline(value: dict, script: dict, alignment: Alignment) -> Timeline:
    try:
        if not isinstance(value, dict) or type(value.get("schema_version")) is not int:
            raise ValueError()
        parsed = Timeline.model_validate(value)
        expected = build_timeline(script, alignment, parsed.duration_seconds)
        if parsed.model_dump() != expected.model_dump():
            raise ValueError()
        return parsed
    except (ValidationError, TypeError, ValueError, KeyError):
        raise TimelineError("TIMELINE_ALIGNMENT_MISMATCH") from None
