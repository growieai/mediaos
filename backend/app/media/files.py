"""Private bounded media files; no database or provider credentials enter composition."""

import hashlib
import io
import ipaddress
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import threading
import time
import unicodedata
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from PIL import Image, ImageDraw, ImageFont

from app.media import timeline as speech_timeline
from app.media_providers.schemas import Alignment, SpeechResult, https_url

LIMIT = 200_000_000
# Full decoding stays bounded even if a malformed file understates its duration.
SPEECH_PCM_LIMIT = 301 * 48000 * 2 * 4
SPEECH_DECODE_TIMEOUT = 30
NAMES = {
    "speech.mp3",
    "alignment.json",
    "source.mp4",
    "video.mp4",
    "captions.json",
    "compose.json",
    "keyframe.bin",
    "cutaway_0.mp4",
    "cutaway_1.mp4",
}
FINAL_CONTRACT = dict(
    schema_version=1,
    width=1080,
    height=1920,
    fps=24,
    audio_present=True,
    video_codec="h264",
    audio_codec="aac",
    sample_rate=48000,
    disclosure_burned_in=True,
)
# Immutable editorial preset, matching the versioned vertical platform recommendations.
# Changing these coordinates requires a new layout version, never rewriting old receipts.
LAYOUT_VERSION = "vertical-safe-v2"
SAFE_BOUNDS = (72, 180, 900, 1560)
TEXT_BOXES = {
    "caption": (72, 1212, 900, 1416),
    "disclosure": (72, 1440, 900, 1560),
    "fact": (72, 380, 900, 1120),
}
TEXT_PADDING = 24
TEXT_WIDTH = SAFE_BOUNDS[2] - SAFE_BOUNDS[0] - 2 * TEXT_PADDING


class MediaFileError(ValueError):
    """Safe fixed-category errors; never includes URLs, credentials or process stderr."""


class MediaTimelineError(MediaFileError):
    """A bounded editorial revision finding, safe to expose before paid generation."""

    def __init__(self, error: speech_timeline.TimelineError):
        self.findings = error.findings
        super().__init__("MEDIA_TIMELINE_REVISION_REQUIRED")


class MediaRetrievalError(MediaFileError):
    """A safe GET may be retried later without repeating provider generation."""

    def __init__(self, retry_after_seconds: int | None = None):
        self.retry_after_seconds = retry_after_seconds
        super().__init__("MEDIA_RETRIEVAL_UNAVAILABLE")


def _check(path: Path) -> Path:
    absolute = path.absolute()
    if any(p.is_symlink() or p.is_junction() for p in (absolute, *absolute.parents)):
        raise MediaFileError("UNSAFE_MEDIA_PATH")
    return absolute.resolve()


def media_directory(base: Path, tenant: UUID, run: UUID) -> Path:
    root = _check(base)
    path = _check(root / str(UUID(str(tenant))) / str(UUID(str(run))))
    if not path.is_relative_to(root):
        raise MediaFileError("UNSAFE_MEDIA_PATH")
    path.mkdir(parents=True, exist_ok=True)
    return _check(path)


def _file(directory: Path, name: str) -> Path:
    if name not in NAMES:
        raise MediaFileError("UNSAFE_MEDIA_PATH")
    return _check(_check(directory) / name)


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def load_blob(directory: Path, filename: str, digest: str, maxbytes: int) -> bytes:
    try:
        if not 0 < maxbytes <= LIMIT:
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        path = _file(directory, filename)
        if not path.is_file() or path.stat().st_size > maxbytes:
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        with path.open("rb") as stream:
            data = stream.read(maxbytes + 1)
        if len(data) > maxbytes or _hash(data) != digest:
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        return data
    except OSError:
        raise MediaFileError("MEDIA_INTEGRITY_FAILED") from None


def _write(directory: Path, name: str, data: bytes) -> None:
    path = _file(directory, name)
    if path.exists():
        load_blob(directory, name, _hash(data), len(data))
        return
    temporary = path.with_name(f"{uuid4()}.partial")
    try:
        with temporary.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, path)  # Atomic create; never replaces a different committed file.
        except FileExistsError:
            load_blob(directory, name, _hash(data), len(data))
    finally:
        temporary.unlink(missing_ok=True)


def _tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise MediaFileError("FFMPEG_REQUIRED")
    return path


def _probe(path: Path, kind: str) -> tuple[float, dict]:
    try:
        result = subprocess.run(
            [
                _tool("ffprobe"),
                *"-v error -protocol_whitelist file,pipe -show_streams -show_format -of json -f".split(),
                "mp3" if kind == "speech" else "mov",
                str(_check(path)),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        if len(result.stdout) > 100_000:
            raise ValueError()
        metadata = json.loads(result.stdout)
        duration = float(metadata["format"]["duration"])
        if not math.isfinite(duration) or not 0 < duration <= 300:
            raise ValueError()
        streams = metadata["streams"]
        video = [s for s in streams if s["codec_type"] == "video"]
        audio = [s for s in streams if s["codec_type"] == "audio"]
        if kind == "speech":
            if (
                len(streams) != 1
                or len(audio) != 1
                or audio[0]["codec_name"] != "mp3"
                or not 16000 <= int(audio[0]["sample_rate"]) <= 48000
                or audio[0]["channels"] not in (1, 2)
            ):
                raise ValueError()
        else:
            if (
                len(video) != 1
                or len(audio) > 1
                or len(streams) != 1 + len(audio)
                or (video[0]["width"], video[0]["height"]) != (1080, 1920)
            ):
                raise ValueError()
            if (
                any(s.get("rotation", 0) != 0 for s in video[0].get("side_data_list", []))
                or video[0].get("tags", {}).get("rotate", "0") != "0"
            ):
                raise ValueError()
            if kind == "final" and (
                video[0]["codec_name"] != "h264"
                or video[0]["pix_fmt"] != "yuv420p"
                or Fraction(video[0]["avg_frame_rate"]) != 24
                or len(audio) != 1
                or audio[0]["codec_name"] != "aac"
                or int(audio[0]["sample_rate"]) != 48000
            ):
                raise ValueError()
        return duration, metadata
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        raise MediaFileError("INVALID_MEDIA") from None


def store_speech(
    directory: Path, result: SpeechResult, narration: str, model: str = "eleven_multilingual_v2"
) -> dict:
    if "".join(result.alignment.characters) != narration:
        raise MediaFileError("ALIGNMENT_MISMATCH")
    _write(directory, "speech.mp3", result.audio)
    duration = validate_speech(directory, _hash(result.audio))
    if result.alignment.character_end_times_seconds[-1] > duration + 0.25:
        raise MediaFileError("ALIGNMENT_MISMATCH")
    alignment = _json(result.alignment.model_dump())
    _write(directory, "alignment.json", alignment)
    return dict(
        schema_version=1,
        provider="elevenlabs",
        model=model,
        audio_sha256=_hash(result.audio),
        audio_size_bytes=len(result.audio),
        alignment_sha256=_hash(alignment),
        narration_sha256=_hash(narration.encode()),
        duration_seconds=duration,
        request_id=result.request_id,
        character_count=len(narration),
    )


def validate_speech(directory: Path, expected_sha256: str) -> float:
    """Check intact, fully decodable, nonzero audio; not pronunciation or loudness QA.

    Reused before paid avatar submission so legacy/recovered receipts cannot bypass
    the check. Decoding is read-only and never changes the pinned MP3 or its timing.
    """
    load_blob(directory, "speech.mp3", expected_sha256, 12_000_000)
    path = _file(directory, "speech.mp3")
    duration, _ = _probe(path, "speech")
    _decode_speech(path)
    return duration


def _decode_speech(path: Path) -> None:
    process = None
    timer = None
    timed_out = threading.Event()
    try:
        process = subprocess.Popen(
            [
                _tool("ffmpeg"),
                *"-nostdin -hide_banner -loglevel error -xerror -threads 1 -err_detect explode -protocol_whitelist file,pipe -f mp3 -i".split(),
                str(_check(path)),
                *"-map 0:a:0 -vn -sn -dn -threads 1 -c:a pcm_f32le -f f32le pipe:1".split(),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )

        def stop_decoder():
            timed_out.set()
            try:
                process.kill()
            except OSError:
                pass

        timer = threading.Timer(SPEECH_DECODE_TIMEOUT, stop_decoder)
        timer.daemon = True
        timer.start()
        assert process.stdout is not None
        total, tail, has_signal = 0, b"", False
        while chunk := process.stdout.read(65536):
            total += len(chunk)
            if timed_out.is_set() or total > SPEECH_PCM_LIMIT:
                raise MediaFileError("INVALID_SPEECH_AUDIO")
            raw = tail + chunk
            complete = len(raw) - len(raw) % 4
            for (sample,) in struct.iter_unpack("<f", raw[:complete]):
                if not math.isfinite(sample):
                    raise MediaFileError("INVALID_SPEECH_AUDIO")
                has_signal = has_signal or sample != 0.0
            tail = raw[complete:]
        process.wait(timeout=5)
        if timed_out.is_set() or process.returncode or not total or tail:
            raise MediaFileError("INVALID_SPEECH_AUDIO")
        if not has_signal:
            raise MediaFileError("SILENT_SPEECH_AUDIO")
    except (OSError, subprocess.SubprocessError):
        raise MediaFileError("INVALID_SPEECH_AUDIO") from None
    finally:
        if timer is not None:
            timer.cancel()
        if process is not None:
            if process.poll() is None:
                try:
                    process.kill()
                except OSError:
                    pass
            try:
                process.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                pass
            if process.stdout is not None:
                process.stdout.close()


def _download(
    url: str,
    transport: httpx.BaseTransport | None,
    *,
    allowed_hosts: tuple[str, ...] = ("files.heygen.ai",),
    max_bytes: int | None = None,
) -> bytes:
    try:
        cap = LIMIT if max_bytes is None else max_bytes
        if type(cap) is not int or not 0 < cap <= LIMIT:
            raise ValueError()
        parsed = urlsplit(https_url(url))
        if parsed.hostname not in allowed_hosts:
            raise ValueError()
        request_url, headers, extensions = httpx.URL(url), {"Accept-Encoding": "identity"}, {}
        if not isinstance(transport, httpx.MockTransport):
            addresses = socket.getaddrinfo(parsed.hostname, 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
                raise ValueError()
            # Pin the validated address while preserving TLS identity; no second DNS lookup.
            request_url = request_url.copy_with(host=addresses[0][4][0])
            headers["Host"] = parsed.hostname
            extensions = {"sni_hostname": parsed.hostname}
        started, body = time.monotonic(), bytearray()
        with httpx.Client(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(60, connect=10),
        ) as client:
            with client.stream(
                "GET", request_url, headers=headers, extensions=extensions
            ) as response:
                if response.status_code == 429 or 500 <= response.status_code <= 599:
                    raw_delay = response.headers.get("Retry-After", "")
                    delay = (
                        min(int(raw_delay), 86400)
                        if re.fullmatch(r"[0-9]{1,8}", raw_delay)
                        else None
                    )
                    raise MediaRetrievalError(delay)
                if (
                    response.status_code != 200
                    or response.headers.get("content-encoding", "identity").lower() != "identity"
                ):
                    raise ValueError()
                # Check small network chunks too, rather than waiting for a
                # 64 KiB buffer while an expiring CDN response trickles data.
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > cap:
                        raise ValueError()
                    if time.monotonic() - started > 180:
                        raise MediaRetrievalError()
        return bytes(body)
    except MediaRetrievalError:
        raise
    except (OSError, httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
        raise MediaRetrievalError() from None
    except (ValueError, httpx.HTTPError, httpx.InvalidURL):
        raise MediaFileError("MEDIA_DOWNLOAD_FAILED") from None


def _lines(text: str, font: ImageFont.FreeTypeFont, width: int = TEXT_WIDTH) -> list[str]:
    missing = bytes(font.getmask("\U0010ffff"))
    if any(
        (unicodedata.category(c) in {"Cc", "Cf", "Cs"} and c not in "\n\r\t")
        or (not c.isspace() and bytes(font.getmask(c)) == missing)
        for c in set(text)
    ):
        raise MediaFileError("UNSUPPORTED_CAPTION_GLYPH")
    lines, line = [], ""
    for word in text.split():
        if max(font.getlength(word), font.getbbox(word)[2] - font.getbbox(word)[0]) > width:
            raise MediaFileError("CAPTION_TOO_WIDE")
        candidate = f"{line} {word}" if line else word
        if (
            max(font.getlength(candidate), font.getbbox(candidate)[2] - font.getbbox(candidate)[0])
            > width
        ):
            lines.append(line)
            line = word
        else:
            line = candidate
    return [*lines, line]


def _layout_fonts(regular: Path, bold: Path) -> tuple[dict, dict]:
    try:
        raw = {}
        for name, path in (("regular", regular), ("bold", bold)):
            path = _check(path)
            if not 0 < path.stat().st_size <= 32_000_000:
                raise MediaFileError("INVALID_MEDIA_FONT")
            with path.open("rb") as stream:
                raw[name] = stream.read(32_000_001)
            if len(raw[name]) > 32_000_000:
                raise MediaFileError("INVALID_MEDIA_FONT")
        fonts = {
            "caption": ImageFont.truetype(io.BytesIO(raw["bold"]), 54),
            "disclosure": ImageFont.truetype(io.BytesIO(raw["regular"]), 32),
            "fact": ImageFont.truetype(io.BytesIO(raw["bold"]), 72),
        }
        return fonts, {key: _hash(value) for key, value in raw.items()}
    except OSError:
        raise MediaFileError("INVALID_MEDIA_FONT") from None


def _text_plan(text: str, kind: str, font: ImageFont.FreeTypeFont) -> dict:
    box = TEXT_BOXES[kind]
    lines = _lines(text, font, box[2] - box[0] - 2 * TEXT_PADDING)
    if not text.strip() or len(lines) > (6 if kind == "fact" else 2):
        raise MediaFileError("TEXT_LAYOUT_OVERFLOW")
    extents = [font.getbbox(line, anchor="lt") for line in lines]
    gap = {"caption": 12, "disclosure": 8, "fact": 18}[kind]
    height = sum(bottom - top for _, top, _, bottom in extents) + gap * (len(lines) - 1)
    if height > box[3] - box[1] - 2 * TEXT_PADDING:
        raise MediaFileError("TEXT_LAYOUT_OVERFLOW")
    y = box[1] + (box[3] - box[1] - height) // 2
    runs = []
    for line, (left, top, right, bottom) in zip(lines, extents, strict=True):
        width, line_height = right - left, bottom - top
        x = box[0] + (box[2] - box[0] - width) // 2
        runs.append(
            dict(text=line, origin=[x - left, y - top], bounds=[x, y, x + width, y + line_height])
        )
        y += line_height + gap
    return dict(text=text, box=list(box), lines=runs)


def _prepare_layout(
    script: dict, regular: Path, bold: Path, *, planned_shots: bool = False
) -> tuple[dict, dict]:
    fonts, hashes = _layout_fonts(regular, bold)
    if planned_shots:
        _planned_fact_layout(script, fonts["fact"])
    _lines(script["text"], fonts["caption"])
    _text_plan(script["disclosure"], "disclosure", fonts["disclosure"])
    return dict(
        version=LAYOUT_VERSION,
        canvas=[1080, 1920],
        safe_bounds=list(SAFE_BOUNDS),
        text_boxes={key: list(value) for key, value in TEXT_BOXES.items()},
        font_sha256=hashes,
    ), fonts


def preflight_layout(script: dict, regular_font: Path, bold_font: Path) -> dict:
    """Reject unsupported narration/disclosure before spending; does not require audio."""
    layout, _ = _prepare_layout(script, regular_font, bold_font, planned_shots=True)
    return layout


def _planned_fact_layout(script: dict, font: ImageFont.FreeTypeFont) -> None:
    try:
        blocks, shots = speech_timeline.script_plan(script)
        for block, shot in zip(blocks, shots, strict=True):
            if shot.kind != "FACT_CARD":
                continue
            try:
                _text_plan(block.text, "fact", font)
            except MediaFileError as exc:
                code = (
                    "FACT_CARD_OVERFLOW"
                    if str(exc) in {"CAPTION_TOO_WIDE", "TEXT_LAYOUT_OVERFLOW"}
                    else "FACT_CARD_UNSUPPORTED_TEXT"
                )
                raise speech_timeline.TimelineError(code, block.block_id) from None
    except speech_timeline.TimelineError as exc:
        raise MediaTimelineError(exc) from None


def _readable_cutaways(
    script: dict, alignment: Alignment, duration: float, font: ImageFont.FreeTypeFont
) -> tuple[dict, list[dict]]:
    _planned_fact_layout(script, font)
    try:
        timeline = speech_timeline.build_timeline(script, alignment, duration)
        return timeline.model_dump(mode="json"), speech_timeline.cutaways(timeline)
    except speech_timeline.TimelineError as exc:
        raise MediaTimelineError(exc) from None


def preflight_speech_layout(
    directory: Path,
    script: dict,
    speech: dict,
    regular_font: Path,
    bold_font: Path,
) -> dict:
    """Check the actual speech timeline before reserving paid presenter generation."""
    load_blob(directory, "speech.mp3", speech["audio_sha256"], 12_000_000)
    alignment = Alignment.model_validate_json(
        load_blob(directory, "alignment.json", speech["alignment_sha256"], 1_000_000)
    )
    if "".join(alignment.characters) != script["text"]:
        raise MediaTimelineError(speech_timeline.TimelineError("TIMELINE_ALIGNMENT_MISMATCH"))
    duration = _speech_receipt_duration(directory, speech)
    _, fonts = _prepare_layout(script, regular_font, bold_font, planned_shots=True)
    # Captions and cards must both be renderable before a paid presenter is submitted.
    for cue in _captions(script["text"], alignment, fonts["caption"]):
        _text_plan(cue["text"], "caption", fonts["caption"])
    return _readable_cutaways(script, alignment, duration, fonts["fact"])[0]


def _speech_receipt_duration(directory: Path, speech: dict) -> float:
    duration, _ = _probe(_file(directory, "speech.mp3"), "speech")
    recorded = speech.get("duration_seconds")
    if (
        not isinstance(recorded, (int, float))
        or isinstance(recorded, bool)
        or not math.isfinite(recorded)
        or abs(duration - recorded) > 0.01
    ):
        raise MediaFileError("MEDIA_INTEGRITY_FAILED")
    return duration


def _text_overlay(plan: dict, font: ImageFont.FreeTypeFont, *, fact: bool = False) -> Image.Image:
    left, top, right, bottom = plan["box"]
    overlay = Image.new("RGBA", (right - left, bottom - top))
    draw = ImageDraw.Draw(overlay)
    if not fact:
        draw.rounded_rectangle(
            (0, 0, right - left - 1, bottom - top - 1), radius=20, fill=(12, 24, 22, 240)
        )
    for line in plan["lines"]:
        x, y = line["origin"]
        draw.text(
            (x - left, y - top),
            line["text"],
            font=font,
            anchor="lt",
            fill=(20, 50, 42, 255) if fact else "white",
        )
    return overlay


def _validate_text_plan(plan: dict, expected: str, kind: str) -> None:
    box = TEXT_BOXES[kind]
    if (
        not isinstance(plan, dict)
        or set(plan) != {"text", "box", "lines"}
        or plan["text"] != expected
        or _json(plan["box"]) != _json(list(box))
        or not isinstance(plan["lines"], list)
        or not 1 <= len(plan["lines"]) <= (6 if kind == "fact" else 2)
    ):
        raise MediaFileError("TEXT_LAYOUT_MISMATCH")
    previous_bottom = box[1] + TEXT_PADDING
    for line in plan["lines"]:
        if (
            not isinstance(line, dict)
            or set(line) != {"text", "origin", "bounds"}
            or not isinstance(line["text"], str)
            or not line["text"].strip()
            or not isinstance(line["origin"], list)
            or len(line["origin"]) != 2
            or not isinstance(line["bounds"], list)
            or len(line["bounds"]) != 4
            or any(type(value) is not int for value in [*line["origin"], *line["bounds"]])
        ):
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        x, y, right, bottom = line["bounds"]
        ox, oy = line["origin"]
        if not (
            box[0] + TEXT_PADDING <= x < right <= box[2] - TEXT_PADDING
            and previous_bottom <= y < bottom <= box[3] - TEXT_PADDING
            and box[0] <= ox < box[2]
            and box[1] <= oy < box[3]
        ):
            raise MediaFileError("TEXT_LAYOUT_OVERFLOW")
        previous_bottom = bottom
    if " ".join(line["text"] for line in plan["lines"]) != " ".join(expected.split()):
        raise MediaFileError("TEXT_LAYOUT_MISMATCH")


def _validate_layout(captions: dict, alignment: Alignment) -> None:
    # Existing schema-1 receipts remain readable without claiming the new layout.
    if type(captions.get("schema_version")) is int and captions["schema_version"] == 1:
        if set(captions) != {"schema_version", "script", "text", "cues", "cutaways"}:
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        return
    try:
        if type(captions.get("schema_version")) is not int or captions["schema_version"] not in (
            2,
            3,
            4,
        ):
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        expected_keys = {
            "schema_version",
            "script",
            "text",
            "cues",
            "cutaways",
            "layout",
            "text_layouts",
        }
        if captions["schema_version"] >= 3:
            expected_keys.add("timeline")
        if captions["schema_version"] == 4:
            expected_keys.add("generated_visuals")
        if set(captions) != expected_keys:
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        if captions["schema_version"] >= 3:
            try:
                timeline = speech_timeline.validate_timeline(
                    captions["timeline"], captions["script"], alignment
                )
            except speech_timeline.TimelineError as exc:
                raise MediaTimelineError(exc) from None
            if captions["cutaways"] != speech_timeline.cutaways(timeline):
                raise MediaFileError("CUTAWAY_PROVENANCE_MISMATCH")
            if captions["schema_version"] == 4:
                _validate_generated_sidecar(captions["generated_visuals"], timeline.model_dump())
        layout = captions["layout"]
        expected = dict(
            version=LAYOUT_VERSION,
            canvas=[1080, 1920],
            safe_bounds=list(SAFE_BOUNDS),
            text_boxes={key: list(value) for key, value in TEXT_BOXES.items()},
            font_sha256=layout["font_sha256"],
        )
        if _json(layout) != _json(expected) or set(layout["font_sha256"]) != {"regular", "bold"}:
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        if any(
            not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
            for value in layout["font_sha256"].values()
        ):
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        plans = captions["text_layouts"]
        if set(plans) != {"captions", "disclosure", "facts"}:
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        if not isinstance(plans["captions"], list) or not isinstance(plans["facts"], list):
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        if len(plans["captions"]) != len(captions["cues"]) or len(plans["facts"]) != len(
            captions["cutaways"]
        ):
            raise MediaFileError("TEXT_LAYOUT_MISMATCH")
        offset = 0
        for plan, cue in zip(plans["captions"], captions["cues"], strict=True):
            if (
                set(cue) != {"text", "start", "end"}
                or not isinstance(cue["text"], str)
                or not cue["text"]
            ):
                raise MediaFileError("TEXT_LAYOUT_MISMATCH")
            end = offset + len(cue["text"])
            if (
                any(type(cue[key]) not in (int, float) for key in ("start", "end"))
                or cue["start"] != alignment.character_start_times_seconds[offset]
                or cue["end"] != alignment.character_end_times_seconds[end - 1]
            ):
                raise MediaFileError("CAPTION_MISMATCH")
            _validate_text_plan(plan, cue["text"], "caption")
            offset = end
        if offset != len(alignment.characters):
            raise MediaFileError("CAPTION_MISMATCH")
        _validate_text_plan(plans["disclosure"], captions["script"]["disclosure"], "disclosure")
        for plan, fact in zip(plans["facts"], captions["cutaways"], strict=True):
            _validate_text_plan(plan, fact["text"], "fact")
    except (KeyError, IndexError, TypeError, AttributeError):
        raise MediaFileError("TEXT_LAYOUT_MISMATCH") from None


def _captions(text: str, alignment: Alignment, font: ImageFont.FreeTypeFont) -> list[dict]:
    cues: list[dict[str, Any]] = []
    start, end = 0, 0
    words = list(re.finditer(r"\S+", text))
    for word in words:
        if len(_lines(text[start : word.end()], font)) > 2:
            cues.append(
                dict(
                    text=text[start:end],
                    start=alignment.character_start_times_seconds[start],
                    end=alignment.character_end_times_seconds[end - 1],
                )
            )
            start = end
        end = word.end()
    if end:
        cues.append(
            dict(
                text=text[start:],
                start=alignment.character_start_times_seconds[start],
                end=alignment.character_end_times_seconds[-1],
            )
        )
    if "".join(c["text"] for c in cues) != text or any(
        len(_lines(c["text"], font)) > 2 for c in cues
    ):
        raise MediaFileError("CAPTION_MISMATCH")
    return cues


def _fact_intervals(script: dict, alignment: Alignment) -> list[dict]:
    """Historical schema-1/2 timing; never apply the new reading rule to old receipts."""
    blocks = script.get("blocks", [])
    if not isinstance(blocks, list) or len(blocks) > 10:
        raise MediaFileError("CUTAWAY_PROVENANCE_MISMATCH")
    if not blocks:
        return []
    try:
        if (
            "\n".join([block["text"] for block in blocks] + [script["disclosure"]])
            != script["text"]
            or "".join(alignment.characters) != script["text"]
        ):
            raise ValueError()
        offset, facts = 0, []
        for block in blocks:
            text = block["text"]
            if not text or not isinstance(block["path"], str):
                raise ValueError()
            if block["kind"] == "FACT":
                ids = block["fact_ids"]
                if not isinstance(ids, list) or not ids or [str(UUID(v)) for v in ids] != ids:
                    raise ValueError()
                start = alignment.character_start_times_seconds[offset]
                end = alignment.character_end_times_seconds[offset + len(text) - 1]
                if end > start:
                    facts.append(
                        dict(
                            template_version="fact-card-v1",
                            block_path=block["path"],
                            text=text,
                            fact_ids=ids,
                            start=start,
                            end=min(end, start + 2.0),
                        )
                    )
            offset += len(text) + 1
        return facts
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise MediaFileError("CUTAWAY_PROVENANCE_MISMATCH") from None


def _cutaways(script: dict, alignment: Alignment, font: ImageFont.FreeTypeFont) -> list[dict]:
    cards = []
    for fact in _fact_intervals(script, alignment):
        try:
            _text_plan(fact["text"], "fact", font)
        except MediaFileError as exc:
            if str(exc) in {"CAPTION_TOO_WIDE", "TEXT_LAYOUT_OVERFLOW"}:
                continue
            raise
        cards.append(fact)
    return cards


def _encode(
    directory: Path,
    duration: float,
    cues: list[dict],
    cutaways: list[dict],
    plans: dict,
    fonts: dict,
    generated: list[dict] | None = None,
) -> bytes:
    overlays = [_text_overlay(plan, fonts["caption"]) for plan in plans["captions"]]
    disclosure_overlay = _text_overlay(plans["disclosure"], fonts["disclosure"])
    cards = []
    fact_overlays = []
    for plan in plans["facts"]:
        card = Image.new("RGBA", (1080, 1920), (248, 245, 235, 255))
        draw = ImageDraw.Draw(card)
        center = (SAFE_BOUNDS[0] + SAFE_BOUNDS[2]) // 2
        draw.rounded_rectangle(
            (center - 76, 340, center + 76, 352), radius=6, fill=(21, 90, 69, 255)
        )
        card.alpha_composite(_text_overlay(plan, fonts["fact"], fact=True), tuple(plan["box"][:2]))
        cards.append(card)
        panel = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        panel_draw = ImageDraw.Draw(panel)
        panel_draw.rounded_rectangle((48, 344, 924, 1150), radius=28, fill=(248, 245, 235, 242))
        panel.alpha_composite(_text_overlay(plan, fonts["fact"], fact=True), tuple(plan["box"][:2]))
        fact_overlays.append(panel)
    ffmpeg = _tool("ffmpeg")
    temporary = _check(directory) / f"{uuid4()}.partial.mp4"
    common = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2"]
    decoder = subprocess.Popen(
        [
            *common,
            *"-protocol_whitelist file,pipe -noautorotate -f mov -i".split(),
            str(_file(directory, "source.mp4")),
            *"-an -vf".split(),
            "fps=24,tpad=stop_mode=clone:stop_duration=0.5",
            *"-pix_fmt rgb24 -f rawvideo pipe:1".split(),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    clip_decoders: dict[str, subprocess.Popen] = {}
    try:
        encoder = subprocess.Popen(
            [
                *common,
                *"-n -f rawvideo -pix_fmt rgb24 -s 1080x1920 -r 24 -i pipe:0 -protocol_whitelist file,pipe -f mp3 -i".split(),
                str(_file(directory, "speech.mp3")),
                *"-map 0:v:0 -map 1:a:0 -c:v libx264 -preset veryfast -crf 20 -threads 2 -pix_fmt yuv420p -c:a aac -ar 48000 -movflags +faststart -t".split(),
                str(duration),
                str(temporary),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        decoder.kill()
        decoder.wait(timeout=10)
        raise MediaFileError("VIDEO_ENCODING_FAILED") from None

    def stop_processes():
        for process in (decoder, encoder, *clip_decoders.values()):
            if process.poll() is None:
                try:
                    process.kill()
                except OSError:
                    pass

    timer = threading.Timer(600, stop_processes)
    timer.daemon = True
    timer.start()
    try:
        assert decoder.stdout and encoder.stdin
        for index in range(math.ceil(duration * 24)):
            raw = decoder.stdout.read(1080 * 1920 * 3)
            if len(raw) != 1080 * 1920 * 3:
                raise MediaFileError("VIDEO_FRAME_MISSING")
            frame = Image.frombytes("RGB", (1080, 1920), raw).convert("RGBA")
            has_generated = False
            for scene in generated or []:
                if scene["start"] <= index / 24 < scene["end"]:
                    name = scene["filename"]
                    if name not in clip_decoders:
                        clip_decoders[name] = subprocess.Popen(
                            [
                                *common,
                                *"-protocol_whitelist file,pipe -noautorotate -f mov -i".split(),
                                str(_file(directory, name)),
                                *"-an -vf fps=24 -pix_fmt rgb24 -f rawvideo pipe:1".split(),
                            ],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,
                        )
                    clip = clip_decoders[name]
                    assert clip.stdout
                    pixels = clip.stdout.read(1080 * 1920 * 3)
                    if len(pixels) != 1080 * 1920 * 3:
                        raise MediaFileError("GENERATED_FRAME_MISSING")
                    frame = Image.frombytes("RGB", (1080, 1920), pixels).convert("RGBA")
                    has_generated = True
                    break
            for cutaway, card, panel in zip(cutaways, cards, fact_overlays, strict=True):
                if cutaway["start"] <= index / 24 < cutaway["end"]:
                    if has_generated:
                        frame.alpha_composite(panel)
                    else:
                        frame = card.copy()
                    break
            for cue, overlay in zip(cues, overlays, strict=True):
                if cue["start"] <= index / 24 <= cue["end"]:
                    frame.alpha_composite(overlay, TEXT_BOXES["caption"][:2])
                    break
            frame.alpha_composite(disclosure_overlay, TEXT_BOXES["disclosure"][:2])
            encoder.stdin.write(frame.convert("RGB").tobytes())
        encoder.stdin.close()
        encoder.wait(timeout=30)
        if encoder.returncode or temporary.stat().st_size > LIMIT:
            raise MediaFileError("VIDEO_ENCODING_FAILED")
        _probe(temporary, "final")
        return temporary.read_bytes()
    except (OSError, subprocess.SubprocessError):
        raise MediaFileError("VIDEO_ENCODING_FAILED") from None
    finally:
        timer.cancel()
        for process in (decoder, encoder, *clip_decoders.values()):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
        temporary.unlink(missing_ok=True)


def _validate_generated_sidecar(value: dict, timeline: dict) -> None:
    try:
        if (
            set(value) != {"schema_version", "run_id", "manifest_hash", "shots"}
            or type(value["schema_version"]) is not int
            or value["schema_version"] != 1
        ):
            raise ValueError()
        if str(UUID(value["run_id"])) != value["run_id"] or not re.fullmatch(
            r"[0-9a-f]{64}", value["manifest_hash"]
        ):
            raise ValueError()
        shots = value["shots"]
        if (
            not isinstance(shots, list)
            or not 1 <= len(shots) <= 2
            or len({s["block_id"] for s in shots}) != len(shots)
        ):
            raise ValueError()
        for index, scene in enumerate(shots):
            if set(scene) != {
                "block_id",
                "image_sha256",
                "video_sha256",
                "video_size_bytes",
                "duration_seconds",
                "start",
                "end",
                "filename",
            }:
                raise ValueError()
            if scene["filename"] != f"cutaway_{index}.mp4" or any(
                not re.fullmatch(r"[0-9a-f]{64}", scene[k])
                for k in ("image_sha256", "video_sha256")
            ):
                raise ValueError()
            shot = next(s for s in timeline["shots"] if s["block_id"] == scene["block_id"])
            if (
                type(scene["video_size_bytes"]) is not int
                or not 0 < scene["video_size_bytes"] <= LIMIT
                or type(scene["duration_seconds"]) not in (int, float)
                or not 4.95 <= scene["duration_seconds"] <= 5.05
                or any(
                    type(scene[k]) not in (int, float) or not math.isfinite(scene[k])
                    for k in ("start", "end")
                )
                or not 0 <= scene["start"] < scene["end"]
                or scene["start"] != shot["start"]
                or scene["end"] != min(shot["end"], shot["start"] + scene["duration_seconds"])
            ):
                raise ValueError()
    except (ValueError, TypeError, KeyError, StopIteration):
        raise MediaFileError("GENERATED_PROVENANCE_MISMATCH") from None


def _generated_timeline(directory: Path, generated: dict, timeline: dict) -> dict:
    scenes = []
    for index, scene in enumerate(generated["shots"]):
        shot = next((s for s in timeline["shots"] if s["block_id"] == scene["block_id"]), None)
        if shot is None:
            raise MediaFileError("GENERATED_PROVENANCE_MISMATCH")
        path = _check(scene["path"])
        if not path.is_file() or path.stat().st_size > LIMIT:
            raise MediaFileError("GENERATED_PROVENANCE_MISMATCH")
        with path.open("rb") as handle:
            raw = handle.read(LIMIT + 1)
        if len(raw) != scene["video_size_bytes"] or _hash(raw) != scene["video_sha256"]:
            raise MediaFileError("GENERATED_PROVENANCE_MISMATCH")
        filename = f"cutaway_{index}.mp4"
        _write(directory, filename, raw)
        scenes.append(
            {
                k: scene[k]
                for k in (
                    "block_id",
                    "image_sha256",
                    "video_sha256",
                    "video_size_bytes",
                    "duration_seconds",
                )
            }
            | {
                "start": shot["start"],
                "end": min(shot["end"], shot["start"] + scene["duration_seconds"]),
                "filename": filename,
            }
        )
    result = {
        "schema_version": 1,
        "run_id": generated["run_id"],
        "manifest_hash": generated["manifest_hash"],
        "shots": scenes,
    }
    _validate_generated_sidecar(result, timeline)
    return result


def compose(
    directory: Path,
    output_url: str,
    script: dict,
    speech: dict,
    portrait_sha256: str,
    regular_font: Path,
    bold_font: Path,
    *,
    transport: httpx.BaseTransport | None = None,
    generated: dict | None = None,
) -> dict:
    identity = dict(
        script_hash=_hash(_json(script)),
        narration_sha256=_hash(script["text"].encode()),
        portrait_sha256=portrait_sha256,
        speech_sha256=speech["audio_sha256"],
        alignment_sha256=speech["alignment_sha256"],
    )
    if identity["narration_sha256"] != speech["narration_sha256"]:
        raise MediaFileError("NARRATION_MISMATCH")
    if _file(directory, "compose.json").exists():
        path = _file(directory, "compose.json")
        if path.stat().st_size > 1_000_000:
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        cached = json.loads(path.read_bytes())
        if any(cached.get(k) != v for k, v in identity.items()):
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        validate_final(directory, cached)
        sidecar = json.loads(
            load_blob(directory, "captions.json", cached["captions_sha256"], 1_000_000)
        )
        if sidecar.get("generated_visuals", {}).get("manifest_hash") != (
            generated["manifest_hash"] if generated else None
        ):
            raise MediaFileError("GENERATED_PROVENANCE_MISMATCH")
        if sidecar["schema_version"] in (2, 3, 4):
            _, hashes = _layout_fonts(regular_font, bold_font)
            if hashes != sidecar["layout"]["font_sha256"]:
                raise MediaFileError("MEDIA_INTEGRITY_FAILED")
        return cached
    load_blob(directory, "speech.mp3", speech["audio_sha256"], 12_000_000)
    alignment = Alignment.model_validate_json(
        load_blob(directory, "alignment.json", speech["alignment_sha256"], 1_000_000)
    )
    if "".join(alignment.characters) != script["text"]:
        raise MediaFileError("ALIGNMENT_MISMATCH")
    speech_duration = _speech_receipt_duration(directory, speech)
    layout, fonts = _prepare_layout(script, regular_font, bold_font, planned_shots=True)
    cues = _captions(script["text"], alignment, fonts["caption"])
    timeline, cutaways = _readable_cutaways(script, alignment, speech_duration, fonts["fact"])
    plans = dict(
        captions=[_text_plan(cue["text"], "caption", fonts["caption"]) for cue in cues],
        disclosure=_text_plan(script["disclosure"], "disclosure", fonts["disclosure"]),
        facts=[_text_plan(card["text"], "fact", fonts["fact"]) for card in cutaways],
    )
    sidecar = dict(
        schema_version=4 if generated else 3,
        script=script,
        text=script["text"],
        cues=cues,
        cutaways=cutaways,
        layout=layout,
        text_layouts=plans,
        timeline=timeline,
    )
    if generated:
        sidecar["generated_visuals"] = _generated_timeline(directory, generated, timeline)
    _validate_layout(sidecar, alignment)
    source = _download(output_url, transport)
    _write(directory, "source.mp4", source)
    duration, _ = _probe(_file(directory, "source.mp4"), "source")
    if abs(duration - speech_duration) > 0.5:
        raise MediaFileError("VIDEO_AUDIO_DURATION_MISMATCH")
    captions = _json(sidecar)
    _write(directory, "captions.json", captions)
    encode_args = (directory, speech_duration, cues, cutaways, plans, fonts)
    video = (
        _encode(*encode_args, generated=sidecar["generated_visuals"]["shots"])
        if generated
        else _encode(*encode_args)
    )
    _write(directory, "video.mp4", video)
    final_duration, _ = _probe(_file(directory, "video.mp4"), "final")
    manifest = dict(
        **FINAL_CONTRACT,
        **identity,
        source_video_sha256=_hash(source),
        video_sha256=_hash(video),
        video_size_bytes=len(video),
        captions_sha256=_hash(captions),
        caption_text=script["text"],
        disclosure=script["disclosure"],
        duration_seconds=final_duration,
    )
    _write(directory, "compose.json", _json(manifest))
    return manifest


def validate_final(directory: Path, manifest: dict) -> bytes:
    if any(manifest.get(k) != v for k, v in FINAL_CONTRACT.items()):
        raise MediaFileError("MEDIA_INTEGRITY_FAILED")
    for name, key, cap in (
        ("speech.mp3", "speech_sha256", 12_000_000),
        ("alignment.json", "alignment_sha256", 1_000_000),
        ("captions.json", "captions_sha256", 1_000_000),
        ("source.mp4", "source_video_sha256", LIMIT),
    ):
        load_blob(directory, name, manifest[key], cap)
    alignment = Alignment.model_validate_json(
        load_blob(directory, "alignment.json", manifest["alignment_sha256"], 1_000_000)
    )
    captions = json.loads(
        load_blob(directory, "captions.json", manifest["captions_sha256"], 1_000_000)
    )
    if (
        "".join(alignment.characters) != manifest["caption_text"]
        or captions["text"] != manifest["caption_text"]
        or "".join(c["text"] for c in captions["cues"]) != manifest["caption_text"]
        or _hash(manifest["caption_text"].encode()) != manifest["narration_sha256"]
        or not isinstance(captions.get("script"), dict)
        or _hash(_json(captions["script"])) != manifest["script_hash"]
        or captions["script"].get("text") != manifest["caption_text"]
        or captions["script"].get("disclosure") != manifest["disclosure"]
    ):
        raise MediaFileError("MEDIA_INTEGRITY_FAILED")
    if captions.get("schema_version") in (1, 2):
        candidates = _fact_intervals(captions["script"], alignment)
        cutaways = captions.get("cutaways")
        if not isinstance(cutaways, list) or cutaways != [c for c in candidates if c in cutaways]:
            raise MediaFileError("CUTAWAY_PROVENANCE_MISMATCH")
    _validate_layout(captions, alignment)
    if captions["schema_version"] >= 3:
        speech_duration, _ = _probe(_file(directory, "speech.mp3"), "speech")
        if abs(captions["timeline"]["duration_seconds"] - speech_duration) > 0.01:
            raise MediaFileError("MEDIA_INTEGRITY_FAILED")
    if captions["schema_version"] == 4:
        for scene in captions["generated_visuals"]["shots"]:
            raw = load_blob(directory, scene["filename"], scene["video_sha256"], LIMIT)
            if len(raw) != scene["video_size_bytes"]:
                raise MediaFileError("GENERATED_PROVENANCE_MISMATCH")
    video = load_blob(directory, "video.mp4", manifest["video_sha256"], LIMIT)
    duration, _ = _probe(_file(directory, "video.mp4"), "final")
    if (
        len(video) != manifest["video_size_bytes"]
        or abs(duration - manifest["duration_seconds"]) > 0.01
    ):
        raise MediaFileError("MEDIA_INTEGRITY_FAILED")
    return video
