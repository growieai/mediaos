"""Checkpointed video planning. Exact script review precedes any media reservation."""

import json
import logging
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from uuid import UUID

from sqlalchemy import text

from app.ai.policy import TextAIPolicy
from app.billing.allowances import video_allowance
from app.config import get_settings
from app.db.repository import Repository, canonical_hash, engine, transaction
from app.media import service as media
from app.models.schemas import CarouselDraft, ResearchPack
from app.services.workflows import ConflictError, blocks, config_for, typed
from app.video import skills
from app.video.schemas import (
    CustomerPlanRequest,
    PlanDecision,
    PlanPayload,
    PlanRequest,
    PrepareMedia,
    VideoBrief,
    VideoScriptProposal,
    VideoValidation,
)

log = logging.getLogger("mediaos")


def context(repo, workflow):
    config = config_for(repo, workflow)
    research = typed(
        ResearchPack,
        repo.one("research_pack_versions", id=workflow["research_version_id"])["payload"],
    )
    asset = repo.one("content_asset_versions", id=workflow["asset_version_id"])["payload"]
    actual = {
        (path, fid)
        for path, block in blocks(typed(CarouselDraft, asset))
        if block.kind == "FACT"
        for fid in block.fact_ids
    }
    approved = {
        r["fact_id"]
        for r in repo.all("content_claims", asset_version_id=workflow["asset_version_id"])
        if (r["field_path"], r["fact_id"]) in actual
    }
    # Existing content QA validated these exact facts, including source and grant/date rules.
    # Unused facts in the same pack do not inherit that validation.
    research = typed(
        ResearchPack,
        research.model_copy(
            update={"facts": [f for f in research.facts if f.id in approved]}
        ).model_dump(mode="json"),
    )
    return config, research, asset


def details(repo, plan_id):
    row = repo.one("video_plans", id=plan_id)
    row["current"] = repo.connection.execute(
        text("SELECT video_plan_current(:id)"), {"id": plan_id}
    ).scalar_one()
    row["steps"] = repo.all("video_plan_steps", video_plan_id=plan_id)
    row["approvals"] = repo.all("video_plan_approvals", video_plan_id=plan_id)
    attempts = repo.all("video_model_attempts", video_plan_id=plan_id)
    # Never expose raw provider bodies, credentials or the full transport request.
    row["model_attempt"] = (
        {
            key: attempts[-1][key]
            for key in (
                "id",
                "status",
                "error_category",
                "expected_max_cost",
                "started_at",
                "ended_at",
            )
        }
        if attempts
        else None
    )
    if row["payload"] is not None:
        typed(PlanPayload, row["payload"])
    return row


def collection(repo, workflow_id):
    workflow = repo.one("workflow_runs", id=workflow_id)
    if not workflow["research_version_id"] or not workflow["asset_version_id"]:
        raise ConflictError("Complete source-backed content first")
    config, research, asset = context(repo, workflow)
    policies = repo.all("text_ai_policies")
    policy_row = max(policies, key=lambda p: p["version"]) if policies else None
    policy = typed(TextAIPolicy, policy_row["payload"]) if policy_row else None
    settings = get_settings()
    allowance = video_allowance(repo, workflow["influencer_id"])
    ready = bool(
        policy
        and policy.enabled
        and policy.expires_at > datetime.now(UTC)
        and settings.openai_api_key
    )
    return {
        "schema_version": 1,
        "allowance": allowance,
        "defaults": {
            "audience": ", ".join(config.audience)[:250],
            "objective": config.objective[:250],
            "language": asset["language"],
            "disclosure": asset["disclosure"],
            "target_duration_seconds": min(30, allowance["max_duration_seconds"]),
            "angle": research.opportunity_context.recommended_angle
            if research.opportunity_context
            else "",
        },
        "facts": [f.model_dump(mode="json") for f in research.facts],
        "plans": [
            details(repo, p["id"])
            for p in sorted(
                repo.all("video_plans", workflow_run_id=workflow_id), key=lambda p: p["version"]
            )
        ],
        "generation": {
            "mode": "mock" if settings.ai_mock_mode else "model-opt-in",
            "configured": ready,
            "policy_id": policy_row["id"] if policy_row else None,
            "policy_limit_usd": str(policy.per_run_usd) if policy else None,
            "notice": (
                "Mock writer: a credential-free rehearsal. Review the exact script; this is not a paid model or final video."
                if settings.ai_mock_mode
                else "One script model call requires your explicit consent and a current administrator policy. The displayed policy ceiling is not an expected charge."
            ),
        },
    }


def _step(conn, tenant, token, plan, stage, inputs, schema, operation):
    with conn.begin():
        repo = Repository(conn, tenant, token)
        sid = conn.execute(
            text("SELECT start_video_step(:p,:s,CAST(:i AS jsonb))"),
            {"p": plan["id"], "s": stage, "i": json.dumps(inputs, default=str)},
        ).scalar_one()
        step = repo.one("video_plan_steps", id=sid)
        if step["status"] == "SUCCEEDED":
            return typed(schema, step["output"])
    # Free deterministic/mock steps can safely recompute the exact unfinished checkpoint.
    try:
        result = typed(schema, operation().model_dump(mode="json"))
    except Exception:
        if conn.in_transaction():
            conn.rollback()
        with conn.begin():
            Repository(conn, tenant, token)
            conn.execute(text("SELECT fail_video_step(:s,'VIDEO_STEP_INVALID')"), {"s": sid})
        raise ConflictError(
            "Video step failed validation; inspect the saved plan and draft a revision"
        ) from None
    with conn.begin():
        Repository(conn, tenant, token)
        conn.execute(
            text("SELECT finish_video_step(:s,CAST(:r AS jsonb))"),
            {"s": sid, "r": result.model_dump_json()},
        )
    log.info(
        "video_skill_completed",
        extra={
            "tenant_id": str(tenant),
            "workflow_run_id": str(plan["workflow_run_id"]),
            "skill_run_id": str(step["skill_run_id"]),
            "attempt": 1,
            "state": stage,
            "correlation_id": str(plan["id"]),
        },
    )
    return result


def create_for_customer(tenant: UUID, token: str, workflow_id: UUID, data: CustomerPlanRequest):
    """Pin operating budgets on the server without turning them into a retail price."""
    existing_id = None
    with transaction(tenant, token) as repo:
        repo.require("OPERATOR")
        repo.one("workflow_runs", id=workflow_id)
        existing = repo.all("video_plans", idempotency_key=data.idempotency_key)
        if existing:
            row = existing[0]
            saved = typed(
                PlanRequest, {**row["request"], "idempotency_key": row["idempotency_key"]}
            )
            public_saved = saved.model_dump(mode="json", exclude={"model_policy_limit_usd"})
            if row["workflow_run_id"] != workflow_id or public_saved != data.model_dump(
                mode="json"
            ):
                raise ConflictError("Video idempotency conflict")
            # The existing request already pins its original budget. An explicit replay
            # resumes that request; it cannot create another model attempt or accept a
            # replacement policy. Current SQL allowance/policy guards still apply.
            existing_id = row["id"]
            private_request = saved
        else:
            maximum = None
            if data.allow_model_spend:
                policies = repo.all("text_ai_policies")
                row = max(policies, key=lambda p: p["version"]) if policies else None
                policy = typed(TextAIPolicy, row["payload"]) if row else None
                if (
                    not row
                    or row["id"] != data.model_policy_id
                    or not policy
                    or not policy.enabled
                    or policy.expires_at <= datetime.now(UTC)
                ):
                    raise ConflictError("Refresh the current drafting option before continuing")
                maximum = policy.per_run_usd
            private_request = typed(
                PlanRequest, {**data.model_dump(mode="json"), "model_policy_limit_usd": maximum}
            )
    if existing_id is not None:
        return execute(tenant, token, existing_id)
    return create(tenant, token, workflow_id, private_request)


def create(tenant: UUID, token: str, workflow_id: UUID, data: PlanRequest):
    request = data.model_dump(mode="json", exclude={"idempotency_key"})
    digest = canonical_hash({"workflow_run_id": workflow_id, "request": request})
    if (
        not get_settings().ai_mock_mode
        and data.proposal is None
        and (
            not data.allow_model_spend
            or not data.model_policy_id
            or data.model_policy_limit_usd is None
        )
    ):
        raise ConflictError("Explicit authorization is required before a paid script model call")
    with transaction(tenant, token) as repo:
        pid = repo.connection.execute(
            text("SELECT start_video_plan(:w,CAST(:r AS jsonb),:k,:h)"),
            {"w": workflow_id, "r": json.dumps(request), "k": data.idempotency_key, "h": digest},
        ).scalar_one()
    return execute(tenant, token, pid)


def execute(tenant: UUID, token: str, plan_id: UUID):
    with engine().connect() as conn:
        lock_key = f"video-plan:{tenant}:{plan_id}"
        with conn.begin():
            repo = Repository(conn, tenant, token)
            repo.require("OPERATOR")
            plan = repo.one("video_plans", id=plan_id)
            if plan["status"] != "CREATED":
                return details(repo, plan_id)
            locked = conn.execute(
                text("SELECT pg_try_advisory_lock(hashtextextended(:k,0))"), {"k": lock_key}
            ).scalar_one()
        if not locked:
            raise ConflictError("Video plan is already executing")
        try:
            with conn.begin():
                repo = Repository(conn, tenant, token)
                workflow = repo.one("workflow_runs", id=plan["workflow_run_id"])
                config, research, asset = context(repo, workflow)
                data = typed(
                    PlanRequest, {**plan["request"], "idempotency_key": plan["idempotency_key"]}
                )
            brief = _step(
                conn,
                tenant,
                token,
                plan,
                "BRIEF",
                {"request_hash": plan["input_hash"]},
                VideoBrief,
                lambda: VideoBrief(
                    audience=data.audience,
                    objective=data.objective,
                    angle=data.angle,
                    target_duration_seconds=data.target_duration_seconds,
                    language=asset["language"],
                    disclosure=asset["disclosure"],
                    opportunity_context=research.opportunity_context,
                    uncertainty=research.opportunity_context.uncertainty
                    if research.opportunity_context
                    else [],
                ),
            )
            cap = (plan.get("allowance") or {}).get("max_narration_characters")
            # Necessary lower bound: one whole fact, exact disclosure, three
            # nonempty creative blocks and four newlines. Do not run a writer
            # before its durable SCRIPT checkpoint. Final validation still applies.
            cannot_fit = cap is not None and (
                len(brief.disclosure)
                + min((len(fact.statement) for fact in research.facts), default=cap + 1)
                + 7
                > cap
            )
            if not get_settings().ai_mock_mode and data.proposal is None and not cannot_fit:
                from app.video.model import execute_script

                script = execute_script(conn, tenant, token, plan_id, brief, research, config)
                if script is None:
                    with conn.begin():
                        return details(Repository(conn, tenant, token), plan_id)
            else:
                script = _step(
                    conn,
                    tenant,
                    token,
                    plan,
                    "SCRIPT",
                    {
                        "brief": brief.model_dump(mode="json"),
                        "research": research.model_dump(mode="json"),
                        "prompt_version": skills.WRITER_VERSION,
                        "proposal": data.proposal.model_dump(mode="json")
                        if data.proposal
                        else None,
                        **({"narration_allowance": cap} if plan.get("allowance") else {}),
                    },
                    VideoScriptProposal,
                    lambda: data.proposal or skills.write_mock(brief, research, cap),
                )
            directed = _step(
                conn,
                tenant,
                token,
                plan,
                "DIRECTOR",
                {
                    "script": script.model_dump(mode="json"),
                    "prompt_version": skills.DIRECTOR_VERSION,
                },
                VideoScriptProposal,
                lambda: skills.direct(script),
            )

            def validate():
                with conn.begin():
                    Repository(conn, tenant, token)
                    value = conn.execute(
                        text("SELECT validate_video_plan(:p,CAST(:b AS jsonb),CAST(:s AS jsonb))"),
                        {
                            "p": plan_id,
                            "b": brief.model_dump_json(),
                            "s": directed.model_dump_json(),
                        },
                    ).scalar_one()
                    return typed(VideoValidation, value)

            validation = _step(
                conn,
                tenant,
                token,
                plan,
                "VALIDATOR",
                {
                    "brief": brief.model_dump(mode="json"),
                    "script": directed.model_dump(mode="json"),
                    "prompt_version": skills.VALIDATOR_VERSION,
                },
                VideoValidation,
                validate,
            )
            result = PlanPayload(brief=brief, script=directed, validation=validation)
            with conn.begin():
                repo = Repository(conn, tenant, token)
                conn.execute(
                    text("SELECT finish_video_plan(:p,CAST(:r AS jsonb))"),
                    {"p": plan_id, "r": result.model_dump_json()},
                )
                return details(repo, plan_id)
        finally:
            if conn.in_transaction():
                conn.rollback()
            with conn.begin():
                conn.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:k,0))"), {"k": lock_key}
                )


def review(tenant, token, plan_id, decision: PlanDecision):
    with transaction(tenant, token) as repo:
        repo.one("video_plans", id=plan_id)
        repo.connection.execute(
            text("SELECT review_video_plan(:p,:h,:d,CAST(:c AS jsonb),:comment)"),
            {
                "p": plan_id,
                "h": decision.plan_hash,
                "d": decision.decision,
                "c": decision.checks.model_dump_json(),
                "comment": decision.comment,
            },
        )
        return details(repo, plan_id)


def prepare(tenant, token, plan_id, data: PrepareMedia):
    digest = canonical_hash(
        {"video_plan_id": plan_id, "plan_hash": data.plan_hash, "profile_id": data.profile_id}
    )
    with transaction(tenant, token) as repo:
        repo.one("video_plans", id=plan_id)
        mid = repo.connection.execute(
            text("SELECT start_video_media_run(:p,:h,:profile,:k,:i)"),
            {
                "p": plan_id,
                "h": data.plan_hash,
                "profile": data.profile_id,
                "k": data.idempotency_key,
                "i": digest,
            },
        ).scalar_one()
        return media.details(repo, mid)


def estimate(repo, *, plan_id=None, media_id=None, profile_id=None):
    row = repo.one("media_runs", id=media_id) if media_id else details(repo, plan_id)
    profile = repo.one("media_profiles", id=profile_id or row["profile_id"])
    workflow = repo.one("workflow_runs", id=row["workflow_run_id"])
    if profile["influencer_id"] != workflow["influencer_id"]:
        raise LookupError("Media profile not found")
    script = row["script"] if media_id else row["payload"]["script"] if row["payload"] else None
    if script is None:
        raise ConflictError("Complete the typed script before estimating")
    characters = len(script["text"])
    estimated = round(len(script["text"].split()) / 2.5, 2)
    jobs = repo.all("media_jobs", media_run_id=media_id) if media_id else []
    speech = next(
        (j["result"] for j in jobs if j["stage"] == "SPEECH" and j["status"] == "SUCCEEDED"), None
    )
    measured = speech["duration_seconds"] if speech else None
    rates = profile["payload"]
    speech_cost = (
        Decimal(characters) / 1000 * Decimal(rates["tts_usd_per_1000_characters"])
    ).quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
    presenter_cost = Decimal(str(measured or estimated)).to_integral_value(
        rounding=ROUND_CEILING
    ) * Decimal(rates["avatar_usd_per_second"])
    policies = repo.all("media_spend_policies")
    policy = max(policies, key=lambda p: p["version"]) if policies else None
    blockers: list[str] = []
    allowance = video_allowance(repo, workflow["influencer_id"], media_id)
    if not allowance["can_generate"]:
        blockers.extend(item["message"] for item in allowance["blockers"])
    cap = allowance["max_narration_characters"]
    if cap is not None and characters > cap:
        blockers.append(
            "Complete narration exceeds this account allowance; revise without truncating factual evidence."
        )
    if measured is not None and measured > allowance["max_duration_seconds"]:
        blockers.append("Measured speech exceeds this account video duration allowance.")
    now = datetime.now(UTC)
    if profile != max(
        repo.all("media_profiles", influencer_id=workflow["influencer_id"]),
        key=lambda p: p["version"],
    ):
        blockers.append("Select the latest voice and presenter profile.")
    visual = repo.one("visual_config_versions", id=profile["visual_config_version_id"])
    if not visual["reference_sha256"] or visual != max(
        repo.all("visual_config_versions", influencer_id=workflow["influencer_id"]),
        key=lambda v: v["version"],
    ):
        blockers.append("Select the latest reviewed character reference.")
    if media_id and row["status"] in (
        "BLOCKED",
        "FAILED",
        "UNKNOWN_OUTCOME",
        "REJECTED",
        "APPROVED",
    ):
        blockers.append("This media request cannot start another paid stage.")
    if (
        row["asset_version_id"] != workflow["asset_version_id"]
        or row["research_version_id"] != workflow["research_version_id"]
        or row["qa_report_id"] != workflow["qa_report_id"]
    ):
        blockers.append("The parent revisions have changed.")
    if (not media_id and (not row["current"] or row["status"] != "APPROVED")) or (
        media_id and not media.details(repo, media_id)["plan_current"]
    ):
        blockers.append("Review and approve the exact current script.")
    checked = datetime.fromisoformat(rates["price_checked_at"].replace("Z", "+00:00"))
    if not now - timedelta(days=30) <= checked <= now:
        blockers.append("Refresh the dated provider rate card.")
    if not policy or not policy["enabled"] or policy["expires_at"] <= now:
        blockers.append("Configure a current spending policy.")
    else:
        total_run = sum((j["expected_max_cost"] for j in jobs), Decimal(0))
        daily = repo.connection.execute(
            text(
                "SELECT coalesce(sum(expected_max_cost),0) FROM media_jobs WHERE tenant_id=:t AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"
            ),
            {"t": repo.tenant_id},
        ).scalar_one()
        remaining = (Decimal(0) if speech else speech_cost) + (
            Decimal(0)
            if any(j["stage"] == "AVATAR_SUBMIT" and j["status"] == "SUCCEEDED" for j in jobs)
            else presenter_cost
        )
        if (
            total_run + remaining > policy["per_run_usd"]
            or daily + remaining > policy["per_day_usd"]
        ):
            blockers.append("Estimated remaining generation exceeds the current spending ceiling.")
    available = media.dependencies()
    if not available["live_enabled"]:
        blockers.append("Live media generation is disabled.")
    if not available["elevenlabs_configured"] or not available["heygen_configured"]:
        blockers.append("Voice and presenter credentials are required.")
    return {
        "schema_version": 1,
        "characters": characters,
        "estimated_duration_seconds": estimated,
        "measured_duration_seconds": measured,
        "speech_usd": str(speech_cost.quantize(Decimal("0.000001"))),
        "presenter_usd": str(presenter_cost.quantize(Decimal("0.000001"))),
        "total_usd": str((speech_cost + presenter_cost).quantize(Decimal("0.000001"))),
        "profile_id": profile["id"],
        "policy_id": policy["id"] if policy else None,
        "eligible": not blockers,
        "execution_enabled": available["live_enabled"],
        "blockers": blockers,
        "notice": "Provisional configured-rate media estimate, not a provider invoice or execution authorization. Script-model spending uses a separate text-model policy and is not included. Presenter duration is measured after audition; failed attempts retain cost reservations. Server gates recheck each stage.",
    }
