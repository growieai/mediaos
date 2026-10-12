"""Single-attempt Gemini portrait image generation with bounded, secret-safe contracts.

Callers own tenant authorization, approval, persisted reservations, and the spend ceiling.
This adapter never estimates provider cost or retries a paid request.
"""

import base64
import binascii
import io
import json
import re
import warnings
from typing import Annotated, Any, Literal, NoReturn

import httpx
from PIL import Image
from pydantic import ConfigDict, Field, SecretStr, ValidationError, model_validator

from .http import ProviderError, Transport, credential
from .schemas import Identifier, StrictModel, WireModel

GEMINI_IMAGE_MODEL: Literal["gemini-3.1-flash-image"] = "gemini-3.1-flash-image"
MAX_REQUEST_BYTES = 20_000_000
MAX_RESPONSE_BYTES = 30_000_000
MAX_IMAGE_BYTES = 20_000_000
MAX_IMAGE_DIMENSION = 8192
MAX_IMAGE_BASE64 = 4 * ((MAX_IMAGE_BYTES + 2) // 3)
MAX_INPUT_TOKENS = 131072
MAX_MODEL_OUTPUT_TOKENS = 65536
MAX_USAGE_TOKENS = 262144
ImageMime = Literal["image/png", "image/jpeg", "image/webp"]
GeminiModel = Literal["gemini-3.1-flash-image"]
# Provider metadata is never a path, URL, credential or permission decision.
# Gemini defines responseId as an opaque encoded event ID, not our routing identifier.
GeminiResponseID = Annotated[
    str, Field(min_length=1, max_length=255, pattern=r"^[A-Za-z0-9_.:+/=-]+$")
]
GeminiModelVersion = Annotated[
    str,
    Field(min_length=1, max_length=255, pattern=r"^gemini-3\.1-flash-image[A-Za-z0-9_.:@-]*$"),
]
GeminiRejectionStage = Literal[
    "RESPONSE_SCHEMA",
    "USAGE_SCHEMA",
    "USAGE_MISSING",
    "USAGE_INCOMPLETE",
    "RESPONSE_IDENTITY",
    "RESPONSE_COMPLETION",
    "OUTPUT_TOKENS",
    "FINAL_IMAGE_COUNT",
    "IMAGE_BASE64",
    "IMAGE_RASTER",
]
Modality = Literal["TEXT", "IMAGE", "AUDIO", "VIDEO", "DOCUMENT"]
FinishReason = Literal[
    "FINISH_REASON_UNSPECIFIED",
    "STOP",
    "MAX_TOKENS",
    "SAFETY",
    "RECITATION",
    "LANGUAGE",
    "OTHER",
    "BLOCKLIST",
    "PROHIBITED_CONTENT",
    "SPII",
    "MALFORMED_FUNCTION_CALL",
    "IMAGE_SAFETY",
    "IMAGE_PROHIBITED_CONTENT",
    "IMAGE_OTHER",
    "NO_IMAGE",
    "IMAGE_RECITATION",
    "UNEXPECTED_TOOL_CALL",
    "TOO_MANY_TOOL_CALLS",
]
BlockReason = Literal[
    "BLOCK_REASON_UNSPECIFIED", "SAFETY", "OTHER", "BLOCKLIST", "PROHIBITED_CONTENT", "IMAGE_SAFETY"
]
MODERATION_REASONS = {
    "SAFETY",
    "RECITATION",
    "BLOCKLIST",
    "PROHIBITED_CONTENT",
    "SPII",
    "IMAGE_SAFETY",
    "IMAGE_PROHIBITED_CONTENT",
    "IMAGE_RECITATION",
}


def _image_dimensions(data: bytes, mime_type: ImageMime) -> tuple[int, int]:
    """Validate the actual raster, including full decoding, without changing its bytes."""
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Invalid image size")
    formats = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as raster:
                width, height = raster.size
                if (
                    raster.format != formats[mime_type]
                    or not 0 < width <= MAX_IMAGE_DIMENSION
                    or not 0 < height <= MAX_IMAGE_DIMENSION
                    or getattr(raster, "n_frames", 1) != 1
                ):
                    raise ValueError("Invalid image format or dimensions")
                raster.verify()
            # verify() does not decode every JPEG pixel; load() also rejects truncation.
            with Image.open(io.BytesIO(data)) as raster:
                raster.load()
        return width, height
    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombWarning,
        Image.DecompressionBombError,
    ):
        raise ValueError("Invalid image") from None


class GeminiImageInput(StrictModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    prompt: str = Field(min_length=1, max_length=64_000, repr=False)
    reference_image: bytes = Field(min_length=1, max_length=MAX_IMAGE_BYTES, repr=False)
    reference_mime_type: ImageMime
    model: GeminiModel = GEMINI_IMAGE_MODEL
    aspect_ratio: Literal["9:16"] = "9:16"
    image_size: Literal["1K"] = "1K"
    max_output_tokens: Literal[4096] = 4096

    @model_validator(mode="after")
    def approved_reference(self) -> "GeminiImageInput":
        if not self.prompt.strip():
            raise ValueError("Empty prompt")
        try:
            self.prompt.encode("utf-8")
        except UnicodeError:
            raise ValueError("Invalid prompt encoding") from None
        _image_dimensions(self.reference_image, self.reference_mime_type)
        return self


class GeminiPortraitInput(StrictModel):
    """An initial fictional portrait has no identity image yet; cutaways still require one."""

    model_config = ConfigDict(hide_input_in_errors=True)
    prompt: str = Field(min_length=1, max_length=64_000, repr=False)
    model: GeminiModel = GEMINI_IMAGE_MODEL
    aspect_ratio: Literal["9:16"] = "9:16"
    image_size: Literal["1K"] = "1K"
    max_output_tokens: Literal[4096] = 4096

    @model_validator(mode="after")
    def valid_prompt(self) -> "GeminiPortraitInput":
        if not self.prompt.strip():
            raise ValueError("Empty prompt")
        try:
            self.prompt.encode("utf-8")
        except UnicodeError:
            raise ValueError("Invalid prompt encoding") from None
        return self


class GeminiModalityTokens(StrictModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True, hide_input_in_errors=True)

    modality: Modality
    token_count: int = Field(alias="tokenCount", ge=0, le=MAX_USAGE_TOKENS)


class GeminiUsage(StrictModel):
    """Only validated counters are retained; absent counters remain unknown."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True, hide_input_in_errors=True)

    prompt_token_count: int | None = Field(
        default=None, alias="promptTokenCount", ge=0, le=MAX_INPUT_TOKENS
    )
    candidates_token_count: int | None = Field(
        default=None, alias="candidatesTokenCount", ge=0, le=MAX_MODEL_OUTPUT_TOKENS
    )
    thoughts_token_count: int | None = Field(
        default=None, alias="thoughtsTokenCount", ge=0, le=MAX_MODEL_OUTPUT_TOKENS
    )
    total_token_count: int | None = Field(
        default=None, alias="totalTokenCount", ge=0, le=MAX_USAGE_TOKENS
    )
    prompt_tokens_details: list[GeminiModalityTokens] | None = Field(
        default=None, alias="promptTokensDetails", max_length=8
    )
    candidates_tokens_details: list[GeminiModalityTokens] | None = Field(
        default=None, alias="candidatesTokensDetails", max_length=8
    )

    @model_validator(mode="after")
    def consistent_counts(self) -> "GeminiUsage":
        counts = (self.prompt_token_count, self.candidates_token_count, self.thoughts_token_count)
        if not any(value is not None for value in (*counts, self.total_token_count)):
            raise ValueError("Missing usage counters")
        if self.total_token_count is not None:
            known_total = sum(value for value in counts if value is not None)
            if known_total > self.total_token_count:
                raise ValueError("Inconsistent usage counters")
            if all(value is not None for value in counts) and known_total != self.total_token_count:
                raise ValueError("Inconsistent usage total")
        for details, count in (
            (self.prompt_tokens_details, self.prompt_token_count),
            (self.candidates_tokens_details, self.candidates_token_count),
        ):
            if details is not None:
                if len({detail.modality for detail in details}) != len(details):
                    raise ValueError("Repeated modality")
                if count is not None and sum(detail.token_count for detail in details) != count:
                    raise ValueError("Inconsistent modality counters")
        return self

    @property
    def complete(self) -> bool:
        return all(
            value is not None
            for value in (
                self.prompt_token_count,
                self.candidates_token_count,
                self.total_token_count,
            )
        )


class GeminiFailureMetadata(StrictModel):
    usage: GeminiUsage | None = None
    model_version: GeminiModelVersion | None = None
    response_id: GeminiResponseID | None = None
    finish_reason: FinishReason | None = None
    block_reason: BlockReason | None = None
    rejection_stage: GeminiRejectionStage | None = None


class GeminiProviderFailure(ProviderError):
    def __init__(
        self,
        category: str,
        *,
        metadata: GeminiFailureMetadata | None = None,
        request_id: str | None = None,
        retry_after_seconds: int | None = None,
    ):
        self.metadata = metadata or GeminiFailureMetadata()
        self.usage = self.metadata.usage
        super().__init__(
            category, False, request_id=request_id, retry_after_seconds=retry_after_seconds
        )


class GeminiImageResult(StrictModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    image: bytes = Field(min_length=1, max_length=MAX_IMAGE_BYTES, repr=False)
    mime_type: ImageMime
    width: int = Field(gt=0, le=MAX_IMAGE_DIMENSION)
    height: int = Field(gt=0, le=MAX_IMAGE_DIMENSION)
    usage: GeminiUsage
    model_version: GeminiModelVersion
    response_id: GeminiResponseID
    request_id: Identifier | None = None


class GeminiAvailability(StrictModel):
    model: GeminiModel
    input_token_limit: int = Field(gt=0, le=10_000_000)
    output_token_limit: int = Field(gt=0, le=10_000_000)
    supports_generate_content: Literal[True] = True


class _InlineImage(WireModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    mime_type: ImageMime = Field(alias="mimeType")
    data: str = Field(min_length=1, max_length=MAX_IMAGE_BASE64, repr=False)


class _Part(WireModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    text: str | None = Field(default=None, max_length=100_000, repr=False)
    inline_data: _InlineImage | None = Field(default=None, alias="inlineData", repr=False)
    thought: bool = False

    @model_validator(mode="after")
    def one_content_type(self) -> "_Part":
        if self.text is not None and self.inline_data is not None:
            raise ValueError("Mixed part union")
        return self


class _Content(WireModel):
    parts: list[_Part] = Field(max_length=32, repr=False)
    role: Literal["model"] = "model"


class _SafetyRating(WireModel):
    blocked: bool = False


class _Candidate(WireModel):
    content: _Content | None = Field(default=None, repr=False)
    finish_reason: FinishReason = Field(alias="finishReason")
    safety_ratings: list[_SafetyRating] = Field(
        default_factory=list, alias="safetyRatings", max_length=32
    )


class _PromptFeedback(WireModel):
    block_reason: BlockReason | None = Field(default=None, alias="blockReason")
    safety_ratings: list[_SafetyRating] = Field(
        default_factory=list, alias="safetyRatings", max_length=32
    )


class _Response(WireModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    candidates: list[_Candidate] = Field(default_factory=list, max_length=1, repr=False)
    prompt_feedback: _PromptFeedback | None = Field(default=None, alias="promptFeedback")
    usage: GeminiUsage | None = Field(default=None, alias="usageMetadata")
    model_version: GeminiModelVersion | None = Field(default=None, alias="modelVersion")
    response_id: GeminiResponseID | None = Field(default=None, alias="responseId")


class _Model(WireModel):
    name: str = Field(min_length=1, max_length=255, pattern=r"^models/[A-Za-z0-9_.:-]+$")
    supported_generation_methods: list[str] = Field(
        default_factory=list, alias="supportedGenerationMethods", max_length=32
    )
    input_token_limit: int | None = Field(
        default=None, alias="inputTokenLimit", gt=0, le=10_000_000
    )
    output_token_limit: int | None = Field(
        default=None, alias="outputTokenLimit", gt=0, le=10_000_000
    )


class _ModelsPage(WireModel):
    models: list[_Model] = Field(default_factory=list, max_length=1000)
    next_page_token: str | None = Field(
        default=None, alias="nextPageToken", max_length=512, repr=False
    )


class Gemini:
    def __init__(self, api_key: SecretStr, *, transport: httpx.BaseTransport | None = None):
        if not isinstance(api_key, SecretStr):
            raise GeminiProviderFailure("AUTHENTICATION")
        try:
            if not credential(api_key).isprintable():
                raise ProviderError("AUTHENTICATION")
        except ProviderError:
            raise GeminiProviderFailure("AUTHENTICATION") from None
        self.api_key = api_key
        self.http = Transport("generativelanguage.googleapis.com", transport)

    def headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self.api_key.get_secret_value(),
            "Content-Type": "application/json",
        }

    def verify_capacity(self) -> GeminiAvailability:
        """GET model metadata before reservation; this proves neither balance nor generation quota."""
        try:
            body, rid = self.http.request(
                "GET", f"/v1beta/models/{GEMINI_IMAGE_MODEL}", self.headers()
            )
            model = _Model.model_validate(body)
        except ProviderError as exc:
            raise GeminiProviderFailure(
                exc.category,
                request_id=exc.request_id,
                retry_after_seconds=exc.retry_after_seconds,
            ) from None
        except (ValidationError, ValueError, TypeError):
            raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid) from None
        if (
            model.name != f"models/{GEMINI_IMAGE_MODEL}"
            or model.input_token_limit is None
            or model.output_token_limit is None
        ):
            raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid)
        if (
            "generateContent" not in model.supported_generation_methods
            or model.input_token_limit > MAX_INPUT_TOKENS
            or not 4096 <= model.output_token_limit <= MAX_MODEL_OUTPUT_TOKENS
        ):
            raise GeminiProviderFailure("MODEL_CAPACITY_UNSUPPORTED", request_id=rid)
        return GeminiAvailability(
            model=GEMINI_IMAGE_MODEL,
            input_token_limit=model.input_token_limit,
            output_token_limit=model.output_token_limit,
        )

    def _metadata(self, body: dict[str, Any]) -> GeminiFailureMetadata:
        usage = None
        rejection_stage: GeminiRejectionStage | None = None
        try:
            if isinstance(body.get("usageMetadata"), dict):
                usage = GeminiUsage.model_validate(body["usageMetadata"])
            elif body.get("usageMetadata") is not None:
                rejection_stage = "USAGE_SCHEMA"
        except (ValidationError, ValueError, TypeError):
            rejection_stage = "USAGE_SCHEMA"
        values: dict[str, Any] = {"usage": usage, "rejection_stage": rejection_stage}
        for source, target in (("modelVersion", "model_version"), ("responseId", "response_id")):
            raw = body.get(source)
            if isinstance(raw, str):
                # Bound and screen opaque body metadata separately from HTTP/routing IDs.
                if (
                    len(raw) <= 255
                    and re.fullmatch(r"[A-Za-z0-9_.:+/=@-]+", raw)
                    and not any(
                        secret and (raw in secret or secret in raw)
                        for secret in self.headers().values()
                    )
                ):
                    try:
                        checked = GeminiFailureMetadata.model_validate({target: raw})
                        values[target] = getattr(checked, target)
                    except (ValidationError, ValueError, TypeError):
                        pass
        candidates = body.get("candidates")
        if (
            isinstance(candidates, list)
            and len(candidates) == 1
            and isinstance(candidates[0], dict)
        ):
            reason = candidates[0].get("finishReason")
            try:
                values["finish_reason"] = GeminiFailureMetadata(finish_reason=reason).finish_reason
            except (ValidationError, ValueError, TypeError):
                pass
        feedback = body.get("promptFeedback")
        if isinstance(feedback, dict):
            try:
                values["block_reason"] = GeminiFailureMetadata(
                    block_reason=feedback.get("blockReason")
                ).block_reason
            except (ValidationError, ValueError, TypeError):
                pass
        return GeminiFailureMetadata.model_validate(values)

    def generate(self, parameters: GeminiImageInput) -> GeminiImageResult:
        if not isinstance(parameters, GeminiImageInput):
            raise GeminiProviderFailure("INVALID_REQUEST")
        try:
            parameters = GeminiImageInput.model_validate(parameters.model_dump(warnings="none"))
        except (ValidationError, ValueError, TypeError):
            raise GeminiProviderFailure("INVALID_REQUEST") from None
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {"text": parameters.prompt},
                        {
                            "inlineData": {
                                "mimeType": parameters.reference_mime_type,
                                "data": base64.b64encode(parameters.reference_image).decode(
                                    "ascii"
                                ),
                            }
                        },
                    ],
                }
            ],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "candidateCount": 1,
                "maxOutputTokens": parameters.max_output_tokens,
                "imageConfig": {
                    "aspectRatio": parameters.aspect_ratio,
                    "imageSize": parameters.image_size,
                },
            },
        }
        return self._generate(parameters, payload)

    def generate_portrait(self, parameters: GeminiPortraitInput) -> GeminiImageResult:
        """One explicit initial image call, with the same typed response and no automatic replay."""
        if not isinstance(parameters, GeminiPortraitInput):
            raise GeminiProviderFailure("INVALID_REQUEST")
        try:
            parameters = GeminiPortraitInput.model_validate(parameters.model_dump(warnings="none"))
        except (ValidationError, ValueError, TypeError):
            raise GeminiProviderFailure("INVALID_REQUEST") from None
        payload = {
            "contents": [{"role": "user", "parts": [{"text": parameters.prompt}]}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "candidateCount": 1,
                "maxOutputTokens": parameters.max_output_tokens,
                "imageConfig": {
                    "aspectRatio": parameters.aspect_ratio,
                    "imageSize": parameters.image_size,
                },
            },
        }
        return self._generate(parameters, payload)

    def _generate(
        self, parameters: GeminiImageInput | GeminiPortraitInput, payload: dict
    ) -> GeminiImageResult:
        # Match httpx's JSON encoder, including UTF-8 prompt bytes and base64 expansion.
        encoded_size = len(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        if encoded_size > MAX_REQUEST_BYTES:
            raise GeminiProviderFailure("INVALID_REQUEST")
        try:
            body, rid = self.http.request(
                "POST",
                f"/v1beta/models/{parameters.model}:generateContent",
                self.headers(),
                payload=payload,
                ambiguous=True,
                limit=MAX_RESPONSE_BYTES,
            )
        except ProviderError as exc:
            raise GeminiProviderFailure(
                exc.category, request_id=exc.request_id, retry_after_seconds=exc.retry_after_seconds
            ) from None
        metadata = self._metadata(body)

        def fail(category: str, stage: GeminiRejectionStage | None = None) -> NoReturn:
            failure_metadata = GeminiFailureMetadata.model_validate(
                {
                    **metadata.model_dump(),
                    "rejection_stage": stage or metadata.rejection_stage,
                }
            )
            raise GeminiProviderFailure(category, metadata=failure_metadata, request_id=rid)

        # Preserve a validated block even if other fields of the failed response are malformed.
        if metadata.finish_reason in MODERATION_REASONS or metadata.block_reason not in (
            None,
            "BLOCK_REASON_UNSPECIFIED",
        ):
            fail("MODERATION_BLOCKED")
        try:
            response = _Response.model_validate(body)
        except (ValidationError, ValueError, TypeError):
            fail("INVALID_OUTPUT", metadata.rejection_stage or "RESPONSE_SCHEMA")
        feedback = response.prompt_feedback
        if feedback and (
            feedback.block_reason not in (None, "BLOCK_REASON_UNSPECIFIED")
            or any(rating.blocked for rating in feedback.safety_ratings)
        ):
            fail("MODERATION_BLOCKED")
        if not response.candidates:
            fail("GENERATION_FAILED", "RESPONSE_COMPLETION")
        candidate = response.candidates[0]
        if candidate.finish_reason in MODERATION_REASONS or any(
            rating.blocked for rating in candidate.safety_ratings
        ):
            fail("MODERATION_BLOCKED")
        if candidate.finish_reason != "STOP" or candidate.content is None:
            fail("GENERATION_FAILED", "RESPONSE_COMPLETION")
        images = [
            part.inline_data
            for part in candidate.content.parts
            if not part.thought and part.inline_data is not None
        ]
        if len(images) != 1:
            fail("GENERATION_FAILED" if not images else "INVALID_OUTPUT", "FINAL_IMAGE_COUNT")
        if metadata.usage is None:
            fail("INVALID_OUTPUT", metadata.rejection_stage or "USAGE_MISSING")
        if not metadata.usage.complete:
            fail("INVALID_OUTPUT", "USAGE_INCOMPLETE")
        if metadata.model_version is None or metadata.response_id is None:
            fail("INVALID_OUTPUT", "RESPONSE_IDENTITY")
        if (
            metadata.usage.candidates_token_count is None
            or metadata.usage.candidates_token_count > parameters.max_output_tokens
        ):
            fail("INVALID_OUTPUT", "OUTPUT_TOKENS")
        image = images[0]
        try:
            data = base64.b64decode(image.data, validate=True)
            if base64.b64encode(data).decode("ascii") != image.data:
                fail("INVALID_OUTPUT", "IMAGE_BASE64")
        except (binascii.Error, ValueError, UnicodeError):
            fail("INVALID_OUTPUT", "IMAGE_BASE64")
        try:
            width, height = _image_dimensions(data, image.mime_type)
        except ValueError:
            fail("INVALID_OUTPUT", "IMAGE_RASTER")
        return GeminiImageResult(
            image=data,
            mime_type=image.mime_type,
            width=width,
            height=height,
            usage=metadata.usage,
            model_version=metadata.model_version,
            response_id=metadata.response_id,
            request_id=rid,
        )

    def available_models(self) -> list[GeminiAvailability]:
        """List allowlisted generation models using GET only; never generate a test image."""
        result: list[GeminiAvailability] = []
        page_token: str | None = None
        seen_tokens: set[str] = set()
        seen_models: set[str] = set()
        for _ in range(20):
            params = {"pageSize": "1000"}
            if page_token:
                params["pageToken"] = page_token
            try:
                body, rid = self.http.request(
                    "GET", "/v1beta/models", self.headers(), params=params
                )
                page = _ModelsPage.model_validate(body)
            except ProviderError as exc:
                raise GeminiProviderFailure(exc.category, request_id=exc.request_id) from None
            except (ValidationError, ValueError, TypeError):
                raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid) from None
            for model in page.models:
                if model.name == f"models/{GEMINI_IMAGE_MODEL}":
                    if model.name in seen_models:
                        raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid)
                    seen_models.add(model.name)
                    if "generateContent" in model.supported_generation_methods:
                        if model.input_token_limit is None or model.output_token_limit is None:
                            raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid)
                        result.append(
                            GeminiAvailability(
                                model=GEMINI_IMAGE_MODEL,
                                input_token_limit=model.input_token_limit,
                                output_token_limit=model.output_token_limit,
                            )
                        )
            page_token = page.next_page_token
            if not page_token:
                return result
            secret = self.api_key.get_secret_value()
            if (
                page_token in seen_tokens
                or not page_token.isascii()
                or not page_token.isprintable()
                or any(c.isspace() for c in page_token)
                or secret in page_token
                or page_token in secret
            ):
                raise GeminiProviderFailure("INVALID_OUTPUT", request_id=rid)
            seen_tokens.add(page_token)
        raise GeminiProviderFailure("INVALID_OUTPUT")
