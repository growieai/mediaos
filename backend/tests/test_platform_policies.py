"""Offline destination preflight: real image bytes, never live social publication."""

import io
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import Context, authenticated
from app.platforms.profiles import get_profile, policy_hash, profiles
from app.platforms.routes import router
from app.platforms.schemas import ValidateMediaInput
from app.platforms.validation import require_pass, validate_images, validate_video
from app.services.workflows import ConflictError

NOW = datetime(2026, 9, 29, tzinfo=UTC)


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def image(width=1080, height=1350, fmt="JPEG", mode="RGB"):
    output = io.BytesIO()
    Image.new(mode, (width, height), "red").save(output, fmt)
    return output.getvalue()


def validate(images=None, caption="Created with AI. A sourced story.", **kwargs):
    return validate_images(
        "instagram.carousel", caption, [image()] if images is None else images, now=NOW, **kwargs
    )


def codes(result):
    return {finding.code for finding in result.findings}


def test_decodes_exact_delivery_bytes_and_never_grants_publication():
    result = validate()
    assert result.status == "PASS"
    assert result.observations[0].width == 1080
    assert result.observations[0].height == 1350
    assert result.observations[0].inspected_by == "PILLOW_DECODE"
    assert not result.publication_authorized
    assert not result.network_performed
    assert result.provider == "deterministic"
    assert result.model_cost_usd == 0


def test_policy_hash_is_stable_and_callers_cannot_mutate_global_policy():
    original = get_profile("instagram.carousel")
    assert original is not None
    digest = policy_hash(original)
    original.constraints.max_items = 99
    again = get_profile("instagram.carousel")
    assert again is not None
    assert again.constraints.max_items == 10
    assert policy_hash(again) == digest


@pytest.mark.parametrize(
    "raw",
    [b"", b"pretend JPEG", image()[:-100], b"%PDF-1.4"],
    ids=["empty", "fake-jpeg", "truncated", "pdf"],
)
def test_corrupt_or_spoofed_image_cannot_pass(raw):
    result = validate([raw])
    assert result.status == "BLOCKED"
    with pytest.raises(ConflictError, match="PLATFORM_POLICY_BLOCKED"):
        require_pass(result)


def test_mime_is_decoded_not_filename_or_caller_metadata():
    assert "MEDIA_MIME" in codes(validate([image(fmt="PNG")]))


def test_cmyk_jpeg_is_not_silently_color_shifted():
    assert "RGB_JPEG_REQUIRED" in codes(validate([image(mode="CMYK")]))


def test_orientation_metadata_requires_new_reviewed_export():
    buffer = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (1080, 1350)).save(buffer, "JPEG", exif=exif)
    assert "IMAGE_ORIENTATION_NOT_NORMALIZED" in codes(validate([buffer.getvalue()]))


def test_animation_cannot_masquerade_as_static_image():
    buffer = io.BytesIO()
    Image.new("RGB", (100, 100), "red").save(
        buffer, "GIF", save_all=True, append_images=[Image.new("RGB", (100, 100), "blue")]
    )
    result = validate_images("x.images", "AI-created", [buffer.getvalue()], now=NOW)
    assert result.status == "BLOCKED"
    assert "ANIMATED_IMAGE_NOT_SUPPORTED" in codes(result)


def test_carousel_consistency_and_count_are_hard_rules():
    assert "CAROUSEL_DIMENSION_MISMATCH" in codes(validate([image(), image(1080, 1080)]))
    assert "MEDIA_COUNT" in codes(validate([]))
    assert "INSPECTION_ITEM_LIMIT" in codes(validate([image()] * 11))


def test_caption_limit_and_required_caption():
    assert "CAPTION_TOO_LONG" in codes(validate(caption="a" * 2201))
    assert "CAPTION_REQUIRED" in codes(validate(caption=" "))


def test_file_size_is_actual_byte_count():
    # JPEG permits trailing bytes, so decoder success must not bypass the size rule.
    raw = image()
    assert "MEDIA_FILE_SIZE" in codes(validate([raw + b"\0" * (8_000_001 - len(raw))]))


def test_design_dimensions_are_distinct_from_hard_api_constraints():
    result = validate([image(1080, 1080)])
    assert result.status == "REVISION_REQUIRED"
    assert codes(result) == {"EDITORIAL_DIMENSIONS"}
    assert result.observations[0].height == 1080


def test_renderer_regions_support_safe_crop_advice_without_pixel_ocr_claims():
    assert validate(text_bounds=[(1, (72, 1198, 1008, 1296))]).status == "PASS"
    assert validate(text_bounds=[(1, (72, 1222, 1008, 1304))]).status == "PASS"
    assert "EDITORIAL_SAFE_REGION" in codes(validate(text_bounds=[(1, (72, 1222, 1008, 1305))]))
    result = validate(text_bounds=[(1, (0, 0, 100, 100))])
    assert result.status == "REVISION_REQUIRED"
    assert "EDITORIAL_SAFE_REGION" in codes(result)


def test_unknown_destination_is_blocked():
    result = validate_images("invented.social", "AI", [image()], now=NOW, for_dispatch=True)
    assert result.status == "BLOCKED"
    assert "UNKNOWN_PLATFORM_PROFILE" in codes(result)


@pytest.mark.parametrize(
    "instant",
    [
        datetime(2026, 9, 28, tzinfo=UTC),
        datetime(2026, 12, 28, tzinfo=UTC),
        datetime(2027, 1, 1, tzinfo=UTC),
    ],
)
def test_unreviewed_or_expired_rules_fail_closed(instant):
    result = validate_images("instagram.carousel", "AI", [image()], now=instant, for_dispatch=True)
    assert "POLICY_REVIEW_REQUIRED" in codes(result)
    assert result.status == "BLOCKED"


def test_stale_frontend_policy_hash_is_rejected():
    assert "POLICY_CHANGED" in codes(validate(expected_policy_hash="0" * 64))


def test_deferred_transport_cannot_become_dispatchable_from_valid_media():
    raw = image(1200, 675)
    preview = validate_images("x.images", "AI", [raw], now=NOW)
    assert preview.status == "PASS"
    assert not preview.publication_authorized
    dispatch = validate_images("x.images", "AI", [raw], now=NOW, for_dispatch=True)
    assert dispatch.status == "BLOCKED"
    assert "CONNECTOR_DEFERRED" in codes(dispatch)


def test_x_number_of_photos_and_linkedin_single_image_are_not_ig_carousel_rules():
    assert "MEDIA_COUNT" in codes(
        validate_images("x.images", "AI", [image(1200, 675)] * 5, now=NOW)
    )
    assert "MEDIA_COUNT" in codes(
        validate_images("linkedin.image", "AI", [image(1080, 1080)] * 2, now=NOW)
    )


def test_video_requires_real_final_artifact_and_ffprobe(tmp_path):
    result = validate_video(
        "youtube.shorts",
        "AI",
        tmp_path,
        {"duration_seconds": 10, "width": 1080, "height": 1920},
        now=NOW,
    )
    assert result.status == "BLOCKED"
    assert "VIDEO_INSPECTION_FAILED" in codes(result)
    assert result.observations == []


@pytest.mark.parametrize("duration,status", [(179.0, "PASS"), (180.0, "PASS"), (180.1, "BLOCKED")])
def test_video_limits_use_probed_values_not_manifest_claims(
    monkeypatch, tmp_path, duration, status
):
    from app.media import files

    monkeypatch.setattr(
        files, "validate_final", lambda path, manifest: b"already-integrity-checked-fixture-video"
    )
    monkeypatch.setattr(
        files,
        "_probe",
        lambda path, kind: (
            duration,
            {
                "streams": [
                    {
                        "codec_type": "video",
                        "codec_name": "h264",
                        "width": 1080,
                        "height": 1920,
                        "avg_frame_rate": "24/1",
                    },
                    {"codec_type": "audio", "codec_name": "aac"},
                ]
            },
        ),
    )
    result = validate_video("youtube.shorts", "AI", tmp_path, {"duration_seconds": 1}, now=NOW)
    assert result.status == status
    assert result.observations[0].duration_seconds == duration


def test_no_video_profile_can_treat_image_as_probed_video():
    result = validate_images("youtube.shorts", "AI", [image(1080, 1920)], now=NOW)
    assert "MEDIA_KIND_MISMATCH" in codes(result)


def test_request_rejects_paths_metadata_and_multiple_artifacts():
    base = {"profile_id": "instagram.carousel", "render_run_id": uuid4()}
    for extra in (
        {"path": "C:/secrets"},
        {"width": 1080},
        {"media_run_id": uuid4()},
        {"tenant_id": uuid4()},
    ):
        with pytest.raises(ValueError):
            ValidateMediaInput(**base, **extra)
    with pytest.raises(ValueError):
        ValidateMediaInput(profile_id="instagram.carousel")


def test_profile_sources_and_capabilities_are_honest():
    records = profiles()
    assert len(records) == 6
    assert all(p.sources and p.review_due > p.reviewed_on for p in records)
    ig = next(p for p in records if p.profile_id == "instagram.carousel")
    assert ig.api_verification == "PARTIAL"
    assert ig.constraints.basis == "EXISTING_APPLICATION_CONTRACT"
    assert all(p.capability == "DEFERRED" for p in records if p.profile_id != "instagram.carousel")


def test_api_exposes_typed_catalog_and_uses_authenticated_tenant(monkeypatch):
    from app.platforms import service

    app = FastAPI()
    app.include_router(router)
    context = Context(uuid4(), "a" * 32)
    app.dependency_overrides[authenticated] = lambda: context
    seen = []

    def check_owned(tenant, token, request):
        seen.append((tenant, token, request))
        return validate()

    monkeypatch.setattr(service, "validate_owned", check_owned)
    client = TestClient(app)
    catalog = client.get("/v1/platforms/profiles")
    assert catalog.status_code == 200
    assert len(catalog.json()["profiles"]) == 6
    assert not catalog.json()["publication_authorized"]
    response = client.post(
        "/v1/platforms/validate",
        json={"profile_id": "instagram.carousel", "render_run_id": str(uuid4())},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "PASS"
    assert seen[0][:2] == (context.tenant, context.token)
    assert (
        client.post(
            "/v1/platforms/validate", json={"profile_id": "x.images", "path": "/tmp/image"}
        ).status_code
        == 422
    )
