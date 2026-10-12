"""Gemini image contracts use synthetic raster bytes and HTTP fixtures only."""

import base64
import io
import json
import logging
from copy import deepcopy
from typing import get_args

import httpx
import pytest
from PIL import Image
from pydantic import SecretStr, ValidationError

from app.media_providers import gemini
from app.media_providers.gemini import (
    GEMINI_IMAGE_MODEL,
    Gemini,
    GeminiFailureMetadata,
    GeminiImageInput,
    GeminiPortraitInput,
    GeminiProviderFailure,
    GeminiRejectionStage,
)
from app.observability import PROVIDER_REJECTION_STAGES, SafeJsonFormatter

SECRET = "fixture-gemini-key-never-display"


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def raster_bytes(fmt="PNG", size=(24, 40)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (48, 96, 144)).save(buffer, format=fmt)
    return buffer.getvalue()


def image_input(**changes):
    return GeminiImageInput(
        **{
            "prompt": "Preserve this approved portrait and place it in a bright office.",
            "reference_image": raster_bytes(),
            "reference_mime_type": "image/png",
            **changes,
        }
    )


def success_body(fmt="PNG", size=(768, 1376)):
    mime = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}[fmt]
    return {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {"text": "Created the portrait."},
                        {
                            "inlineData": {
                                "mimeType": mime,
                                "data": base64.b64encode(raster_bytes(fmt, size)).decode("ascii"),
                            }
                        },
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
            "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 60}],
            "candidatesTokensDetails": [
                {"modality": "TEXT", "tokenCount": 4},
                {"modality": "IMAGE", "tokenCount": 1120},
            ],
            "untrusted_extra": SECRET,
        },
        "modelVersion": GEMINI_IMAGE_MODEL,
        "responseId": "fixture-response-123",
        "untrusted_extra": SECRET,
    }


def mock_adapter(body=None, status=200, headers=None):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(status, json=body, headers=headers)

    return Gemini(SecretStr(SECRET), transport=httpx.MockTransport(handle)), requests


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_generate_exact_request_reference_and_native_output(fmt):
    body = success_body(fmt)
    adapter, requests = mock_adapter(body, headers={"request-id": "fixture-http-123"})
    approved = image_input()
    result = adapter.generate(approved)
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    assert str(request.url) == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.1-flash-image:generateContent"
    )
    assert request.url.query == b""
    assert request.headers["x-goog-api-key"] == SECRET
    assert request.headers["content-type"] == "application/json"
    assert request.headers["accept-encoding"] == "identity"
    payload = json.loads(request.content)
    assert payload == {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": approved.prompt},
                    {
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": base64.b64encode(approved.reference_image).decode("ascii"),
                        }
                    },
                ],
            }
        ],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "candidateCount": 1,
            "maxOutputTokens": 4096,
            "imageConfig": {"aspectRatio": "9:16", "imageSize": "1K"},
        },
    }
    inline = body["candidates"][0]["content"]["parts"][1]["inlineData"]
    assert result.image == base64.b64decode(inline["data"])
    assert result.mime_type == inline["mimeType"]
    assert (result.width, result.height) == (768, 1376)
    assert result.request_id == "fixture-http-123"
    assert result.model_version == GEMINI_IMAGE_MODEL
    assert result.response_id == "fixture-response-123"
    assert result.usage.prompt_token_count == 60
    assert result.usage.candidates_token_count == 1124
    assert result.usage.thoughts_token_count == 10
    assert result.usage.total_token_count == 1194
    assert result.usage.candidates_tokens_details[1].token_count == 1120
    assert not hasattr(result, "cost_usd")
    safe = repr(result) + repr(approved) + repr(adapter) + repr(adapter.api_key)
    assert SECRET not in safe
    assert inline["data"] not in safe
    assert "image=" not in repr(result)
    assert "reference_image=" not in repr(approved)


@pytest.mark.parametrize("portrait", [False, True])
@pytest.mark.parametrize(
    "response_id", ["encoded+event/id==", "encoded-event_id", "opaque.123:456"]
)
@pytest.mark.parametrize("model_version", [GEMINI_IMAGE_MODEL, GEMINI_IMAGE_MODEL + "@default"])
def test_encoded_provider_metadata_is_exact_and_never_used_as_routing_input(
    portrait, response_id, model_version
):
    body = success_body()
    body.update(responseId=response_id, modelVersion=model_version)
    adapter, requests = mock_adapter(body, headers={"request-id": "header+/=not-routing-safe"})
    if portrait:
        result = adapter.generate_portrait(
            GeminiPortraitInput(prompt="A fictional adult portrait.")
        )
    else:
        result = adapter.generate(image_input())
    assert (result.response_id, result.model_version) == (response_id, model_version)
    assert result.request_id is None
    assert result.width == 768 and result.height == 1376
    assert len(requests) == 1
    assert requests[0].url.path == "/v1beta/models/" + GEMINI_IMAGE_MODEL + ":generateContent"
    assert requests[0].url.query == b""
    assert response_id not in requests[0].content.decode()
    assert "inlineData" not in json.loads(requests[0].content)["contents"][0]["parts"][0]


@pytest.mark.parametrize(
    "field,value",
    [
        ("responseId", "unsafe value"),
        ("responseId", "unsafe\nvalue"),
        ("responseId", "évent"),
        ("responseId", "x" * 256),
        ("responseId", 123),
        ("responseId", ""),
        ("responseId", SECRET),
        ("responseId", "encoded+" + SECRET + "/id="),
        ("modelVersion", "gemini-3-pro-image@default"),
        ("modelVersion", GEMINI_IMAGE_MODEL + "\ndefault"),
        ("modelVersion", GEMINI_IMAGE_MODEL + "@" + "x" * 256),
    ],
)
def test_opaque_metadata_still_rejects_unsafe_or_unrelated_values(field, value):
    body = success_body()
    body[field] = value
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure, match="INVALID_OUTPUT") as failure:
        adapter.generate_portrait(GeminiPortraitInput(prompt="A fictional adult portrait."))
    assert failure.value.retryable is False
    assert failure.value.usage.total_token_count == 1194
    assert SECRET not in str(failure.value) + failure.value.metadata.model_dump_json()
    assert len(requests) == 1


@pytest.mark.parametrize(
    "mutation,stage,has_usage",
    [
        (lambda body: body["candidates"][0].pop("finishReason"), "RESPONSE_SCHEMA", True),
        (lambda body: body.update(usageMetadata={"promptTokenCount": True}), "USAGE_SCHEMA", False),
        (lambda body: body.update(usageMetadata=SECRET), "USAGE_SCHEMA", False),
        (lambda body: body.pop("usageMetadata"), "USAGE_MISSING", False),
        (
            lambda body: body.update(usageMetadata={"promptTokenCount": 60, "totalTokenCount": 60}),
            "USAGE_INCOMPLETE",
            True,
        ),
        (lambda body: body.update(responseId=SECRET), "RESPONSE_IDENTITY", True),
        (
            lambda body: body["candidates"][0]["content"]["parts"].append(
                deepcopy(body["candidates"][0]["content"]["parts"][1])
            ),
            "FINAL_IMAGE_COUNT",
            True,
        ),
        (
            lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
                data="!!!"
            ),
            "IMAGE_BASE64",
            True,
        ),
        (
            lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
                data=base64.b64encode(b"not an image").decode()
            ),
            "IMAGE_RASTER",
            True,
        ),
    ],
)
def test_fixed_rejection_stage_is_retained_without_raw_content_or_retry(mutation, stage, has_usage):
    body = success_body()
    mutation(body)
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate_portrait(GeminiPortraitInput(prompt="A fictional adult portrait."))
    error = failure.value
    assert error.category == "INVALID_OUTPUT" and not error.retryable
    assert error.metadata.rejection_stage == stage
    assert (error.usage is not None) == has_usage
    safe = error.metadata.model_dump_json() + str(error)
    assert SECRET not in safe and "inlineData" not in safe and "Created" not in safe
    assert "rejection_stage" not in (error.usage.model_dump() if error.usage else {})
    assert len(requests) == 1


def test_rejection_stage_logging_is_fixed_allowlisted_and_counters_remain_separate():
    assert PROVIDER_REJECTION_STAGES == set(get_args(GeminiRejectionStage))
    formatter = SafeJsonFormatter()
    for stage in (*get_args(GeminiRejectionStage), SECRET, ["USAGE_SCHEMA"], None):
        record = logging.LogRecord(
            "mediaos", logging.WARNING, __file__, 1, "character_generation_failed", (), None
        )
        record.rejection_stage = stage
        record.raw_provider_body = {"secret": SECRET, "inlineData": "never logged"}
        rendered = formatter.format(record)
        payload = json.loads(rendered)
        assert payload.get("rejection_stage") == (
            stage if isinstance(stage, str) and stage in PROVIDER_REJECTION_STAGES else None
        )
        assert SECRET not in rendered and "inlineData" not in rendered
        assert "raw_provider_body" not in payload
    with pytest.raises(ValidationError):
        GeminiFailureMetadata(rejection_stage=SECRET)


def test_generate_preserves_large_exact_pinned_context_without_truncation():
    context = {
        "canonical_character": "Identidad y política visual.\n" * 500,
        "approved_script": "Los requisitos aprobados se conservan literalmente.\n" * 150,
        "disclosure": "Identidad virtual creada con IA.",
    }
    prompt = "Use this pinned source data:\n" + json.dumps(context, ensure_ascii=False)
    assert 4000 < len(prompt) < 64_000
    adapter, requests = mock_adapter(success_body())
    adapter.generate(image_input(prompt=prompt))
    payload = json.loads(requests[0].content)
    assert payload["contents"][0]["parts"][0]["text"] == prompt
    assert json.loads(payload["contents"][0]["parts"][0]["text"].split("\n", 1)[1]) == context


def test_prompt_above_typed_bound_is_rejected_before_transport():
    with pytest.raises(ValidationError):
        image_input(prompt="x" * 64_001)


@pytest.mark.parametrize(
    "changes",
    [
        {"model": "gemini-3-pro-image"},
        {"model": "gemini-3.1-flash-image-preview"},
        {"aspect_ratio": "4:5"},
        {"image_size": "2K"},
        {"max_output_tokens": 8192},
        {"prompt": " "},
        {"prompt": 23},
        {"prompt": "x" * 64_001},
        {"prompt": "\ud800"},
        {"reference_image": b"not an image"},
        {"reference_mime_type": "image/jpeg"},
        {"reference_image": raster_bytes(size=(8193, 1))},
        {"tools": [{"googleSearch": {}}]},
    ],
)
def test_strict_input_rejected_without_network(changes):
    adapter, requests = mock_adapter(success_body())
    with pytest.raises(ValidationError):
        image_input(**changes)
    assert requests == []
    # Constructed/bypassed schema instances are revalidated at the spending boundary.
    invalid = GeminiImageInput.model_construct(**{**image_input().model_dump(), **changes})
    if "tools" not in changes:  # model_construct drops extras when extra="forbid".
        with pytest.raises(GeminiProviderFailure, match="INVALID_REQUEST"):
            adapter.generate(invalid)
    assert requests == []


def test_dict_input_and_plaintext_key_are_rejected():
    adapter, requests = mock_adapter(success_body())
    with pytest.raises(GeminiProviderFailure, match="INVALID_REQUEST"):
        adapter.generate(image_input().model_dump())
    with pytest.raises(GeminiProviderFailure, match="AUTHENTICATION"):
        Gemini(SECRET)
    assert requests == []


@pytest.mark.parametrize("key", ["", "bad key", "key\n", "key\x00", "key\x7f", "\u00e9"])
def test_header_credential_rejects_empty_control_or_non_ascii_values(key):
    with pytest.raises(GeminiProviderFailure, match="AUTHENTICATION"):
        Gemini(SecretStr(key), transport=httpx.MockTransport(lambda _: httpx.Response(200)))


def test_request_limit_counts_utf8_and_encoded_reference(monkeypatch):
    approved = image_input(prompt="Retrato aprobado \u00e1" * 20)
    adapter, requests = mock_adapter(success_body())
    adapter.generate(approved)
    actual_size = len(requests[0].content)
    monkeypatch.setattr(gemini, "MAX_REQUEST_BYTES", actual_size - 1)
    with pytest.raises(GeminiProviderFailure, match="INVALID_REQUEST"):
        adapter.generate(approved)
    assert len(requests) == 1
    monkeypatch.setattr(gemini, "MAX_REQUEST_BYTES", actual_size)
    adapter.generate(approved)
    assert len(requests) == 2


@pytest.mark.parametrize(
    "reason",
    [
        "SAFETY",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
        "IMAGE_RECITATION",
        "RECITATION",
        "BLOCKLIST",
        "PROHIBITED_CONTENT",
        "SPII",
    ],
)
def test_candidate_moderation_retains_only_safe_usage(reason):
    body = success_body()
    body["candidates"][0]["finishReason"] = reason
    body["candidates"][0]["content"]["parts"][0]["text"] = SECRET
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    error = failure.value
    assert error.category == "MODERATION_BLOCKED"
    assert error.retryable is False
    assert error.usage.total_token_count == 1194
    assert error.metadata.finish_reason == reason
    assert error.metadata.response_id == "fixture-response-123"
    safe = repr(error) + str(error) + repr(error.metadata) + error.metadata.model_dump_json()
    assert SECRET not in safe
    assert "inlineData" not in safe
    assert "Created" not in safe
    assert len(requests) == 1


def test_prompt_block_without_candidates_retains_partial_usage():
    body = {
        "promptFeedback": {"blockReason": "IMAGE_SAFETY"},
        "usageMetadata": {"promptTokenCount": 60, "totalTokenCount": 60},
    }
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "MODERATION_BLOCKED"
    assert failure.value.metadata.block_reason == "IMAGE_SAFETY"
    assert failure.value.usage.prompt_token_count == 60
    assert failure.value.usage.candidates_token_count is None
    assert failure.value.usage.complete is False
    assert len(requests) == 1


def test_validated_image_block_survives_other_malformed_fields():
    body = success_body()
    body["candidates"][0]["finishReason"] = "IMAGE_SAFETY"
    body["candidates"][0]["content"]["parts"][1]["inlineData"]["mimeType"] = "unsafe/type"
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "MODERATION_BLOCKED"
    assert failure.value.usage is not None
    assert len(requests) == 1


def test_provider_exceeding_requested_output_bound_retains_usage():
    body = success_body()
    body["usageMetadata"].update(
        candidatesTokenCount=4097,
        totalTokenCount=4167,
        candidatesTokensDetails=[{"modality": "IMAGE", "tokenCount": 4097}],
    )
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage.candidates_token_count == 4097
    assert len(requests) == 1


def test_success_with_incomplete_usage_is_not_accepted():
    body = success_body()
    body["usageMetadata"] = {"promptTokenCount": 60, "totalTokenCount": 1194}
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage.prompt_token_count == 60
    assert failure.value.usage.candidates_token_count is None
    assert len(requests) == 1


def test_blocked_safety_rating_cannot_be_overridden_by_stop():
    body = success_body()
    body["candidates"][0]["safetyRatings"] = [{"category": SECRET, "blocked": True}]
    adapter, _ = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure, match="MODERATION_BLOCKED"):
        adapter.generate(image_input())


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "NO_IMAGE", "OTHER", "IMAGE_OTHER"])
def test_non_stop_completion_never_delivers_image_or_retries(reason):
    body = success_body()
    body["candidates"][0]["finishReason"] = reason
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "GENERATION_FAILED"
    assert failure.value.usage is not None
    assert failure.value.retryable is False
    assert len(requests) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        lambda body: body["candidates"][0].pop("finishReason"),
        lambda body: body["candidates"][0].update(finishReason="future-unknown"),
        lambda body: body["candidates"][0]["content"].pop("parts"),
        lambda body: body["candidates"].append(deepcopy(body["candidates"][0])),
        lambda body: body["candidates"][0]["content"]["parts"].append(
            deepcopy(body["candidates"][0]["content"]["parts"][1])
        ),
        lambda body: body["candidates"][0]["content"]["parts"][1].update(text="mixed union"),
        lambda body: body.pop("modelVersion"),
        lambda body: body.update(modelVersion="unapproved-model"),
        lambda body: body.pop("responseId"),
        lambda body: body.update(responseId=SECRET),
        lambda body: body.update(responseId="unsafe id"),
    ],
)
def test_malformed_wire_retains_independently_validated_usage(mutation):
    body = success_body()
    mutation(body)
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage.total_token_count == 1194
    assert SECRET not in repr(failure.value.metadata)
    assert len(requests) == 1


@pytest.mark.parametrize("data", ["!!!", "AA=", "AA===", "a\u00e9", "", "bm90IGFuIGltYWdl"])
def test_invalid_base64_or_raster_is_rejected_with_usage(data):
    body = success_body()
    body["candidates"][0]["content"]["parts"][1]["inlineData"]["data"] = data
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage is not None
    assert len(requests) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
            mimeType="image/jpeg"
        ),
        lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
            mimeType="image/gif"
        ),
        lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
            data=base64.b64encode(raster_bytes(size=(8193, 1))).decode()
        ),
        lambda body: body["candidates"][0]["content"]["parts"][1]["inlineData"].update(
            data=base64.b64encode(raster_bytes("JPEG")[:-20]).decode(), mimeType="image/jpeg"
        ),
    ],
)
def test_image_mime_dimensions_and_full_decode_are_validated(mutation):
    body = success_body()
    mutation(body)
    adapter, _ = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage is not None


def test_thought_images_are_never_returned_as_final_images():
    body = success_body()
    thought = deepcopy(body["candidates"][0]["content"]["parts"][1])
    thought["thought"] = True
    thought["inlineData"]["data"] = base64.b64encode(raster_bytes(size=(4, 4))).decode()
    body["candidates"][0]["content"]["parts"].insert(0, thought)
    adapter, _ = mock_adapter(body)
    assert adapter.generate(image_input()).width == 768
    body["candidates"][0]["content"]["parts"] = [thought]
    adapter, _ = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure, match="GENERATION_FAILED"):
        adapter.generate(image_input())


def test_decoded_image_size_bound_retains_usage(monkeypatch):
    approved = image_input(reference_image=raster_bytes(size=(1, 1)))
    body = success_body()
    monkeypatch.setattr(gemini, "MAX_IMAGE_BYTES", 128)
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(approved)
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage is not None
    assert len(requests) == 1


def test_response_bound_marks_uncertain_outcome_without_retry(monkeypatch):
    body = success_body()
    body["unused_padding"] = "x" * 4000
    monkeypatch.setattr(gemini, "MAX_RESPONSE_BYTES", 100)
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "UNKNOWN_OUTCOME"
    assert failure.value.usage is None
    assert failure.value.retryable is False
    assert len(requests) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        lambda body: body.pop("usageMetadata"),
        lambda body: body.update(usageMetadata={}),
        lambda body: body["usageMetadata"].update(promptTokenCount=True),
        lambda body: body["usageMetadata"].update(promptTokenCount="60"),
        lambda body: body["usageMetadata"].update(promptTokenCount=-1),
        lambda body: body["usageMetadata"].update(totalTokenCount=1),
        lambda body: body["usageMetadata"].update(totalTokenCount=999999999),
        lambda body: body["usageMetadata"].update(candidatesTokensDetails=[]),
        lambda body: body["usageMetadata"]["candidatesTokensDetails"].append(
            {"modality": "IMAGE", "tokenCount": 0}
        ),
        lambda body: body["usageMetadata"]["candidatesTokensDetails"][0].update(modality=SECRET),
    ],
)
def test_missing_or_invalid_usage_is_unknown_not_fabricated(mutation):
    body = success_body()
    mutation(body)
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "INVALID_OUTPUT"
    assert failure.value.usage is None
    assert len(requests) == 1


@pytest.mark.parametrize("status", [400, 401, 402, 403, 429, 500, 503])
def test_paid_http_failures_are_not_retried_and_do_not_expose_body(status):
    adapter, requests = mock_adapter({"error": {"message": SECRET}}, status=status)
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.retryable is False
    assert failure.value.usage is None
    assert SECRET not in str(failure.value) + repr(failure.value.metadata)
    assert len(requests) == 1


def test_malformed_json_has_one_attempt_and_safe_unknown_outcome():
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, content=b"not-json", headers={"request-id": SECRET})

    adapter = Gemini(SecretStr(SECRET), transport=httpx.MockTransport(handle))
    with pytest.raises(GeminiProviderFailure) as failure:
        adapter.generate(image_input())
    assert failure.value.category == "UNKNOWN_OUTCOME"
    assert failure.value.request_id is None
    assert failure.value.usage is None
    assert len(requests) == 1


def model_body(method="generateContent"):
    return {
        "name": "models/" + GEMINI_IMAGE_MODEL,
        "supportedGenerationMethods": [method],
        "inputTokenLimit": 131072,
        "outputTokenLimit": 32768,
    }


def test_models_discovery_is_paginated_get_only_and_allowlisted():
    requests = []

    def handle(request):
        requests.append(request)
        if request.url.params.get("pageToken") is None:
            return httpx.Response(
                200,
                json={
                    "models": [{"name": "models/unrelated-video-model"}],
                    "nextPageToken": "synthetic+/=token",
                },
            )
        assert request.url.params["pageToken"] == "synthetic+/=token"
        return httpx.Response(200, json={"models": [model_body()]})

    adapter = Gemini(SecretStr(SECRET), transport=httpx.MockTransport(handle))
    models = adapter.available_models()
    assert len(models) == 1
    assert models[0].model == GEMINI_IMAGE_MODEL
    assert models[0].input_token_limit == 131072
    assert models[0].output_token_limit == 32768
    assert len(requests) == 2
    for request in requests:
        assert request.method == "GET"
        assert request.url.path == "/v1beta/models"
        assert request.url.params["pageSize"] == "1000"
        assert "key" not in request.url.params
        assert request.headers["x-goog-api-key"] == SECRET
        assert request.content == b""


def test_models_without_generate_content_are_unavailable():
    adapter, requests = mock_adapter({"models": [model_body("countTokens")]})
    assert adapter.available_models() == []
    assert len(requests) == 1


@pytest.mark.parametrize("token", ["same-token", "bad token", SECRET, "\n", "x" * 513])
def test_models_discovery_rejects_unsafe_or_repeated_pagination(token):
    adapter, requests = mock_adapter({"models": [], "nextPageToken": token})
    with pytest.raises(GeminiProviderFailure, match="INVALID_OUTPUT"):
        adapter.available_models()
    assert len(requests) <= 2
    assert SECRET not in str(requests[-1].url)


def test_models_discovery_rejects_missing_allowlisted_token_limits():
    body = model_body()
    body.pop("inputTokenLimit")
    adapter, requests = mock_adapter({"models": [body]})
    with pytest.raises(GeminiProviderFailure, match="INVALID_OUTPUT"):
        adapter.available_models()
    assert len(requests) == 1


@pytest.mark.parametrize(
    "input_limit,output_limit", [(65536, 65536), (131072, 32768), (131072, 65536)]
)
def test_capacity_check_uses_one_exact_model_get_without_generation(input_limit, output_limit):
    body = {**model_body(), "inputTokenLimit": input_limit, "outputTokenLimit": output_limit}
    adapter, requests = mock_adapter(body)
    result = adapter.verify_capacity()
    assert (result.model, result.input_token_limit, result.output_token_limit) == (
        GEMINI_IMAGE_MODEL,
        input_limit,
        output_limit,
    )
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "GET"
    assert request.url.path == "/v1beta/models/" + GEMINI_IMAGE_MODEL
    assert request.url.query == b""
    assert request.content == b""
    assert request.headers["x-goog-api-key"] == SECRET
    assert "key" not in request.url.params


@pytest.mark.parametrize(
    "changes,category",
    [
        ({"inputTokenLimit": 131073}, "MODEL_CAPACITY_UNSUPPORTED"),
        ({"outputTokenLimit": 65537}, "MODEL_CAPACITY_UNSUPPORTED"),
        ({"outputTokenLimit": 4095}, "MODEL_CAPACITY_UNSUPPORTED"),
        ({"supportedGenerationMethods": ["countTokens"]}, "MODEL_CAPACITY_UNSUPPORTED"),
        ({"name": "models/gemini-3-pro-image"}, "INVALID_OUTPUT"),
        ({"inputTokenLimit": None}, "INVALID_OUTPUT"),
        ({"outputTokenLimit": None}, "INVALID_OUTPUT"),
        ({"inputTokenLimit": "65536"}, "INVALID_OUTPUT"),
        ({"outputTokenLimit": True}, "INVALID_OUTPUT"),
    ],
)
def test_capacity_above_reserved_envelope_or_invalid_metadata_fails_closed_without_post(
    changes, category
):
    adapter, requests = mock_adapter({**model_body(), **changes})
    with pytest.raises(GeminiProviderFailure, match=category):
        adapter.verify_capacity()
    assert len(requests) == 1
    assert all(request.method == "GET" for request in requests)


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500])
def test_capacity_metadata_failure_is_not_followed_by_generation_or_paid_retry(status):
    adapter, requests = mock_adapter({"error": {"message": SECRET}}, status=status)
    with pytest.raises(GeminiProviderFailure) as error:
        adapter.verify_capacity()
    assert len(requests) == 1
    assert requests[0].method == "GET"
    assert SECRET not in str(error.value)
    assert error.value.usage is None


@pytest.mark.parametrize("thoughts", [32769, 65536])
def test_success_retains_full_account_thinking_usage_above_historical_docs_bound(thoughts):
    body = success_body()
    body["usageMetadata"] = {
        "promptTokenCount": 65536,
        "candidatesTokenCount": 1120,
        "thoughtsTokenCount": thoughts,
        "totalTokenCount": 65536 + 1120 + thoughts,
    }
    adapter, requests = mock_adapter(body)
    result = adapter.generate(image_input())
    assert result.usage.thoughts_token_count == thoughts
    assert result.usage.total_token_count == 65536 + 1120 + thoughts
    assert len(requests) == 1 and requests[0].method == "POST"


def test_full_model_usage_envelope_is_retained_on_requested_output_violation():
    body = success_body()
    body["usageMetadata"] = {
        "promptTokenCount": 131072,
        "candidatesTokenCount": 65536,
        "thoughtsTokenCount": 65536,
        "totalTokenCount": 262144,
        "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 131072}],
        "candidatesTokensDetails": [{"modality": "IMAGE", "tokenCount": 65536}],
    }
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure, match="INVALID_OUTPUT") as error:
        adapter.generate(image_input())
    assert error.value.usage.candidates_token_count == 65536
    assert error.value.usage.thoughts_token_count == 65536
    assert error.value.usage.total_token_count == 262144
    assert len(requests) == 1


@pytest.mark.parametrize(
    "field,count",
    [
        ("promptTokenCount", 131073),
        ("candidatesTokenCount", 65537),
        ("thoughtsTokenCount", 65537),
        ("totalTokenCount", 262145),
    ],
)
def test_usage_outside_conservative_account_envelope_remains_unknown(field, count):
    body = success_body()
    body["usageMetadata"] = {field: count}
    adapter, requests = mock_adapter(body)
    with pytest.raises(GeminiProviderFailure, match="INVALID_OUTPUT") as error:
        adapter.generate(image_input())
    assert error.value.usage is None
    assert len(requests) == 1
