"""Offline checks for paid visual boundaries, exact inputs, and review decisions."""

import base64
import io
import json
from contextlib import nullcontext
from copy import deepcopy
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from PIL import Image
from pydantic import SecretStr, ValidationError

from app.generated_visuals import service
from app.generated_visuals.schemas import Review, Scene, VisualProfile, VisualRequest
from app.media import files as media_files
from app.media_providers.gemini import (
    GEMINI_IMAGE_MODEL,
    GeminiFailureMetadata,
    GeminiImageResult,
    GeminiProviderFailure,
    GeminiUsage,
)
from app.media_providers.http import ProviderError
from app.services.workflows import ConflictError


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def image_bytes(size=(768, 1376)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (30, 90, 150)).save(buffer, "PNG")
    return buffer.getvalue()


def run(status="CREATED", blocks=("hook",)):
    return {
        "id": uuid4(),
        "media_run_id": uuid4(),
        "profile_id": uuid4(),
        "workflow_run_id": uuid4(),
        "status": status,
        "visual_config_version_id": uuid4(),
        "input_hash": "a" * 64,
        "request": {
            "shots": [{"block_id": block, "direction": "Fictional office"} for block in blocks]
        },
    }


def job(stage, *, block="hook", status="SUCCEEDED", attempt=1, **changes):
    return {
        "id": uuid4(),
        "workflow_run_id": uuid4(),
        "skill_run_id": uuid4(),
        "stage": stage,
        "block_id": block,
        "status": status,
        "attempt": attempt,
        "retry_at": None,
        "ended_at": datetime.now(UTC) - timedelta(minutes=20),
        "result": {},
        "input": {"model": GEMINI_IMAGE_MODEL},
        **changes,
    }


@pytest.mark.parametrize("state", sorted(service.HOLD))
def test_review_terminal_and_unknown_states_cannot_select_another_paid_job(state):
    assert service._next(run(state), []) is None


def test_two_scenes_finish_exact_image_selection_before_image_review():
    row = run(blocks=("hook", "detail"))
    previous = [job("IMAGE_GENERATE", block="hook")]
    assert service._next(row, previous) == ("detail", "IMAGE_GENERATE", None)
    previous.append(job("IMAGE_GENERATE", block="detail"))
    assert service._next(row, previous) is None


def test_poll_selection_respects_latest_attempt_cooldown_and_completion():
    row = run("GENERATING_VIDEO")
    ended = datetime(2026, 10, 1, tzinfo=UTC)
    previous = [job("IMAGE_UPLOAD"), job("VIDEO_SUBMIT", ended_at=ended)]
    assert service._next(row, previous) == ("hook", "VIDEO_POLL", ended + timedelta(seconds=5))
    older = job("VIDEO_POLL", attempt=1, ended_at=ended, result={"status": "RUNNING"})
    latest = job("VIDEO_POLL", attempt=3, ended_at=ended, result={"status": "RUNNING"})
    # Storage ordering must not shorten a newer attempt's cooldown.
    previous.extend([latest, older])
    assert service._next(row, previous) == ("hook", "VIDEO_POLL", ended + timedelta(seconds=20))
    retry_at = ended + timedelta(minutes=10)
    previous.append(job("VIDEO_POLL", status="FAILED", attempt=4, retry_at=retry_at))
    assert service._next(row, previous) == ("hook", "VIDEO_POLL", retry_at)
    previous.append(job("VIDEO_POLL", attempt=5, result={"status": "COMPLETED"}))
    assert service._next(row, previous) == ("hook", "VIDEO_VALIDATE", None)


def test_video_submission_waits_for_upload_of_the_same_selected_scene():
    row = run("GENERATING_VIDEO", blocks=("hook", "detail"))
    assert service._next(row, [job("IMAGE_UPLOAD", block="detail")]) == (
        "hook",
        "IMAGE_UPLOAD",
        None,
    )
    assert service._next(row, [job("IMAGE_UPLOAD")]) == ("hook", "VIDEO_SUBMIT", None)


@pytest.mark.parametrize(
    "usage,expected",
    [
        (None, (None, None, None)),
        (GeminiUsage(prompt_token_count=40), (40, None, None)),
        (GeminiUsage(candidates_token_count=1120), (None, None, None)),
        (GeminiUsage(thoughts_token_count=10), (None, None, None)),
        (GeminiUsage(candidates_token_count=0, thoughts_token_count=0), (None, 0, None)),
        (
            GeminiUsage(
                prompt_token_count=40,
                candidates_token_count=1120,
                thoughts_token_count=10,
                total_token_count=1170,
            ),
            (40, 1130, 1170),
        ),
    ],
)
def test_partial_usage_keeps_unknown_counters_unknown(usage, expected):
    output = service._usage(usage, GEMINI_IMAGE_MODEL)
    assert (
        tuple(output[key] for key in ("input_tokens", "output_tokens", "total_tokens")) == expected
    )
    assert output["model"] == GEMINI_IMAGE_MODEL


def test_usage_preserves_modalities_and_only_bounded_provider_failure_reasons():
    usage = GeminiUsage.model_validate(
        {
            "promptTokenCount": 40,
            "promptTokensDetails": [
                {"modality": "TEXT", "tokenCount": 10},
                {"modality": "IMAGE", "tokenCount": 30},
            ],
        }
    )
    result = service._usage(
        usage,
        GEMINI_IMAGE_MODEL,
        SimpleNamespace(finish_reason="IMAGE_SAFETY", block_reason="secret https://diagnostic"),
    )
    assert result["finish_reason"] == "IMAGE_SAFETY"
    assert "block_reason" not in result
    assert result["usage_token_details"] == [
        {"direction": "INPUT", "modality": "TEXT", "token_count": 10},
        {"direction": "INPUT", "modality": "IMAGE", "token_count": 30},
    ]


class ExecutionHarness:
    """Simulate persisted checkpoints without connecting to the shared test database."""

    def __init__(self, monkeypatch, tmp_path, row, jobs=(), *, enabled=False):
        self.row, self.jobs = row, list(jobs)
        self.sql, self.reservations, self.invocations, self.failures, self.finishes = (
            [],
            [],
            [],
            [],
            [],
        )
        self.connection = self
        self.tenant_id = uuid4()
        self.saved_receipt = None
        self.capacity_checks = []
        self.reference = (image_bytes((24, 40)), "image/png")
        self.character_payload = {
            "persona": "Exact fixture character",
            "visual_policy": "No claims",
        }
        self.script = {
            "schema_version": 2,
            "text": "Exact approved narration.\nIdentidad virtual creada con IA.",
            "shots": [
                {
                    "block_id": scene["block_id"],
                    "kind": "PRESENTER",
                    "text": "Exact approved narration.",
                }
                for scene in row["request"]["shots"]
            ],
        }
        self.influencer_version_id, self.character_config_version_id = uuid4(), uuid4()
        self.path = tmp_path
        self.available = {
            "gemini_configured": True,
            "higgsfield_configured": True,
            "upload_hosts_configured": True,
            "public_hosts_configured": True,
            "output_hosts_configured": True,
        }
        monkeypatch.setattr(service, "Repository", lambda *_: self)
        monkeypatch.setattr(service, "engine", lambda: self)
        monkeypatch.setattr(
            service,
            "get_settings",
            lambda: SimpleNamespace(
                generated_visual_live_enabled=enabled,
            ),
        )
        monkeypatch.setattr(service, "dependencies", lambda: self.available)
        monkeypatch.setattr(service, "_check_capacity", self.check_capacity)
        monkeypatch.setattr(service.files, "directory", lambda *args: tmp_path)
        monkeypatch.setattr(service, "visual_config", lambda _: ({}, "exact-reference"))
        monkeypatch.setattr(service, "_portrait", lambda *args: self.reference)
        monkeypatch.setattr(service, "details", lambda *_: {"status": self.row["status"]})
        monkeypatch.setattr(service, "_receipt", lambda *args: self.saved_receipt)
        monkeypatch.setattr(service, "_invoke", self.invoke)
        monkeypatch.setattr(service, "_fail", self.fail)
        monkeypatch.setattr(service, "_finish", self.finish)

    def connect(self):
        return nullcontext(self)

    def begin(self):
        return nullcontext(self)

    def in_transaction(self):
        return False

    def require(self, role):
        assert role == "OPERATOR"

    def execute(self, statement, parameters):
        statement = str(statement)
        self.sql.append(statement)
        if "reserve_generated_visual_job" in statement:
            self.reservations.append(parameters)
            reserved = job(parameters["s"], block=parameters["b"], status="RUNNING")
            self.jobs.append(reserved)
            return SimpleNamespace(scalar_one=lambda: reserved["id"])
        return SimpleNamespace(scalar_one=lambda: True)

    def one(self, table, **filters):
        if table == "generated_visual_runs":
            return self.row
        if table == "visual_config_versions":
            return {"reference_sha256": "b" * 64}
        if table == "media_runs":
            assert filters["id"] == self.row["media_run_id"]
            return {"script": self.script}
        if table == "generated_visual_profiles":
            assert filters["id"] == self.row["profile_id"]
            return {"payload": {"image_model": GEMINI_IMAGE_MODEL}}
        if table == "workflow_runs":
            assert filters["id"] == self.row["workflow_run_id"]
            return {"influencer_version_id": self.influencer_version_id}
        if table == "influencer_versions":
            assert filters["id"] == self.influencer_version_id
            return {"character_config_version_id": self.character_config_version_id}
        if table == "character_config_versions":
            assert filters["id"] == self.character_config_version_id
            return {"payload": self.character_payload}
        assert table == "generated_visual_jobs"
        return next(item for item in self.jobs if item["id"] == filters["id"])

    def all(self, table, **filters):
        assert table == "generated_visual_jobs"
        return self.jobs

    def invoke(self, *args):
        self.invocations.append(args)
        raise AssertionError("This test must stop before any provider call")

    def check_capacity(self):
        self.capacity_checks.append("read-only-model-metadata")
        return SimpleNamespace(input_token_limit=65536, output_token_limit=65536)

    def fail(self, conn, tenant, token, item, category, **metadata):
        self.failures.append((category, metadata))
        item["status"] = "UNKNOWN_OUTCOME" if metadata.get("unknown") else "FAILED"
        self.row["status"] = item["status"]

    def finish(self, conn, tenant, token, item, result):
        self.finishes.append(result)
        item["status"] = "SUCCEEDED"
        self.row["status"] = "IMAGE_REVIEW"

    def execute_run(self, **options):
        return service.execute(self.tenant_id, "fixture-session", self.row["id"], **options)


@pytest.mark.parametrize(
    "row,jobs",
    [
        (run(), []),
        (run("GENERATING_VIDEO"), [job("IMAGE_UPLOAD")]),
    ],
)
def test_disabled_paid_generation_cannot_reserve_or_contact_provider(
    monkeypatch, tmp_path, row, jobs
):
    harness = ExecutionHarness(monkeypatch, tmp_path, row, jobs)
    with pytest.raises(ConflictError, match="disabled"):
        harness.execute_run()
    assert harness.reservations == harness.invocations == []
    assert harness.capacity_checks == []
    assert any("pg_advisory_unlock" in query for query in harness.sql)


def test_free_resume_rejects_paid_submission_even_when_live_is_enabled(monkeypatch, tmp_path):
    harness = ExecutionHarness(
        monkeypatch,
        tmp_path,
        run("GENERATING_VIDEO"),
        [job("IMAGE_UPLOAD")],
        enabled=True,
    )
    with pytest.raises(ConflictError, match="Free resume"):
        harness.execute_run(free_only=True)
    assert harness.reservations == harness.invocations == []
    assert harness.capacity_checks == []


def test_unsupported_model_capacity_is_rejected_before_any_spend_reservation(monkeypatch, tmp_path):
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)

    def capacity_exceeds_reservation():
        harness.capacity_checks.append("read-only-model-metadata")
        raise GeminiProviderFailure("MODEL_CAPACITY_UNSUPPORTED")

    monkeypatch.setattr(service, "_check_capacity", capacity_exceeds_reservation)
    with pytest.raises(ConflictError, match="capacity"):
        harness.execute_run()
    assert harness.capacity_checks == ["read-only-model-metadata"]
    assert harness.reservations == harness.invocations == []


def test_truncated_approved_jpeg_fails_before_capacity_spend_or_unknown_job(monkeypatch, tmp_path):
    stream = io.BytesIO()
    Image.new("RGB", (24, 40), "blue").save(stream, "JPEG")
    portrait = stream.getvalue()[:-2]
    with Image.open(io.BytesIO(portrait)) as picture:
        picture.verify()  # The old preflight accepted this intact JPEG header.
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    harness.reference = (portrait, "image/jpeg")
    with pytest.raises(ConflictError, match="before paid generation"):
        harness.execute_run()
    assert harness.row["status"] == "CREATED"
    assert (
        harness.capacity_checks
        == harness.reservations
        == harness.invocations
        == harness.failures
        == []
    )


@pytest.mark.parametrize("stage", ["IMAGE_GENERATE", "VIDEO_SUBMIT"])
def test_animated_portrait_is_rejected_before_any_paid_stage_reservation(
    monkeypatch, tmp_path, stage
):
    stream = io.BytesIO()
    Image.new("RGB", (24, 40), "blue").save(
        stream,
        "PNG",
        save_all=True,
        append_images=[Image.new("RGB", (24, 40), "red")],
        duration=100,
    )
    row = run() if stage == "IMAGE_GENERATE" else run("IMAGE_APPROVED")
    jobs = [] if stage == "IMAGE_GENERATE" else [job("IMAGE_UPLOAD")]
    harness = ExecutionHarness(monkeypatch, tmp_path, row, jobs, enabled=True)
    harness.reference = (stream.getvalue(), "image/png")
    with pytest.raises(ConflictError, match="before paid generation"):
        harness.execute_run()
    assert (
        harness.capacity_checks
        == harness.reservations
        == harness.invocations
        == harness.failures
        == []
    )


def test_complete_pinned_character_and_script_cannot_be_truncated_to_fit_before_reservation(
    monkeypatch, tmp_path
):
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    exact_character = "Exact canonical character and visual policy.\n" * 1500
    exact_script = "Exact approved factual narration.\n" * 300
    harness.character_payload["canonical_character"] = exact_character
    harness.script["text"] = exact_script
    with pytest.raises(ConflictError, match="complete pinned character"):
        harness.execute_run()
    assert harness.character_payload["canonical_character"] == exact_character
    assert harness.script["text"] == exact_script
    assert (
        harness.capacity_checks
        == harness.reservations
        == harness.invocations
        == harness.failures
        == []
    )


def test_base64_expansion_of_valid_native_reference_is_bounded_before_capacity_or_reservation(
    monkeypatch, tmp_path
):
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    native = image_bytes((24, 40))
    # Pillow accepts this image without changing the pinned bytes. Its wire size,
    # including the original trailing bytes, exceeds20MB despite a <20MB native file.
    portrait = native + b"\0" * (15_000_000 - len(native))
    with Image.open(io.BytesIO(portrait)) as picture:
        picture.load()
    harness.reference = (portrait, "image/png")
    with pytest.raises(ConflictError, match="before paid generation"):
        harness.execute_run()
    assert (
        harness.capacity_checks
        == harness.reservations
        == harness.invocations
        == harness.failures
        == []
    )


def test_request_bound_counts_complete_utf8_prompt_and_native_reference(monkeypatch):
    reference = (image_bytes((24, 40)), "image/png")
    direction, context = "Fictional office", {"character": "á🙂" * 200, "script": "Exact narration"}
    parameters = service._image_parameters(direction, context, reference, GEMINI_IMAGE_MODEL)
    inline = {
        "mimeType": "image/png",
        "data": base64.b64encode(reference[0]).decode("ascii"),
    }
    exact_wire = {
        "contents": [
            {"role": "user", "parts": [{"text": parameters.prompt}, {"inlineData": inline}]}
        ],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "candidateCount": 1,
            "maxOutputTokens": 4096,
            "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"},
        },
    }
    wire_size = len(
        json.dumps(exact_wire, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    )
    monkeypatch.setattr(service, "MAX_REQUEST_BYTES", wire_size)
    assert (
        service._image_parameters(direction, context, reference, GEMINI_IMAGE_MODEL).prompt
        == parameters.prompt
    )
    monkeypatch.setattr(service, "MAX_REQUEST_BYTES", wire_size - 1)
    with pytest.raises(GeminiProviderFailure, match="INVALID_REQUEST"):
        service._image_parameters(direction, context, reference, GEMINI_IMAGE_MODEL)


def test_preflight_checks_exact_owned_pinned_sources_used_by_paid_request(monkeypatch, tmp_path):
    actual_invoke = service._invoke
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    harness.character_payload["canonical_character"] = "Exact identity.\n" * 500
    source_character, source_script = deepcopy(harness.character_payload), deepcopy(harness.script)
    parameters = []
    original_parameters = service._image_parameters

    def capture(*args):
        value = original_parameters(*args)
        parameters.append(value)
        return value

    monkeypatch.setattr(service, "_image_parameters", capture)
    service._preflight_image(harness, harness.row, "hook", harness.reference)
    context = json.loads(parameters[0].prompt.split("\nPinned context:\n")[1])
    assert context["character"] == source_character
    assert context["script"] == source_script
    assert context["shot"] == source_script["shots"][0]
    generated = []

    class FixtureGemini:
        def __init__(self, key):
            pass

        def generate(self, value):
            generated.append(value)
            return GeminiImageResult(
                image=image_bytes(),
                mime_type="image/png",
                width=768,
                height=1376,
                usage=GeminiUsage(
                    prompt_token_count=90, candidates_token_count=1120, total_token_count=1210
                ),
                model_version=GEMINI_IMAGE_MODEL,
                response_id="fixture-response",
            )

    monkeypatch.setattr(service, "Gemini", FixtureGemini)
    monkeypatch.setattr(
        service, "get_settings", lambda: SimpleNamespace(gemini_api_key=SecretStr("fixture-secret"))
    )
    actual_invoke(
        harness.tenant_id,
        harness.row,
        job(
            "IMAGE_GENERATE",
            input={
                "direction": "Fictional office",
                "prompt_context": context,
                "model": GEMINI_IMAGE_MODEL,
            },
        ),
        harness.reference,
    )
    assert generated[0].prompt == parameters[0].prompt
    assert generated[0].reference_image == harness.reference[0]
    assert len(generated[0].prompt) > 4000
    assert harness.character_payload == source_character and harness.script == source_script


def test_invalid_actual_generation_request_is_known_and_never_sent(monkeypatch, tmp_path):
    calls = []

    class FixtureGemini:
        def __init__(self, key):
            pass

        def generate(self, value):
            calls.append(value)
            raise AssertionError("Invalid local input must never reach a paid POST")

    monkeypatch.setattr(service, "Gemini", FixtureGemini)
    monkeypatch.setattr(
        service, "get_settings", lambda: SimpleNamespace(gemini_api_key=SecretStr("fixture-secret"))
    )
    monkeypatch.setattr(service.files, "directory", lambda *args: tmp_path)
    with pytest.raises(GeminiProviderFailure, match="INVALID_REQUEST") as error:
        service._invoke(
            uuid4(),
            run(),
            job(
                "IMAGE_GENERATE",
                input={
                    "direction": "Fictional office",
                    "prompt_context": {"script": "x" * 64_001},
                    "model": GEMINI_IMAGE_MODEL,
                },
            ),
            (image_bytes((24, 40)), "image/png"),
        )
    assert error.value.category != "UNKNOWN_OUTCOME"
    assert calls == []


def test_future_poll_cooldown_stops_before_reservation_or_provider(monkeypatch, tmp_path):
    harness = ExecutionHarness(
        monkeypatch,
        tmp_path,
        run("GENERATING_VIDEO"),
        [job("IMAGE_UPLOAD"), job("VIDEO_SUBMIT", ended_at=datetime.now(UTC))],
    )
    assert harness.execute_run(free_only=True)["status"] == "GENERATING_VIDEO"
    assert harness.reservations == harness.invocations == []


@pytest.mark.parametrize("missing", ["gemini_configured"])
def test_unconfigured_paid_dependency_cannot_reserve(monkeypatch, tmp_path, missing):
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    harness.available[missing] = False
    with pytest.raises(ConflictError, match="Configure"):
        harness.execute_run()
    assert harness.reservations == harness.invocations == []


@pytest.mark.parametrize("stage", ["IMAGE_GENERATE", "VIDEO_SUBMIT"])
def test_interrupted_paid_receipt_missing_is_held_unknown_without_resubmission(
    monkeypatch, tmp_path, stage
):
    harness = ExecutionHarness(
        monkeypatch,
        tmp_path,
        run(),
        [job(stage, status="RUNNING")],
    )
    assert harness.execute_run()["status"] == "UNKNOWN_OUTCOME"
    assert harness.failures == [
        ("PROCESS_INTERRUPTED", {"retryable": False, "unknown": True}),
    ]
    assert harness.reservations == harness.invocations == harness.finishes == []


@pytest.mark.parametrize("stage", sorted(service.FREE))
def test_interrupted_free_checkpoint_is_retryable_without_paid_replay(monkeypatch, tmp_path, stage):
    harness = ExecutionHarness(
        monkeypatch,
        tmp_path,
        run(),
        [job(stage, status="RUNNING")],
    )
    harness.execute_run(free_only=True)
    assert harness.failures == [
        ("PROCESS_INTERRUPTED", {"retryable": True, "unknown": False}),
    ]
    assert harness.reservations == harness.invocations == []


def test_saved_image_receipt_must_pass_local_integrity_before_finishing(monkeypatch, tmp_path):
    harness = ExecutionHarness(
        monkeypatch,
        tmp_path,
        run(),
        [job("IMAGE_GENERATE", status="RUNNING")],
    )
    harness.saved_receipt = {"image_sha256": "c" * 64}

    def corrupt(*args):
        raise media_files.MediaFileError("MEDIA_INTEGRITY_FAILED")

    monkeypatch.setattr(service.files, "image", corrupt)
    harness.execute_run()
    assert harness.finishes == []
    assert harness.failures[0][1]["unknown"] is True


def test_provider_moderation_failure_persists_partial_usage_without_zero_fill(
    monkeypatch, tmp_path
):
    harness = ExecutionHarness(monkeypatch, tmp_path, run(), enabled=True)
    usage = GeminiUsage(prompt_token_count=87)

    def blocked(*args):
        raise GeminiProviderFailure(
            "MODERATION_BLOCKED",
            metadata=GeminiFailureMetadata(usage=usage, block_reason="SAFETY"),
        )

    monkeypatch.setattr(service, "_invoke", blocked)
    harness.execute_run()
    assert len(harness.reservations) == 1
    category, metadata = harness.failures[0]
    assert category == "MODERATION_BLOCKED"
    assert metadata["retryable"] is False
    assert metadata["usage"] == {
        "input_tokens": 87,
        "output_tokens": None,
        "total_tokens": None,
        "model": GEMINI_IMAGE_MODEL,
        "block_reason": "SAFETY",
    }


def test_gemini_prompt_uses_exact_pinned_script_character_and_approved_portrait(
    monkeypatch, tmp_path
):
    context = {
        "canonical_character": "Exact character and visual policy.\n" * 450,
        "script": {
            "text": "Requisitos exactos y aprobados.\nIdentidad virtual creada con IA.",
            "blocks": [{"block_id": "hook", "text": "Requisitos exactos y aprobados."}],
        },
        "render_payload_hash": "e" * 64,
    }
    original_context = deepcopy(context)
    reference = image_bytes((24, 40))
    calls = []
    usage = GeminiUsage(
        prompt_token_count=90,
        candidates_token_count=1120,
        thoughts_token_count=10,
        total_token_count=1220,
    )

    class FixtureGemini:
        def __init__(self, key):
            assert isinstance(key, SecretStr)

        def generate(self, value):
            calls.append(value)
            return GeminiImageResult(
                image=image_bytes(),
                mime_type="image/png",
                width=768,
                height=1376,
                usage=usage,
                model_version=GEMINI_IMAGE_MODEL,
                response_id="fixture-image-response",
            )

    monkeypatch.setattr(service, "Gemini", FixtureGemini)
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key=SecretStr("fixture-secret"),
        ),
    )
    monkeypatch.setattr(service.files, "directory", lambda *args: tmp_path)
    item = job(
        "IMAGE_GENERATE",
        input={
            "model": GEMINI_IMAGE_MODEL,
            "direction": "A fictional office without claims, documents or text.",
            "prompt_context": context,
        },
    )
    result = service._invoke(uuid4(), run(), item, (reference, "image/png"))
    value = calls[0]
    assert value.reference_image == reference
    assert value.reference_mime_type == "image/png"
    assert (value.model, value.aspect_ratio, value.image_size, value.max_output_tokens) == (
        GEMINI_IMAGE_MODEL,
        "9:16",
        "1K",
        4096,
    )
    assert len(value.prompt) > 4000
    assert json.loads(value.prompt.split("\nPinned context:\n")[1]) == original_context
    assert context == original_context
    assert "never evidence of real events or results" in value.prompt
    assert "caption/disclosure overlays" in value.prompt
    assert result["image_sha256"] == media_files._hash(image_bytes())
    assert result["provider_usage"]["output_tokens"] == 1130


def test_invalid_native_image_retains_paid_provider_usage(monkeypatch, tmp_path):
    usage = GeminiUsage(prompt_token_count=90, candidates_token_count=1120, total_token_count=1210)

    class FixtureGemini:
        def __init__(self, key):
            pass

        def generate(self, value):
            return GeminiImageResult(
                image=image_bytes((64, 64)),
                mime_type="image/png",
                width=64,
                height=64,
                usage=usage,
                model_version=GEMINI_IMAGE_MODEL,
                response_id="fixture-response",
            )

    monkeypatch.setattr(service, "Gemini", FixtureGemini)
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key=SecretStr("fixture-secret"),
        ),
    )
    monkeypatch.setattr(service.files, "directory", lambda *args: tmp_path)
    item = job(
        "IMAGE_GENERATE",
        input={
            "model": GEMINI_IMAGE_MODEL,
            "direction": "Fictional office",
            "prompt_context": {},
        },
    )
    with pytest.raises(GeminiProviderFailure) as error:
        service._invoke(uuid4(), run(), item, (image_bytes((24, 40)), "image/png"))
    assert error.value.usage == usage
    assert error.value.retryable is False
    assert not (tmp_path / "keyframe.bin").exists()


@pytest.mark.parametrize("estimate,submitted", [("0.500001", False), ("0.5", True)])
def test_estimate_cannot_exceed_persisted_reservation_before_submit(
    monkeypatch, tmp_path, estimate, submitted
):
    calls = []
    payload = {
        "prompt": "Exact persisted scene",
        "duration": 5,
        "image_url": "https://assets.example/keyframe",
    }
    intent = {"payload": payload, "idempotency_key": "persisted-submission-key"}

    class FixtureHiggsfield:
        def estimate(self, model, value):
            assert value is payload
            calls.append("estimate")
            return SimpleNamespace(usd=Decimal(estimate))

        def submit(self, model, value, *, idempotency_key):
            assert value is payload
            assert idempotency_key == intent["idempotency_key"]
            calls.append("submit")
            return SimpleNamespace(request_id="fixture-video", status="QUEUED")

    monkeypatch.setattr(service, "_higgsfield", FixtureHiggsfield)
    monkeypatch.setattr(service.files, "directory", lambda *args: tmp_path)
    item = job(
        "VIDEO_SUBMIT",
        expected_max_cost="0.5",
        input={
            "model": "kling-video/v3.0/pro/image-to-video",
            "submission_intent": intent,
        },
    )
    if submitted:
        assert service._invoke(uuid4(), run(), item, (b"unused", "image/png"))["status"] == "QUEUED"
        assert calls == ["estimate", "submit"]
    else:
        with pytest.raises(ProviderError, match="BUDGET_ESTIMATE_EXCEEDED"):
            service._invoke(uuid4(), run(), item, (b"unused", "image/png"))
        assert calls == ["estimate"]


@pytest.mark.parametrize(
    "changes",
    [
        {"image_usd_per_image": "0.0672"},
        {"image_usd_per_image": "2.129999"},
        {"image_usd_per_image": "4.199999"},
        {"image_usd_per_image": 2.13},
        {"image_usd_per_image": "1000.000001"},
        {"video_usd_per_second": "0"},
        {"price_checked_at": datetime(2026, 10, 1)},
        {"price_checked_at": datetime(2026, 10, 1, tzinfo=timezone(timedelta(hours=5)))},
        {"image_model": "gemini-3.1-flash-image-preview"},
        {"video_model": "unreviewed/model"},
        {"provider_expected_cost": "0.0672"},
    ],
)
def test_profile_rejects_nominal_price_shortcuts_unpinned_models_and_non_utc(changes):
    with pytest.raises(ValidationError):
        VisualProfile.model_validate(
            {
                "image_usd_per_image": "4.20",
                "video_usd_per_second": "0.1",
                "price_reference": "https://ai.google.dev/gemini-api/docs/pricing",
                "price_checked_at": datetime(2026, 10, 1, tzinfo=UTC),
                **changes,
            }
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"block_id": "../hook"},
        {"block_id": "slides.0.body"},
        {"block_id": "Hook"},
        {"block_id": "a" * 51},
        {"direction": " \t\n"},
        {"direction": "scene\x00secret"},
        {"duration_seconds": 10},
        {"duration_seconds": "5"},
        {"output_url": "https://evil.example"},
    ],
)
def test_scene_rejects_path_injection_unbounded_direction_and_caller_provider_fields(changes):
    with pytest.raises(ValidationError):
        Scene.model_validate({"block_id": "hook", "direction": "Fictional office", **changes})


def test_request_cannot_expand_or_repeat_selected_approved_blocks():
    scene = Scene(block_id="hook", direction="Fictional office")
    with pytest.raises(ValidationError):
        VisualRequest(shots=[scene, scene])
    with pytest.raises(ValidationError):
        VisualRequest(
            shots=[
                Scene(block_id=block, direction="Fictional office")
                for block in ("hook", "body", "cta")
            ]
        )


@pytest.mark.parametrize("phase", ["IMAGE", "VIDEO"])
def test_approval_requires_all_exact_phase_checks_and_a_saved_manifest(phase):
    checks = {
        "identity": True,
        "illustrative_non_factual": True,
        "no_text_or_logos": True,
        "story_fit": True,
    }
    if phase == "VIDEO":
        checks.update(motion=True, continuity=True)
    for key in checks:
        with pytest.raises(ValidationError):
            Review(
                phase=phase,
                manifest_hash="a" * 64,
                decision="APPROVE",
                checks={**checks, key: False},
            )
    with pytest.raises(ValidationError):
        Review(phase=phase, manifest_hash="A" * 64, decision="APPROVE", checks=checks)
    with pytest.raises(ValidationError):
        Review(
            phase=phase,
            manifest_hash="a" * 64,
            decision="APPROVE",
            checks={**checks, "identity": 1},
        )
    rejection = Review(
        phase=phase, manifest_hash="a" * 64, decision="REJECT", checks={**checks, "identity": False}
    )
    assert rejection.checks.identity is False


@pytest.mark.parametrize("phase", ["IMAGE", "VIDEO"])
def test_review_cannot_borrow_checks_from_the_other_phase(phase):
    checks = {
        "identity": True,
        "illustrative_non_factual": True,
        "no_text_or_logos": True,
        "story_fit": True,
    }
    if phase == "IMAGE":
        checks.update(motion=True, continuity=True)
    with pytest.raises(ValidationError):
        Review(phase=phase, manifest_hash="a" * 64, decision="APPROVE", checks=checks)
