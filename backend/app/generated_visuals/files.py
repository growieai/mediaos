"""Private immutable keyframes and silent clips. Provider URLs never reach the browser."""

import io
import json
import math
import re
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image

from app.config import get_settings
from app.media import files as media_files

IMAGE_LIMIT = 20_000_000


def hosts(value: str) -> tuple[str, ...]:
    result = tuple(part.strip().lower() for part in value.split(",") if part.strip())
    if (
        len(result) > 8
        or len(set(result)) != len(result)
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,62}\.)+[a-z]{2,63}", host)
            or host.endswith((".local", ".internal", ".localhost"))
            for host in result
        )
    ):
        raise media_files.MediaFileError("INVALID_STORAGE_HOST_POLICY")
    return result


def directory(tenant: UUID, run_id: UUID, block_id: str | None = None) -> Path:
    root = media_files.media_directory(
        get_settings().media_storage_path / "generated", tenant, run_id
    )
    if block_id is None:
        return root
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,49}", block_id):
        raise media_files.MediaFileError("UNSAFE_MEDIA_PATH")
    path = media_files._check(root / block_id)
    if not path.is_relative_to(root):
        raise media_files.MediaFileError("UNSAFE_MEDIA_PATH")
    path.mkdir(parents=True, exist_ok=True)
    return media_files._check(path)


def _image(data: bytes) -> tuple[str, int, int]:
    try:
        with Image.open(io.BytesIO(data)) as picture:
            width, height = picture.size
            mime = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}[
                picture.format or ""
            ]
            if not (
                720 <= width <= 4096 and 1280 <= height <= 4096 and 0.5 <= width / height <= 0.625
            ):
                raise ValueError()
            if getattr(picture, "n_frames", 1) != 1:
                raise ValueError()
            picture.verify()
        with Image.open(io.BytesIO(data)) as picture:
            picture.load()
        return mime, width, height
    except (OSError, ValueError, KeyError, Image.DecompressionBombError):
        raise media_files.MediaFileError("INVALID_GENERATED_IMAGE") from None


def image(path: Path, digest: str) -> tuple[bytes, str, int, int]:
    data = media_files.load_blob(path, "keyframe.bin", digest, IMAGE_LIMIT)
    mime, width, height = _image(data)
    return data, mime, width, height


def store_image(path: Path, data: bytes, digest: str) -> tuple[str, int, int]:
    if not 0 < len(data) <= IMAGE_LIMIT or media_files._hash(data) != digest:
        raise media_files.MediaFileError("INVALID_GENERATED_IMAGE")
    mime, width, height = _image(data)
    media_files._write(path, "keyframe.bin", data)
    return mime, width, height


def _probe(path: Path, normalized: bool = False) -> tuple[float, int, int]:
    try:
        result = subprocess.run(
            [
                media_files._tool("ffprobe"),
                "-v",
                "error",
                "-protocol_whitelist",
                "file,pipe",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                "-f",
                "mov",
                str(media_files._check(path)),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        if len(result.stdout) > 100_000:
            raise ValueError()
        metadata = json.loads(result.stdout)
        streams = metadata["streams"]
        duration = float(metadata["format"]["duration"])
        if (
            len(streams) != 1
            or streams[0]["codec_type"] != "video"
            or not math.isfinite(duration)
            or not 0 < duration <= 15.5
        ):
            raise ValueError()
        video = streams[0]
        width, height = video["width"], video["height"]
        if not (720 <= width <= 4096 and 1280 <= height <= 4096 and 0.5 <= width / height <= 0.625):
            raise ValueError()
        if (
            any(s.get("rotation", 0) != 0 for s in video.get("side_data_list", []))
            or video.get("tags", {}).get("rotate", "0") != "0"
        ):
            raise ValueError()
        if normalized and (
            (width, height) != (1080, 1920)
            or video["codec_name"] != "h264"
            or video["pix_fmt"] != "yuv420p"
            or video["avg_frame_rate"] != "24/1"
        ):
            raise ValueError()
        return duration, width, height
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        raise media_files.MediaFileError("INVALID_GENERATED_CLIP") from None


def normalize(path: Path, url: str, duration_seconds: int = 5) -> dict:
    settings = get_settings()
    data = media_files._download(
        url, None, allowed_hosts=hosts(settings.higgsfield_output_hosts), max_bytes=50_000_000
    )
    media_files._write(path, "source.mp4", data)
    source = media_files._file(path, "source.mp4")
    source_duration, source_width, source_height = _probe(source)
    if source_duration < duration_seconds - 0.05:
        raise media_files.MediaFileError("GENERATED_CLIP_TOO_SHORT")
    target = media_files._file(path, "video.mp4")
    if not target.exists():
        temporary = media_files._check(path / f"{uuid4()}.partial.mp4")
        try:
            subprocess.run(
                [
                    media_files._tool("ffmpeg"),
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-xerror",
                    "-threads",
                    "2",
                    "-err_detect",
                    "explode",
                    "-protocol_whitelist",
                    "file,pipe",
                    "-noautorotate",
                    "-f",
                    "mov",
                    "-i",
                    str(source),
                    "-map",
                    "0:v:0",
                    "-an",
                    "-sn",
                    "-dn",
                    "-vf",
                    "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=24,setsar=1",
                    "-t",
                    str(duration_seconds),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "20",
                    "-threads",
                    "2",
                    "-pix_fmt",
                    "yuv420p",
                    "-movflags",
                    "+faststart",
                    "-n",
                    str(temporary),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=120,
            )
            if temporary.stat().st_size > media_files.LIMIT:
                raise ValueError()
            _probe(temporary, True)
            media_files._write(path, "video.mp4", temporary.read_bytes())
        except (OSError, ValueError, subprocess.SubprocessError):
            raise media_files.MediaFileError("GENERATED_CLIP_ENCODING_FAILED") from None
        finally:
            temporary.unlink(missing_ok=True)
    if target.stat().st_size > media_files.LIMIT:
        raise media_files.MediaFileError("GENERATED_CLIP_INTEGRITY_FAILED")
    with target.open("rb") as handle:
        video = handle.read(media_files.LIMIT + 1)
    if len(video) > media_files.LIMIT:
        raise media_files.MediaFileError("GENERATED_CLIP_INTEGRITY_FAILED")
    final_duration, width, height = _probe(target, True)
    if abs(final_duration - duration_seconds) > 0.05:
        raise media_files.MediaFileError("GENERATED_CLIP_DURATION_MISMATCH")
    return dict(
        source_video_sha256=media_files._hash(data),
        source_video_size_bytes=len(data),
        source_width=source_width,
        source_height=source_height,
        normalization="vertical-center-crop-v1",
        video_sha256=media_files._hash(video),
        video_size_bytes=len(video),
        duration_seconds=final_duration,
        width=width,
        height=height,
        fps=24,
        video_codec="h264",
        audio_present=False,
        qa_status="PASS",
    )


def validate_video(path: Path, result: dict) -> bytes:
    source = media_files.load_blob(
        path, "source.mp4", result["source_video_sha256"], media_files.LIMIT
    )
    if len(source) != result["source_video_size_bytes"]:
        raise media_files.MediaFileError("GENERATED_CLIP_INTEGRITY_FAILED")
    data = media_files.load_blob(path, "video.mp4", result["video_sha256"], media_files.LIMIT)
    duration, _, _ = _probe(media_files._file(path, "video.mp4"), True)
    if len(data) != result["video_size_bytes"] or abs(duration - result["duration_seconds"]) > 0.05:
        raise media_files.MediaFileError("GENERATED_CLIP_INTEGRITY_FAILED")
    return data
