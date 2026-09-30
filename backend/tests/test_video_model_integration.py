"""Disposable PostgreSQL video writer contracts; all HTTP uses local fixtures."""

# ruff: noqa: F811
import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import create
from pydantic import SecretStr
from sqlalchemy.exc import DBAPIError
from test_media_integration import (  # noqa: F401
    forbid_media_network,
    media_identities,
    media_parent,
    sql,
)
from test_structured_model_unit import envelope
from test_text_ai_integration import configure

from app.ai import runtime
from app.ai.structured import OpenAISelectionAdapter, SelectionSettings
from app.config import get_settings
from app.db.repository import canonical_hash, engine, transaction
from app.models.schemas import ContentBrief, ResearchPack
from app.services.workflows import Runner, config_for, typed
from app.video import model, service
from app.video.schemas import PlanRequest, VideoBrief
from app.video.skills import write_mock


@pytest.fixture
def video_case(client, media_parent):
    identity, workflow, _ = media_parent
    policy = configure(client, identity)
    request = PlanRequest(
        idempotency_key=str(uuid4()),
        audience="Business owners",
        objective="Review official conditions",
        target_duration_seconds=30,
        allow_model_spend=True,
        model_policy_id=UUID(policy["id"]),
        model_policy_limit_usd=policy["payload"]["per_run_usd"],
    )
    payload = request.model_dump(mode="json", exclude={"idempotency_key"})
    pid = sql(
        identity,
        "SELECT start_video_plan(:w,CAST(:p AS jsonb),:k,:h)",
        {
            "w": UUID(workflow["id"]),
            "p": json.dumps(payload),
            "k": request.idempotency_key,
            "h": canonical_hash({"workflow_run_id": workflow["id"], "request": payload}),
        },
    )
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        current = repo.one("workflow_runs", id=UUID(workflow["id"]))
        config, research, asset = service.context(repo, current)
    brief = VideoBrief(
        audience=request.audience,
        objective=request.objective,
        angle=request.angle,
        target_duration_seconds=request.target_duration_seconds,
        language=asset["language"],
        disclosure=asset["disclosure"],
        uncertainty=research.opportunity_context.uncertainty
        if research.opportunity_context
        else [],
        opportunity_context=research.opportunity_context.model_dump(mode="json")
        if research.opportunity_context
        else None,
    )
    step = sql(identity, "SELECT start_video_step(:p,'BRIEF','{}'::jsonb)", {"p": pid})
    sql(
        identity,
        "SELECT finish_video_step(:s,CAST(:p AS jsonb))",
        {"s": step, "p": brief.model_dump_json()},
    )
    settings = SelectionSettings(
        api_key=SecretStr("test-video-model-key"),
        model=policy["payload"]["model"],
        max_output_tokens=policy["payload"]["max_output_tokens"],
        max_input_bytes=policy["payload"]["max_input_bytes"],
    )
    return {
        "identity": identity,
        "workflow": workflow,
        "id": pid,
        "brief": brief,
        "research": research,
        "config": config,
        "policy": policy,
        "request": model.OpenAIVideoAdapter(settings).prepare(brief, research, config),
    }


def attempt(case):
    return sql(
        case["identity"],
        "SELECT row_to_json(a)::jsonb FROM video_model_attempts a WHERE video_plan_id=:p",
        {"p": case["id"]},
    )


def reserve(case):
    return sql(
        case["identity"],
        "SELECT reserve_video_model_attempt(:p,:policy,CAST(:r AS jsonb),:h)",
        {
            "p": case["id"],
            "policy": UUID(case["policy"]["id"]),
            "r": json.dumps(case["request"]),
            "h": canonical_hash(case["request"]),
        },
    )


def run(case):
    identity = case["identity"]
    with engine().connect() as conn:
        return model.execute_script(
            conn,
            UUID(identity["tenant_id"]),
            identity["tokens"]["OPERATOR"],
            case["id"],
            case["brief"],
            case["research"],
            case["config"],
        )


@pytest.fixture
def writer(monkeypatch, video_case):
    settings = get_settings().model_copy(
        update={"ai_mock_mode": False, "openai_api_key": SecretStr("test-video-model-key")}
    )
    monkeypatch.setattr(model, "get_settings", lambda: settings)
    original = model.OpenAIVideoAdapter
    calls = []

    def install(handler=None):
        def send(request):
            calls.append(request)
            if handler:
                return handler(request)
            return httpx.Response(
                200,
                json=envelope(
                    write_mock(video_case["brief"], video_case["research"]).model_dump(mode="json")
                ),
            )

        monkeypatch.setattr(
            model,
            "OpenAIVideoAdapter",
            lambda config, *, max_narration_characters=None: original(
                config,
                httpx.MockTransport(send),
                max_narration_characters=max_narration_characters,
            ),
        )

    install()
    return calls, install


def test_video_attempt_is_committed_before_network_and_completes_telemetry(video_case, writer):
    case = video_case
    calls, install = writer
    expected = write_mock(case["brief"], case["research"])

    def send(request):
        saved = attempt(case)
        assert saved["status"] == "RUNNING" and saved["expected_max_cost"] > 0
        assert (
            sql(
                case["identity"],
                "SELECT status FROM video_plan_steps WHERE id=:s",
                {"s": UUID(saved["step_id"])},
            )
            == "RUNNING"
        )
        assert (
            sql(
                case["identity"],
                "SELECT status FROM skill_runs WHERE id=:s",
                {"s": UUID(saved["skill_run_id"])},
            )
            == "RUNNING"
        )
        assert (
            sql(
                case["identity"],
                "SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND usename=current_user AND state='idle in transaction'",
            )
            == 0
        )
        return httpx.Response(200, json=envelope(expected.model_dump(mode="json")))

    install(send)
    assert run(case) == expected
    saved = attempt(case)
    assert saved["status"] == "SUCCEEDED" and saved["execution"]["input_tokens"] == 123
    assert saved["execution"]["cost"] is None
    assert (
        sql(
            case["identity"],
            "SELECT input_tokens FROM cost_events WHERE skill_run_id=:s",
            {"s": UUID(saved["skill_run_id"])},
        )
        == 123
    )
    assert (
        sql(case["identity"], "SELECT status FROM video_plans WHERE id=:p", {"p": case["id"]})
        == "CREATED"
    )
    assert run(case) == expected and len(calls) == 1


@pytest.mark.parametrize("kind", ["timeout", "server", "rate", "invalid", "crash"])
def test_failed_or_ambiguous_video_writer_never_replays(video_case, writer, kind):
    calls, install = writer

    class Interrupted(BaseException):
        pass

    def send(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("do-not-expose", request=request)
        if kind == "crash":
            raise Interrupted()
        if kind == "invalid":
            return httpx.Response(200, json=envelope({"not": "a script"}))
        return httpx.Response(429 if kind == "rate" else 503, json={"detail": "do-not-expose"})

    install(send)
    if kind == "crash":
        with pytest.raises(Interrupted):
            run(video_case)
        assert attempt(video_case)["status"] == "RUNNING"
    else:
        assert run(video_case) is None
    assert run(video_case) is None and len(calls) == 1
    saved = attempt(video_case)
    expected = "FAILED" if kind in {"rate", "invalid"} else "UNKNOWN_OUTCOME"
    assert saved["status"] == expected
    assert (
        sql(
            video_case["identity"],
            "SELECT status FROM video_plan_steps WHERE id=:s",
            {"s": UUID(saved["step_id"])},
        )
        == expected
    )
    with pytest.raises(DBAPIError):
        reserve(video_case)


def test_unresolved_model_step_cannot_be_forged_completed(video_case):
    reserve(video_case)
    saved = attempt(video_case)
    with pytest.raises(DBAPIError):
        sql(
            video_case["identity"],
            "SELECT finish_video_step(:s,CAST(:p AS jsonb))",
            {
                "s": UUID(saved["step_id"]),
                "p": write_mock(video_case["brief"], video_case["research"]).model_dump_json(),
            },
        )
    assert attempt(video_case)["status"] == "RUNNING"


def test_video_attempt_tenancy_history_and_single_reservation(video_case, media_identities):
    def start(_):
        try:
            return reserve(video_case)
        except DBAPIError as error:
            assert error.orig.sqlstate == "23514"
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        attempts = list(pool.map(start, range(3)))
    assert sum(a is not None for a in attempts) == 1
    assert (
        sql(
            media_identities[1],
            "SELECT count(*) FROM video_model_attempts WHERE video_plan_id=:p",
            {"p": video_case["id"]},
        )
        == 0
    )
    with pytest.raises(DBAPIError):
        sql(
            video_case["identity"],
            "UPDATE video_model_attempts SET request='{}' WHERE video_plan_id=:p RETURNING id",
            {"p": video_case["id"]},
        )


def text_checkpoint(client, case, monkeypatch):
    identity = case["identity"]
    monkeypatch.setattr(get_settings(), "ai_mock_mode", False)
    monkeypatch.setattr(runtime, "execute_creator", lambda *args: False)
    workflow = create(client, identity, execute=False)
    Runner(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]).execute(
        UUID(workflow["id"])
    )
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        saved = repo.one("workflow_runs", id=UUID(workflow["id"]))
        assert saved["state"] == "CONTENT_GENERATING"
        research = typed(
            ResearchPack,
            repo.one("research_pack_versions", id=saved["research_version_id"])["payload"],
        )
        brief = typed(ContentBrief, repo.one("content_briefs", id=saved["brief_id"])["payload"])
        settings = SelectionSettings(
            api_key=SecretStr("never-used-key"),
            model=case["policy"]["payload"]["model"],
            max_output_tokens=case["policy"]["payload"]["max_output_tokens"],
            max_input_bytes=case["policy"]["payload"]["max_input_bytes"],
        )
        payload = OpenAISelectionAdapter(settings).prepare(
            research, brief, config_for(repo, saved), saved["influencer_version_id"]
        )

    def reserve_text():
        return sql(
            identity,
            "SELECT reserve_text_ai_attempt(:w,:policy,CAST(:p AS jsonb),:h)",
            {
                "w": UUID(workflow["id"]),
                "policy": UUID(case["policy"]["id"]),
                "p": json.dumps(payload),
                "h": canonical_hash(payload),
            },
        )

    return reserve_text


@pytest.mark.parametrize("first", ["text", "video", "concurrent"])
def test_shared_daily_model_call_ceiling_in_both_directions(client, video_case, monkeypatch, first):
    case = video_case
    reserve_text = text_checkpoint(client, case, monkeypatch)
    case["policy"] = configure(client, case["identity"], max_calls_per_day=1)
    case.update(next_plan(case))
    if first == "concurrent":

        def perform(operation):
            try:
                return operation()
            except DBAPIError as error:
                assert error.orig.sqlstate == "23514"
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(perform, [reserve_text, lambda: reserve(case)]))
        assert sum(result is not None for result in results) == 1
    else:
        before, after = (
            (reserve_text, lambda: reserve(case))
            if first == "text"
            else (lambda: reserve(case), reserve_text)
        )
        before()
        with pytest.raises(DBAPIError) as blocked:
            after()
        assert "budget" in blocked.value.orig.diag.message_primary


@pytest.mark.parametrize("first", ["text", "video"])
def test_shared_daily_dollar_reservations_include_the_other_writer(
    client, video_case, monkeypatch, first
):
    case = video_case
    reserve_text = text_checkpoint(client, case, monkeypatch)
    if first == "text":
        aid = reserve_text()
        amount = sql(
            case["identity"],
            "SELECT expected_max_cost FROM text_ai_attempts WHERE id=:a",
            {"a": aid},
        )

        def after():
            return reserve(case)
    else:
        aid = reserve(case)
        amount = sql(
            case["identity"],
            "SELECT expected_max_cost FROM video_model_attempts WHERE id=:a",
            {"a": aid},
        )
        after = reserve_text
    # PostgreSQL division retains trailing scale; the policy accepts six decimal places.
    # Reservations are already rounded upward to a micro-dollar, so this is exact.
    ceiling = format(amount.quantize(Decimal("0.000001")), "f")
    assert Decimal(ceiling) == amount
    case["policy"] = configure(client, case["identity"], per_day_usd=ceiling)
    case.update(next_plan(case))
    with pytest.raises(DBAPIError) as blocked:
        after()
    assert "budget" in blocked.value.orig.diag.message_primary


def next_plan(case, *, allow_model_spend=True, consent_limit=None):
    payload = sql(
        case["identity"], "SELECT request FROM video_plans WHERE id=:p", {"p": case["id"]}
    )
    payload["allow_model_spend"] = allow_model_spend
    payload["model_policy_id"] = case["policy"]["id"] if allow_model_spend else None
    payload["model_policy_limit_usd"] = (
        (consent_limit or case["policy"]["payload"]["per_run_usd"]) if allow_model_spend else None
    )
    pid = sql(
        case["identity"],
        "SELECT start_video_plan(:w,CAST(:p AS jsonb),:k,:h)",
        {
            "w": UUID(case["workflow"]["id"]),
            "p": json.dumps(payload),
            "k": str(uuid4()),
            "h": canonical_hash({"workflow_run_id": case["workflow"]["id"], "request": payload}),
        },
    )
    sid = sql(case["identity"], "SELECT start_video_step(:p,'BRIEF','{}'::jsonb)", {"p": pid})
    sql(
        case["identity"],
        "SELECT finish_video_step(:s,CAST(:p AS jsonb))",
        {"s": sid, "p": case["brief"].model_dump_json()},
    )
    return {**case, "id": pid}


@pytest.mark.parametrize("limit", ["max_calls_per_run", "per_run_usd"])
def test_workflow_caps_retain_earlier_video_reservations_across_new_plans(
    client, video_case, limit
):
    case = video_case
    aid = reserve(case)
    amount = sql(
        case["identity"],
        "SELECT expected_max_cost FROM video_model_attempts WHERE id=:a",
        {"a": aid},
    )
    ceiling = format(amount.quantize(Decimal("0.000001")), "f")
    assert Decimal(ceiling) == amount
    case["policy"] = configure(
        client, case["identity"], **{limit: 1 if limit == "max_calls_per_run" else ceiling}
    )
    newer = next_plan(case)
    with pytest.raises(DBAPIError) as blocked:
        reserve(newer)
    assert "budget" in blocked.value.orig.diag.message_primary


def test_sql_requires_explicit_model_spend_consent(video_case):
    denied = next_plan(video_case, allow_model_spend=False)
    with pytest.raises(DBAPIError) as error:
        reserve(denied)
    assert "authorization" in error.value.orig.diag.message_primary


def test_revised_plan_during_inference_cannot_commit_old_result(video_case, writer):
    calls, install = writer

    def send(request):
        next_plan(video_case)
        return httpx.Response(
            200,
            json=envelope(
                write_mock(video_case["brief"], video_case["research"]).model_dump(mode="json")
            ),
        )

    install(send)
    assert run(video_case) is None
    saved = attempt(video_case)
    assert saved["status"] == "FAILED" and saved["error_category"] == "INPUT_CHANGED"
    assert saved["result"] is None and saved["execution"]["input_tokens"] == 123
    assert run(video_case) is None and len(calls) == 1


def test_replaced_displayed_policy_requires_new_consent_before_network(client, video_case, writer):
    configure(client, video_case["identity"], per_run_usd="2")
    with pytest.raises(DBAPIError) as blocked:
        run(video_case)
    assert "consent" in blocked.value.orig.diag.message_primary
    assert writer[0] == []
    assert (
        sql(
            video_case["identity"],
            "SELECT count(*) FROM video_model_attempts WHERE video_plan_id=:p",
            {"p": video_case["id"]},
        )
        == 0
    )


@pytest.mark.parametrize("limit", ["0.000001", "2"])
def test_model_reservation_respects_exact_acknowledged_cap(video_case, writer, limit):
    with pytest.raises(DBAPIError):
        denied = next_plan(video_case, consent_limit=limit)
        run(denied)
    assert writer[0] == []
