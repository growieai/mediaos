"""No DB, credentials or live providers: strict video writing transport fixtures."""

# ruff: noqa: F811
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from test_structured_model_unit import envelope, inputs  # noqa: F401

from app.ai.structured import ModelSelectionError, SelectionSettings
from app.db.repository import canonical_hash
from app.models.schemas import GrantFields, OpportunityResearch
from app.video import model
from app.video.schemas import VideoBrief
from app.video.skills import write_mock

SECRET = "test-only-video-key"


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


@pytest.fixture
def case(inputs):
    research, _, config, _ = inputs
    brief = VideoBrief(
        audience="Small businesses",
        objective="Review official eligibility",
        angle="Explain conditions before taking action",
        language=config.language,
        target_duration_seconds=30,
        disclosure=config.disclosure,
        uncertainty=["No promise of approval."],
    )
    return brief, research, config


def adapter(body, calls, *, status=200, settings=None, headers=None):
    def send(request):
        calls.append(request)
        return httpx.Response(status, json=body, headers=headers)

    return model.OpenAIVideoAdapter(
        settings or SelectionSettings(api_key=SecretStr(SECRET), model="selected-model"),
        httpx.MockTransport(send),
    )


def call(writer, case, **changes):
    return writer.write(
        *case,
        expected_request_hash=canonical_hash(writer.prepare(*case)),
        client_request_id=uuid4(),
        **changes,
    )


def test_paid_writer_request_pins_complete_narration_allowance(case):
    writer = model.OpenAIVideoAdapter(
        SelectionSettings(api_key=SecretStr(SECRET), model="selected-model"),
        max_narration_characters=150,
    )
    payload = writer.prepare(*case)
    context = json.loads(payload["input"][1]["content"])
    assert context["narration_allowance"]["max_characters_including_newlines"] == 150
    assert "never truncate" in context["narration_allowance"]["rule"]
    assert context["research"] == case[1].model_dump(mode="json")


def test_exact_typed_video_schema_and_complete_context(case):
    calls = []
    expected = write_mock(*case[:2])
    writer = adapter(envelope(expected.model_dump(mode="json")), calls)
    result = call(writer, case)
    assert result.script == expected and len(calls) == 1
    request = calls[0]
    assert str(request.url) == "https://api.openai.com/v1/responses"
    assert request.headers["x-client-request-id"]
    payload = json.loads(request.content)
    assert payload["store"] is False and "tools" not in payload
    context = json.loads(payload["input"][1]["content"])
    assert context == {
        "brief": case[0].model_dump(mode="json"),
        "research": case[1].model_dump(mode="json"),
        "character": case[2].model_dump(mode="json"),
    }
    assert "human review" in payload["input"][0]["content"]
    shape = payload["text"]["format"]
    assert shape["strict"] is True and shape["name"] == "video_script_proposal"
    for schema in (shape["schema"], *shape["schema"]["$defs"].values()):
        assert set(schema["required"]) == set(schema["properties"])
        assert schema["additionalProperties"] is False
    assert result.execution.adapter == model.ADAPTER_VERSION
    assert result.execution.prompt_version == model.PROMPT_VERSION
    assert result.execution.input_tokens == 123 and result.execution.output_tokens == 45
    assert result.execution.cost is None


@pytest.mark.parametrize(
    "change",
    [
        "fact",
        "reference",
        "schema",
        "missing_default",
        "missing_nullable",
        "extra",
        "disclosure",
        "language",
        "assembly",
        "hook",
        "key_echo",
    ],
)
def test_invalid_video_output_is_rejected_without_silent_repair(case, change):
    script = write_mock(*case[:2]).model_dump(mode="json")
    if change == "fact":
        script["blocks"][1]["text"] += " unsupported promise"
    elif change == "reference":
        script["blocks"][1]["fact_ids"] = [str(uuid4())]
    elif change == "schema":
        script["schema_version"] = "2"
    elif change == "missing_default":
        del script["schema_version"]
    elif change == "missing_nullable":
        del script["shots"][0]["overlay_text"]
    elif change == "extra":
        script["approved"] = True
    elif change == "disclosure":
        script["disclosure"] = script["blocks"][-1]["text"] = "Changed disclosure"
    elif change == "language":
        script["language"] = "en-GB"
    elif change == "assembly":
        script["text"] = "Not these blocks"
    elif change == "hook":
        script["blocks"][0]["role"] = "BODY"
    else:
        script["blocks"][0]["text"] = SECRET
    if change != "assembly":
        script["text"] = "\n".join(block["text"] for block in script["blocks"])
    calls = []
    with pytest.raises(ModelSelectionError, match="INVALID_OUTPUT") as error:
        call(adapter(envelope(script), calls), case)
    assert len(calls) == 1 and not error.value.retryable
    assert error.value.execution.input_tokens == 123
    assert SECRET not in str(error.value)


@pytest.mark.parametrize(
    "status,category",
    [
        (302, "PROVIDER_REJECTED"),
        (401, "PROVIDER_REJECTED"),
        (408, "UNKNOWN_OUTCOME"),
        (409, "UNKNOWN_OUTCOME"),
        (429, "RATE_LIMIT"),
        (503, "UNKNOWN_OUTCOME"),
    ],
)
def test_no_http_failure_retries_or_leaks_provider_body(case, status, category):
    calls = []
    with pytest.raises(ModelSelectionError, match=category) as error:
        call(
            adapter(
                {"detail": SECRET},
                calls,
                status=status,
                headers={"x-request-id": "prefix-" + SECRET, "retry-after": "1"},
            ),
            case,
        )
    assert len(calls) == 1 and not error.value.retryable
    assert error.value.execution.request_id is None
    assert SECRET not in repr(error.value.execution)


@pytest.mark.parametrize(
    "kind", ["timeout", "malformed", "oversize", "compressed", "deadline", "incomplete", "refusal"]
)
def test_unknown_or_unusable_results_are_held_once(case, monkeypatch, kind):
    calls = []
    body = envelope(write_mock(*case[:2]).model_dump(mode="json"))
    if kind == "incomplete":
        body["status"] = "incomplete"
    if kind == "refusal":
        body["output"][1]["content"] = [{"type": "refusal", "refusal": SECRET}]

    def send(request):
        calls.append(request)
        if kind == "timeout":
            raise httpx.ReadTimeout(SECRET)
        if kind == "malformed":
            return httpx.Response(200, content=b'{"partial":')
        if kind == "oversize":
            return httpx.Response(200, content=b"x" * 262145)
        return httpx.Response(
            200,
            json=body,
            headers={"content-encoding": "identity" if kind != "compressed" else "custom"},
        )

    if kind == "deadline":
        times = iter([0, 121])
        monkeypatch.setattr(model, "time", SimpleNamespace(monotonic=lambda: next(times)))
    writer = model.OpenAIVideoAdapter(
        SelectionSettings(api_key=SecretStr(SECRET), model="selected-model"),
        httpx.MockTransport(send),
    )
    with pytest.raises(ModelSelectionError) as error:
        call(writer, case)
    assert error.value.category == {"refusal": "REFUSAL", "incomplete": "INCOMPLETE"}.get(
        kind, "UNKNOWN_OUTCOME"
    )
    assert len(calls) == 1 and not error.value.retryable


def test_changed_pinned_input_and_unverified_research_prevent_network(case):
    calls = []
    writer = adapter({}, calls)
    with pytest.raises(ModelSelectionError, match="INVALID_INPUT"):
        writer.write(*case, expected_request_hash="0" * 64, client_request_id=uuid4())
    altered = deepcopy(case[1])
    altered.verification_status = "UNVERIFIED"
    with pytest.raises(ModelSelectionError, match="INVALID_INPUT"):
        writer.prepare(case[0], altered, case[2])
    assert calls == []


def test_secret_echo_metadata_is_removed_and_unknown_usage_stays_null(case):
    body = envelope(write_mock(*case[:2]).model_dump(mode="json"))
    body.update(
        id="prefix-" + SECRET,
        model="prefix-" + SECRET,
        usage={"input_tokens": "100", "output_tokens": True},
    )
    result = call(adapter(body, []), case)
    assert result.execution.response_id is result.execution.response_model is None
    assert (
        result.execution.input_tokens
        is result.execution.output_tokens
        is result.execution.cost
        is None
    )


def test_prompt_preserves_grant_qualifiers_and_opportunity_uncertainty(case):
    research = deepcopy(case[1])
    research.facts[0].fact_type = "GRANT"
    research.facts[0].grant = GrantFields(
        amount="up to 100",
        currency="EUR",
        eligible_geography=["Madrid"],
        eligible_business_type=["eligible small businesses"],
        opening_date=datetime.now(UTC).date(),
        deadline=(datetime.now(UTC) + timedelta(days=7)).date(),
        required_evidence=["official eligibility certificate"],
        eligibility_status="VERIFIED",
        field_evidence={"amount": "Exact qualified official amount"},
    )
    research.opportunity_context = OpportunityResearch(
        opportunity_id=uuid4(),
        opportunity_version_id=uuid4(),
        canonical_external_id="official-2026",
        audience_segment_id=uuid4(),
        relevance_score_id=uuid4(),
        editorial_decision_id=uuid4(),
        source_snapshot_ids=[research.facts[0].source_snapshot_id],
        opportunity_fact_ids=[research.facts[0].id],
        uncertainty=["Eligibility depends on the complete published criteria."],
        conflict_ids=[],
        fresh_until=datetime.now(UTC) + timedelta(days=1),
        recommended_angle="Check qualifications first",
    )
    writer = adapter({}, [])
    context = json.loads(writer.prepare(case[0], research, case[2])["input"][1]["content"])
    assert context["research"] == research.model_dump(mode="json")
