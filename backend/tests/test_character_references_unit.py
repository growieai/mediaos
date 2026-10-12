"""No database, credentials or paid calls: private image and typed portrait contracts."""

import base64
import hashlib
import io
import json
import logging
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import PureWindowsPath
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr, ValidationError

from app.characters import files, service
from app.characters.schemas import CharacterInput, CharacterReview, GenerationPolicy
from app.media.files import MediaFileError
from app.media_providers.gemini import (
    Gemini,
    GeminiFailureMetadata,
    GeminiImageInput,
    GeminiPortraitInput,
    GeminiProviderFailure,
)
from app.media_providers.http import ProviderError
from app.observability import SafeJsonFormatter


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def raster(size=(768, 1376), fmt="PNG"):
    buffer = io.BytesIO()
    Image.new("RGB", size, (58, 84, 140)).save(buffer, fmt)
    return buffer.getvalue()


def input_data(**overrides):
    return {
        "character_config_version_id": uuid4(),
        "visual_config_version_id": uuid4(),
        "idempotency_key": "fixture-character",
        "mode": "GENERATE",
        "maximum_cost_usd": "4.20",
        **overrides,
    }


def test_character_failure_logs_only_fixed_stage_and_keeps_usage_payload_unchanged(monkeypatch):
    commands = []
    records = []
    conn = SimpleNamespace(
        begin=lambda: nullcontext(),
        execute=lambda statement, parameters: commands.append((str(statement), parameters)),
    )
    monkeypatch.setattr(service, "Repository", lambda *_args: None)
    monkeypatch.setattr(
        service.log, "warning", lambda event, *, extra: records.append((event, extra))
    )
    metadata = GeminiFailureMetadata(rejection_stage="USAGE_SCHEMA")
    failure = GeminiProviderFailure("INVALID_OUTPUT", metadata=metadata)
    job = {"id": uuid4()}
    service._fail(
        conn,
        uuid4(),
        "fixture-token-never-display",
        job,
        failure.category,
        None,
        service._provider_rejection_stage(failure),
    )
    assert len(commands) == 1
    assert commands[0][0] == "SELECT fail_character_job(:j,:category,CAST(:u AS jsonb))"
    assert commands[0][1] == {"j": job["id"], "category": "INVALID_OUTPUT", "u": None}
    event, extra = records[0]
    record = logging.LogRecord("mediaos", logging.WARNING, __file__, 1, event, (), None)
    record.__dict__.update(extra)
    rendered = SafeJsonFormatter().format(record)
    assert json.loads(rendered)["rejection_stage"] == "USAGE_SCHEMA"
    assert "fixture-token-never-display" not in rendered
    assert "provider_usage" not in extra and "metadata" not in extra


def test_character_failure_rejects_untyped_or_constructed_diagnostic_stage():
    assert service._provider_rejection_stage(ProviderError("INVALID_OUTPUT")) is None
    unsafe = GeminiFailureMetadata.model_construct(rejection_stage="never-log-this-secret")
    assert (
        service._provider_rejection_stage(GeminiProviderFailure("INVALID_OUTPUT", metadata=unsafe))
        is None
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"maximum_cost_usd": None},
        {"maximum_cost_usd": "0"},
        {"maximum_cost_usd": "1001"},
        {"image_base64": "AA=="},
        {"mode": "UPLOAD", "maximum_cost_usd": None, "image_base64": None},
        {"mode": "UPLOAD", "image_base64": "AA=="},
        {"direction": " padded"},
        {"direction": "line\nbreak"},
        {"provider_url": "https://example.test/image.png"},
    ],
)
def test_character_request_rejects_ambiguous_mode_spend_or_caller_url(changes):
    with pytest.raises(ValidationError):
        CharacterInput.model_validate(input_data(**changes))


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_import_decodes_real_raster_and_removes_metadata(fmt):
    content, width, height = files.decode(base64.b64encode(raster(fmt=fmt)).decode())
    with Image.open(io.BytesIO(content)) as picture:
        assert picture.format == "PNG"
        assert picture.size == (width, height) == (768, 1376)
        assert not picture.getexif()


def test_mobile_jpeg_orientation_is_preserved_before_metadata_removal():
    exif = Image.Exif()
    exif[274] = 6  # Stored portrait pixels require a clockwise orientation.
    original = io.BytesIO()
    Image.new("RGB", (640, 800), (58, 84, 140)).save(original, "JPEG", exif=exif)
    content, width, height = files.normalized(original.getvalue())
    assert (width, height) == (800, 640)
    with Image.open(io.BytesIO(content)) as picture:
        assert picture.size == (800, 640) and not picture.getexif()


@pytest.mark.parametrize("value", ["not/base64", "AA==", "data:image/png;base64,AA=="])
def test_import_rejects_non_raster_or_noncanonical_encoding(value):
    with pytest.raises(MediaFileError):
        files.decode(value)


@pytest.mark.parametrize("size", [(511, 768), (768, 511), (4097, 768)])
def test_portrait_bounds_fail_before_provider_or_storage(size):
    with pytest.raises(MediaFileError):
        files.normalized(raster(size))


@pytest.mark.parametrize("storage", [r"C:\media-assets", r"\\storage\media-assets"])
@pytest.mark.parametrize("root_extended", [False, True])
@pytest.mark.parametrize("child_extended", [False, True])
def test_windows_character_containment_handles_mixed_resolved_spellings(
    monkeypatch, storage, root_extended, child_extended
):
    # Model resolve() before/after long UUID directories exist, independently of the host OS.
    monkeypatch.setattr(files, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(files, "Path", PureWindowsPath)
    storage_path = PureWindowsPath(storage)
    monkeypatch.setattr(
        files, "get_settings", lambda: SimpleNamespace(media_storage_path=storage_path)
    )
    tenant, creator = uuid4(), uuid4()
    root = storage_path / "characters"
    child = root / str(tenant) / str(creator) / f"{'a' * 64}.png"
    checked = []

    def resolve_spelling(value):
        checked.append(value)
        if len(checked) == 1:
            return files._native(root) if root_extended else root
        return files._native(child) if child_extended else child

    monkeypatch.setattr(files, "_check", resolve_spelling)
    assert files.path(tenant, creator, "a" * 64) == files._native(child)
    assert checked == [root, files._native(child)]


@pytest.mark.parametrize("storage", [r"C:\media-assets", r"\\storage\media-assets"])
def test_windows_native_spelling_still_rejects_resolved_character_escape(monkeypatch, storage):
    monkeypatch.setattr(files, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(files, "Path", PureWindowsPath)
    storage_path = PureWindowsPath(storage)
    monkeypatch.setattr(
        files, "get_settings", lambda: SimpleNamespace(media_storage_path=storage_path)
    )
    root = storage_path / "characters"
    escaped = storage_path / "characters-other" / f"{'a' * 64}.png"
    checks = iter([root, files._native(escaped)])
    monkeypatch.setattr(files, "_check", lambda _: next(checks))
    with pytest.raises(MediaFileError, match="^UNSAFE_CHARACTER_PATH$"):
        files.path(uuid4(), uuid4(), "a" * 64)


def test_character_containment_retains_symlink_and_junction_rejection(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "get_settings", lambda: SimpleNamespace(media_storage_path=tmp_path))

    def unsafe_path(_):
        raise MediaFileError("UNSAFE_MEDIA_PATH")

    monkeypatch.setattr(files, "_check", unsafe_path)
    with pytest.raises(MediaFileError, match="^UNSAFE_MEDIA_PATH$"):
        files.path(uuid4(), uuid4(), "a" * 64)


def test_private_storage_is_immutable_owned_and_hash_checked(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "get_settings", lambda: SimpleNamespace(media_storage_path=tmp_path))
    tenant, other, creator = uuid4(), uuid4(), uuid4()
    content, _, _ = files.normalized(raster())
    digest = files.store(tenant, creator, content)
    assert digest == hashlib.sha256(content).hexdigest()
    assert files.store(tenant, creator, content) == digest
    assert files.load(tenant, creator, digest) == content
    with pytest.raises(MediaFileError):
        files.load(other, creator, digest)
    files.path(tenant, creator, digest).write_bytes(b"changed")
    with pytest.raises(MediaFileError):
        files.load(tenant, creator, digest)


def test_private_reference_marker_cannot_cross_owner_or_supply_any_path(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "get_settings", lambda: SimpleNamespace(media_storage_path=tmp_path))
    tenant, creator = uuid4(), uuid4()
    content, _, _ = files.normalized(raster())
    digest = files.store(tenant, creator, content)
    row = {
        "tenant_id": tenant,
        "influencer_id": creator,
        "reference_sha256": digest,
        "reference_path": f"private-characters/{tenant}/{creator}/{digest}.png",
    }
    assert files.reference_path(row).read_bytes() == content
    for changes in (
        {"tenant_id": uuid4()},
        {"influencer_id": uuid4()},
        {"reference_path": str(tmp_path / "arbitrary.png")},
    ):
        with pytest.raises(MediaFileError):
            files.reference_path({**row, **changes})


def test_identity_approval_needs_every_explicit_review_check():
    checks = {
        "original_or_authorized": True,
        "identity_matches": True,
        "adult": True,
        "no_text_or_logos": True,
    }
    for field in checks:
        with pytest.raises(ValidationError):
            CharacterReview.model_validate(
                {
                    "manifest_hash": "a" * 64,
                    "decision": "APPROVE",
                    "checks": {**checks, field: False},
                }
            )
    assert CharacterReview.model_validate(
        {"manifest_hash": "a" * 64, "decision": "REJECT", "checks": {key: False for key in checks}}
    )


@pytest.mark.parametrize("amount", ["0", "4.19", "1001"])
def test_policy_keeps_conservative_price_ceiling(amount):
    with pytest.raises(ValidationError):
        GenerationPolicy(
            image_usd_per_image=amount,
            price_reference="fixture-reviewed-model-bounds",
            price_checked_at=datetime.now(UTC),
            enabled=True,
        )


@pytest.mark.parametrize("live_enabled", [False, True])
def test_dependencies_read_persisted_json_policy_without_relaxing_live_gates(
    monkeypatch, live_enabled
):
    now = datetime.now(UTC)
    saved = {
        "character_generation_policies": [
            {
                "version": 1,
                "payload": {
                    "schema_version": 1,
                    "image_usd_per_image": "4.20",
                    "price_reference": "fixture-only reviewed reservation",
                    "price_checked_at": (now - timedelta(seconds=1)).isoformat(),
                    "enabled": True,
                },
            }
        ],
        "media_spend_policies": [
            {"version": 1, "enabled": True, "expires_at": now + timedelta(hours=1)}
        ],
    }
    repo = SimpleNamespace(all=lambda table: saved[table])
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            character_generation_live_enabled=live_enabled,
            gemini_api_key=SecretStr("fixture-only-key"),
        ),
    )
    status = service.dependencies(repo)
    assert status.import_available and status.generation_available is live_enabled
    assert status.generation_maximum_cost_usd == "4.20"
    saved["character_generation_policies"][0]["payload"]["image_usd_per_image"] = 4.2
    with pytest.raises(ValidationError):
        service.dependencies(repo)


def generated_body():
    return {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": "image/png",
                                "data": base64.b64encode(raster()).decode(),
                            }
                        }
                    ],
                },
                "finishReason": "STOP",
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 60,
            "candidatesTokenCount": 1124,
            "thoughtsTokenCount": 10,
            "totalTokenCount": 1194,
        },
        "modelVersion": "gemini-3.1-flash-image",
        "responseId": "fixture-portrait-123",
    }


def test_initial_portrait_has_no_inline_reference_and_strict_existing_parser():
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json=generated_body())

    adapter = Gemini(SecretStr("fixture-key"), transport=httpx.MockTransport(handle))
    result = adapter.generate_portrait(
        GeminiPortraitInput(prompt="Original fictional adult portrait.")
    )
    assert len(requests) == 1
    payload = json.loads(requests[0].content)
    assert payload["contents"] == [
        {"role": "user", "parts": [{"text": "Original fictional adult portrait."}]}
    ]
    assert payload["generationConfig"]["candidateCount"] == 1
    assert result.width == 768 and result.height == 1376
    assert result.usage.total_token_count == 1194
    with pytest.raises(ValidationError):
        GeminiImageInput(prompt="Cutaway still needs approved identity.")


def test_portrait_generation_never_retries_a_paid_timeout():
    calls = []

    def handle(request):
        calls.append(request)
        raise httpx.ReadTimeout("fixture interruption")

    adapter = Gemini(SecretStr("fixture-key"), transport=httpx.MockTransport(handle))
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate_portrait(GeminiPortraitInput(prompt="Original fictional adult portrait."))
    assert failure.value.category == "UNKNOWN_OUTCOME"
    assert len(calls) == 1


def test_malformed_portrait_provider_structure_rejected():
    adapter = Gemini(
        SecretStr("fixture-key"),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json={"image": "hallucinated"})
        ),
    )
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate_portrait(GeminiPortraitInput(prompt="Original fictional adult portrait."))
    assert failure.value.category == "GENERATION_FAILED"


def test_prompt_uses_current_typed_identity_without_inferred_demographics():
    from app.config import REPO_ROOT

    data = json.loads((REPO_ROOT / "characters/sofia/runtime.json").read_text(encoding="utf-8-sig"))
    data["character_presentation"] = "MASCULINE"
    prompt = service._parameters({"character": data, "direction": "Modern studio styling."}).prompt
    assert '"character_presentation": "MASCULINE"' in prompt
    assert "do not infer ethnicity" in prompt
    assert "Modern studio styling." in prompt
