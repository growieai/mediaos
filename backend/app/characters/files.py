"""Immutable tenant-owned portrait bytes; no caller path or remote URL is accepted."""

import base64
import binascii
import hashlib
import io
import os
import re
import warnings
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image, ImageOps

from app.config import get_settings
from app.media.files import MediaFileError, _check

INPUT_LIMIT = 5_000_000
OUTPUT_LIMIT = 10_000_000


def _native(path: Path) -> Path:
    value = str(path)
    if os.name != "nt" or value.startswith("\\\\?\\"):
        return path
    return Path("\\\\?\\UNC\\" + value[2:] if value.startswith("\\\\") else "\\\\?\\" + value)


def link(source: Path, target: Path) -> None:
    """Windows hard links need explicit long-path spelling for deeply scoped UUID assets."""
    os.link(_native(_check(source)), _native(_check(target)))


def normalized(data: bytes) -> tuple[bytes, int, int]:
    if not 0 < len(data) <= INPUT_LIMIT:
        raise MediaFileError("INVALID_CHARACTER_IMAGE")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as picture:
                width, height = picture.size
                if (
                    picture.format not in {"PNG", "JPEG", "WEBP"}
                    or not 512 <= width <= 4096
                    or not 512 <= height <= 4096
                    or width * height > 16_000_000
                    or getattr(picture, "n_frames", 1) != 1
                ):
                    raise ValueError()
                picture.verify()
            with Image.open(io.BytesIO(data)) as picture:
                picture.load()
                # EXIF or caller metadata never enter provider/reference files.
                output = io.BytesIO()
                oriented = ImageOps.exif_transpose(picture)
                width, height = oriented.size
                oriented.convert("RGB").save(output, format="PNG")
        result = output.getvalue()
        if not 0 < len(result) <= OUTPUT_LIMIT:
            raise ValueError()
        return result, width, height
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ):
        raise MediaFileError("INVALID_CHARACTER_IMAGE") from None


def decode(value: str) -> tuple[bytes, int, int]:
    try:
        data = base64.b64decode(value, validate=True)
        if base64.b64encode(data).decode("ascii") != value:
            raise ValueError()
    except (ValueError, binascii.Error, UnicodeError):
        raise MediaFileError("INVALID_CHARACTER_IMAGE") from None
    return normalized(data)


def path(tenant: UUID, influencer: UUID, digest: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise MediaFileError("UNSAFE_CHARACTER_PATH")
    # Windows resolve() can retain the extended prefix only for an existing long child.
    # Compare both checked paths using the same native spelling before containment.
    root = _native(_check(get_settings().media_storage_path / "characters"))
    result = _native(
        _check(root / str(UUID(str(tenant))) / str(UUID(str(influencer))) / f"{digest}.png")
    )
    if not result.is_relative_to(root):
        raise MediaFileError("UNSAFE_CHARACTER_PATH")
    return result


def store(tenant: UUID, influencer: UUID, data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()
    target = path(tenant, influencer, digest)
    target.parent.mkdir(parents=True, exist_ok=True)
    target = _check(target)
    if target.exists():
        load(tenant, influencer, digest)
        return digest
    temporary = _check(target.with_name(f"{uuid4()}.partial"))
    try:
        with temporary.open("xb") as stream:
            if os.name != "nt":
                temporary.chmod(0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            link(temporary, target)
        except FileExistsError:
            load(tenant, influencer, digest)
    finally:
        temporary.unlink(missing_ok=True)
    load(tenant, influencer, digest)
    return digest


def load(tenant: UUID, influencer: UUID, digest: str) -> bytes:
    target = path(tenant, influencer, digest)
    if not target.is_file() or target.stat().st_size > OUTPUT_LIMIT:
        raise MediaFileError("CHARACTER_IMAGE_INTEGRITY_FAILED")
    with target.open("rb") as stream:
        data = stream.read(OUTPUT_LIMIT + 1)
    if len(data) > OUTPUT_LIMIT or hashlib.sha256(data).hexdigest() != digest:
        raise MediaFileError("CHARACTER_IMAGE_INTEGRITY_FAILED")
    try:
        with Image.open(io.BytesIO(data)) as picture:
            if picture.format != "PNG" or getattr(picture, "n_frames", 1) != 1:
                raise ValueError()
            picture.load()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise MediaFileError("CHARACTER_IMAGE_INTEGRITY_FAILED") from None
    return data


def reference_path(row: dict) -> Path:
    """A private marker must repeat the DB row's exact ownership and content hash."""
    expected = f"private-characters/{row['tenant_id']}/{row['influencer_id']}/{row['reference_sha256']}.png"
    if row["reference_path"] != expected:
        raise MediaFileError("UNSAFE_CHARACTER_PATH")
    load(row["tenant_id"], row["influencer_id"], row["reference_sha256"])
    return path(row["tenant_id"], row["influencer_id"], row["reference_sha256"])
