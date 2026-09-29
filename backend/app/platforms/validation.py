"""Deterministic inspection of actual media; caller-asserted dimensions never count."""

import hashlib
import io
import warnings
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Literal

from PIL import Image, UnidentifiedImageError

from app.platforms.profiles import get_profile, policy_hash
from app.platforms.schemas import (
    MediaObservation,
    PlatformFinding,
    PlatformProfile,
    PlatformValidation,
)

IMAGE_INSPECTION_LIMIT = 20_000_000
PIXEL_INSPECTION_LIMIT = 36_152_320


class InspectionError(ValueError):
    """A fixed safe finding code, not an upstream decoder's diagnostic text."""


def finding(code: str, message: str, field: str = "media", *, revision: bool = False):
    return PlatformFinding(
        code=code,
        severity="REVISION_REQUIRED" if revision else "BLOCKED",
        field_path=field,
        message=message,
    )


def inspect_image(raw: bytes, index: int) -> MediaObservation:
    if not 0 < len(raw) <= IMAGE_INSPECTION_LIMIT:
        raise InspectionError("IMAGE_INSPECTION_SIZE_LIMIT")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as img:
                width, height = img.size
                if width * height >= PIXEL_INSPECTION_LIMIT:
                    raise InspectionError("IMAGE_INSPECTION_PIXEL_LIMIT")
                mime = {
                    "JPEG": "image/jpeg",
                    "PNG": "image/png",
                    "GIF": "image/gif",
                    "WEBP": "image/webp",
                }.get(img.format or "")
                if not mime:
                    raise InspectionError("UNSUPPORTED_IMAGE_FORMAT")
                frames = getattr(img, "n_frames", 1)
                if frames != 1:
                    raise InspectionError("ANIMATED_IMAGE_NOT_SUPPORTED")
                if img.format == "JPEG" and img.mode != "RGB":
                    raise InspectionError("RGB_JPEG_REQUIRED")
                if img.getexif().get(274, 1) != 1:
                    raise InspectionError("IMAGE_ORIENTATION_NOT_NORMALIZED")
            with Image.open(io.BytesIO(raw)) as img:
                img.verify()
            # Header verification alone does not decode compressed pixels.
            with Image.open(io.BytesIO(raw)) as img:
                img.load()
        return MediaObservation(
            index=index,
            sha256=hashlib.sha256(raw).hexdigest(),
            mime_type=mime,
            size_bytes=len(raw),
            width=width,
            height=height,
            frames=frames,
            inspected_by="PILLOW_DECODE",
        )
    except InspectionError:
        raise
    except (
        OSError,
        ValueError,
        RuntimeError,
        UnidentifiedImageError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ):
        raise InspectionError("IMAGE_DECODE_FAILED") from None


def _evaluate(
    profile: PlatformProfile,
    observations: list[MediaObservation],
    caption: str,
    findings: list[PlatformFinding],
    *,
    for_dispatch: bool,
    text_bounds: list[tuple[int, tuple[int, int, int, int]]] | None = None,
) -> None:
    rules = profile.constraints
    if for_dispatch and profile.capability == "DEFERRED":
        findings.append(
            finding(
                "CONNECTOR_DEFERRED",
                "This destination has no implemented publishing connector.",
                "profile_id",
            )
        )
    if not rules.min_items <= len(observations) <= rules.max_items:
        findings.append(
            finding(
                "MEDIA_COUNT",
                f"This profile requires {rules.min_items}–{rules.max_items} media items.",
            )
        )
    if not caption.strip():
        findings.append(
            finding("CAPTION_REQUIRED", "An exact reviewed caption is required.", "caption")
        )
    if rules.caption_max_characters is not None and len(caption) > rules.caption_max_characters:
        findings.append(
            finding(
                "CAPTION_TOO_LONG",
                "Caption exceeds the destination contract; revise without losing disclosure/evidence.",
                "caption",
            )
        )
    sizes = {(item.width, item.height) for item in observations}
    if rules.same_dimensions and len(sizes) > 1:
        findings.append(
            finding(
                "CAROUSEL_DIMENSION_MISMATCH",
                "Every carousel image must have the same dimensions; automatic cropping is prohibited.",
            )
        )
    for media in observations:
        field = f"media[{media.index}]"
        if (profile.kind == "VIDEO") != (media.inspected_by == "FFPROBE_FINAL_CONTRACT"):
            findings.append(
                finding(
                    "MEDIA_KIND_MISMATCH",
                    "The artifact is not the media kind required by this destination.",
                    field,
                )
            )
        if media.mime_type not in rules.mime_types:
            findings.append(
                finding(
                    "MEDIA_MIME",
                    "Decoded media format is unsupported by the destination profile.",
                    field,
                )
            )
        if rules.max_bytes is not None and media.size_bytes > rules.max_bytes:
            findings.append(
                finding("MEDIA_FILE_SIZE", "Media bytes exceed the destination limit.", field)
            )
        if (
            rules.max_pixels_exclusive is not None
            and media.width * media.height >= rules.max_pixels_exclusive
        ):
            findings.append(
                finding(
                    "MEDIA_PIXEL_COUNT", "Decoded pixel count exceeds the destination limit.", field
                )
            )
        if rules.min_dimension is not None and min(media.width, media.height) < rules.min_dimension:
            findings.append(
                finding(
                    "MEDIA_DIMENSIONS_TOO_SMALL",
                    "Decoded dimensions are below the destination limit.",
                    field,
                )
            )
        if rules.max_dimension is not None and max(media.width, media.height) > rules.max_dimension:
            findings.append(
                finding(
                    "MEDIA_DIMENSIONS_TOO_LARGE",
                    "Decoded dimensions exceed the destination limit.",
                    field,
                )
            )
        ratio = media.width / media.height
        if (rules.min_aspect_ratio is not None and ratio < rules.min_aspect_ratio) or (
            rules.max_aspect_ratio is not None and ratio > rules.max_aspect_ratio
        ):
            findings.append(
                finding(
                    "MEDIA_ASPECT_RATIO",
                    "Decoded aspect ratio does not fit the destination.",
                    field,
                )
            )
        if media.duration_seconds is not None and (
            (
                rules.min_duration_seconds is not None
                and media.duration_seconds < rules.min_duration_seconds
            )
            or (
                rules.max_duration_seconds is not None
                and media.duration_seconds > rules.max_duration_seconds
            )
        ):
            findings.append(
                finding(
                    "VIDEO_DURATION", "Probed video duration does not fit the destination.", field
                )
            )
        if media.fps is not None and (
            (rules.min_fps is not None and media.fps < rules.min_fps)
            or (rules.max_fps is not None and media.fps > rules.max_fps)
        ):
            findings.append(
                finding(
                    "VIDEO_FRAME_RATE", "Probed frame rate does not fit the destination.", field
                )
            )
        if (media.width, media.height) != (
            profile.recommendation.width,
            profile.recommendation.height,
        ):
            findings.append(
                finding(
                    "EDITORIAL_DIMENSIONS",
                    f"Create a reviewed {profile.recommendation.width}×{profile.recommendation.height} variant for this placement.",
                    field,
                    revision=True,
                )
            )
    # These bounds come only from the persisted renderer, never an API payload.
    for index, bounds in text_bounds or []:
        matched = next((m for m in observations if m.index == index), None)
        if matched is None:
            findings.append(
                finding(
                    "TEXT_REGION_MEDIA_MISSING", "Text region references missing decoded media."
                )
            )
            continue
        left, top, right, bottom = profile.recommendation.safe_insets
        scale_x = matched.width / profile.recommendation.width
        scale_y = matched.height / profile.recommendation.height
        x, y, end_x, end_y = bounds
        if (
            x < left * scale_x
            or y < top * scale_y
            or end_x > matched.width - right * scale_x
            or end_y > matched.height - bottom * scale_y
            or end_x <= x
            or end_y <= y
        ):
            findings.append(
                finding(
                    "EDITORIAL_SAFE_REGION",
                    "A persisted text region falls outside the editorial safe region; review crop/overlays.",
                    f"media[{index}].text",
                    revision=True,
                )
            )


def _result(
    profile_id: str,
    caption: str,
    observations: list[MediaObservation],
    findings: list[PlatformFinding],
    *,
    expected_policy_hash: str | None,
    now: datetime | None,
    for_dispatch: bool,
    text_bounds: list[tuple[int, tuple[int, int, int, int]]] | None = None,
) -> PlatformValidation:
    instant = now or datetime.now(UTC)
    if instant.tzinfo is None:
        raise ValueError("UTC evaluation time required")
    instant = instant.astimezone(UTC)
    profile = get_profile(profile_id)
    digest = policy_hash(profile) if profile else None
    if profile is None:
        findings.append(
            finding(
                "UNKNOWN_PLATFORM_PROFILE",
                "No reviewed policy exists for this placement.",
                "profile_id",
            )
        )
    else:
        if not profile.reviewed_on <= instant.date() < profile.review_due:
            findings.append(
                finding(
                    "POLICY_REVIEW_REQUIRED",
                    "Destination rules need a source review before new validation or dispatch.",
                    "policy_version",
                )
            )
        if expected_policy_hash is not None and expected_policy_hash != digest:
            findings.append(
                finding(
                    "POLICY_CHANGED",
                    "The selected policy has changed; review the current validation.",
                    "expected_policy_hash",
                )
            )
        _evaluate(
            profile,
            observations,
            caption,
            findings,
            for_dispatch=for_dispatch,
            text_bounds=text_bounds,
        )
    status: Literal["PASS", "REVISION_REQUIRED", "BLOCKED"] = (
        "BLOCKED"
        if any(f.severity == "BLOCKED" for f in findings)
        else "REVISION_REQUIRED"
        if findings
        else "PASS"
    )
    return PlatformValidation(
        profile_id=profile_id,
        policy_version=profile.policy_version if profile else None,
        policy_hash=digest,
        evaluated_at=instant,
        status=status,
        observations=observations,
        caption_sha256=hashlib.sha256(caption.encode()).hexdigest(),
        findings=findings,
        recommendations=(profile.recommendation.guidance + profile.limitations) if profile else [],
    )


def validate_images(
    profile_id: str,
    caption: str,
    images: list[bytes],
    *,
    expected_policy_hash: str | None = None,
    now: datetime | None = None,
    for_dispatch: bool = False,
    text_bounds: list[tuple[int, tuple[int, int, int, int]]] | None = None,
) -> PlatformValidation:
    observations: list[MediaObservation] = []
    findings: list[PlatformFinding] = []
    if len(images) > 10:
        findings.append(
            finding("INSPECTION_ITEM_LIMIT", "At most ten exact media items can be inspected.")
        )
    else:
        for index, raw in enumerate(images, 1):
            try:
                observations.append(inspect_image(raw, index))
            except ValueError as exc:
                # inspect_image emits only fixed codes, never raw decoder error text.
                findings.append(
                    finding(
                        str(exc), "Image bytes failed deterministic inspection.", f"media[{index}]"
                    )
                )
    return _result(
        profile_id,
        caption,
        observations,
        findings,
        expected_policy_hash=expected_policy_hash,
        now=now,
        for_dispatch=for_dispatch,
        text_bounds=text_bounds,
    )


def validate_video(
    profile_id: str,
    caption: str,
    directory: Path,
    manifest: dict,
    *,
    expected_policy_hash: str | None = None,
    now: datetime | None = None,
    for_dispatch: bool = False,
) -> PlatformValidation:
    from app.media.files import _file, _probe, validate_final

    observations: list[MediaObservation] = []
    findings: list[PlatformFinding] = []
    try:
        raw = validate_final(directory, manifest)
        duration, metadata = _probe(_file(directory, "video.mp4"), "final")
        video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
        audio = next(s for s in metadata["streams"] if s["codec_type"] == "audio")
        observations.append(
            MediaObservation(
                index=1,
                sha256=hashlib.sha256(raw).hexdigest(),
                mime_type="video/mp4",
                size_bytes=len(raw),
                width=video["width"],
                height=video["height"],
                duration_seconds=duration,
                fps=float(Fraction(video["avg_frame_rate"])),
                video_codec=video["codec_name"],
                audio_codec=audio["codec_name"],
                inspected_by="FFPROBE_FINAL_CONTRACT",
            )
        )
    except (OSError, ValueError, KeyError, TypeError, StopIteration, ZeroDivisionError):
        findings.append(
            finding(
                "VIDEO_INSPECTION_FAILED",
                "Exact media integrity and ffprobe validation are required; declared metadata is insufficient.",
            )
        )
    return _result(
        profile_id,
        caption,
        observations,
        findings,
        expected_policy_hash=expected_policy_hash,
        now=now,
        for_dispatch=for_dispatch,
    )


def require_pass(result: PlatformValidation) -> None:
    from app.services.workflows import ConflictError

    if result.status != "PASS":
        raise ConflictError("PLATFORM_POLICY_" + result.status)
