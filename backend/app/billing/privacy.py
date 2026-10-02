"""Customer product views exclude operational provider prices, budgets and receipts.

These projections never change stored artifacts or execution permissions. Financial facts
in source/research/content remain intact; only identified operational records are projected.
Internal financial tools require the separate database-proved platform owner identity.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text

from app.db.repository import Repository

ATTEMPT_FIELDS = frozenset(
    {
        "id",
        "workflow_run_id",
        "media_run_id",
        "generated_visual_run_id",
        "video_plan_id",
        "skill_run_id",
        "skill_identifier",
        "skill_id",
        "cycle_id",
        "skill_version",
        "input_schema_version",
        "output_schema_version",
        "attempt",
        "stage",
        "step_key",
        "block_id",
        "status",
        "retryable",
        "retry_at",
        "error_category",
        "started_at",
        "ended_at",
        "created_at",
        "latency_ms",
        "is_mock",
        "asset_version_id",
        "research_version_id",
        "brief_id",
        "qa_report_id",
        "source_snapshot_id",
    }
)
ARTIFACT_RESULT_FIELDS = frozenset(
    {
        "schema_version",
        "status",
        "audio_sha256",
        "audio_size_bytes",
        "duration_seconds",
        "image_sha256",
        "image_size_bytes",
        "mime_type",
        "width",
        "height",
        "video_sha256",
        "video_size_bytes",
        "size_bytes",
        "fps",
        "sample_rate",
        "channels",
        "manifest_hash",
        "block_id",
        "portrait_sha256",
        "alignment_sha256",
        "narration_sha256",
        "speech_sha256",
        "source_video_sha256",
        "source_video_size_bytes",
        "source_width",
        "source_height",
        "normalization",
        "video_codec",
        "audio_codec",
        "audio_present",
        "qa_status",
    }
)
MANIFEST_FIELDS = ARTIFACT_RESULT_FIELDS | frozenset(
    {
        "generated_visual_run_id",
        "media_run_id",
        "video_plan_id",
        "plan_hash",
        "script_hash",
        "profile_id",
        "profile_hash",
        "visual_reference_sha256",
        "image_manifest_hash",
        "illustrative",
        "captions_sha256",
        "caption_text",
        "disclosure",
        "disclosure_burned_in",
    }
)
RUN_FIELDS = frozenset(
    {
        "id",
        "schema_version",
        "sequence",
        "workflow_run_id",
        "influencer_id",
        "version",
        "asset_version_id",
        "research_version_id",
        "qa_report_id",
        "content_approval_record_id",
        "profile_id",
        "visual_config_version_id",
        "character_config_version_id",
        "video_plan_id",
        "selected_paths",
        "media_run_id",
        "plan_hash",
        "script",
        "script_hash",
        "idempotency_key",
        "input_hash",
        "status",
        "manifest",
        "manifest_hash",
        "image_manifest",
        "image_manifest_hash",
        "qa_result",
        "next_poll_at",
        "error_category",
        "created_at",
        "updated_at",
        "ended_at",
        "current",
        "plan_current",
        "next_stage",
        "approvals",
        "preflight",
        "request",
        "payload",
        "allowance",
        "validation",
        "validation_hash",
    }
)
PROFILE_FIELDS = frozenset(
    {
        "id",
        "schema_version",
        "influencer_id",
        "version",
        "visual_config_version_id",
        "character_config_version_id",
        "content_hash",
        "created_at",
        "display_name",
    }
)
AUDIT_FIELDS = frozenset(
    {
        "id",
        "event_type",
        "workflow_run_id",
        "actor_id",
        "correlation_id",
        "created_at",
        "from_state",
        "to_state",
        "sequence",
    }
)
AUDIT_DETAIL_FIELDS = frozenset(
    {
        "from",
        "to",
        "from_state",
        "to_state",
        "state",
        "decision",
        "asset_version_id",
        "research_version_id",
        "qa_report_id",
        "approval_record_id",
        "skill_run_id",
        "media_run_id",
        "video_plan_id",
        "render_run_id",
        "step_key",
        "attempt",
        "version",
    }
)
PLAN_REQUEST_FIELDS = frozenset(
    {
        "audience",
        "objective",
        "angle",
        "target_duration_seconds",
        "proposal",
        "allow_model_spend",
        "model_policy_id",
    }
)


def _pick(record: dict, fields: frozenset[str]) -> dict:
    return {key: value for key, value in record.items() if key in fields}


def platform_operator(repo: Repository) -> bool:
    """Tenant ADMIN alone never grants access to the platform's financial controls."""
    return repo.connection.execute(text("SELECT billing_platform_operator()")).scalar_one() is True


def require_platform_operator(repo: Repository) -> None:
    if not platform_operator(repo):
        raise PermissionError("Platform operator permission required")


def attempts(records: list[dict], *, artifact_result: bool = False) -> list[dict]:
    result = []
    for record in records:
        item = _pick(record, ATTEMPT_FIELDS)
        item["execution_mode"] = (
            "MOCK"
            if record.get("is_mock") or record.get("provider") == "mock"
            else "DETERMINISTIC"
            if record.get("provider") == "deterministic"
            else "MODEL"
        )
        if artifact_result:
            item["result"] = (
                _pick(record["result"], ARTIFACT_RESULT_FIELDS)
                if isinstance(record.get("result"), dict)
                else None
            )
        result.append(item)
    return result


def _reviewed(profile: dict) -> bool:
    try:
        checked = datetime.fromisoformat(
            profile["payload"]["price_checked_at"].replace("Z", "+00:00")
        )
        now = datetime.now(UTC)
        return now - timedelta(days=30) < checked <= now
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def profiles(records: list[dict]) -> list[dict]:
    return [{**_pick(record, PROFILE_FIELDS), "reviewed": _reviewed(record)} for record in records]


def media_dependencies(data: dict) -> dict:
    processing = bool(data.get("ffmpeg_available") and data.get("ffprobe_available"))
    return {
        "live_enabled": bool(data.get("live_enabled")),
        "voice_generation_ready": bool(data.get("elevenlabs_configured") and processing),
        "presenter_generation_ready": bool(data.get("heygen_configured") and processing),
        "processing_ready": processing,
        "automatic_publishing": False,
        "text_mode": data.get("text_mode", "mock"),
        "required": [
            "approved source content",
            "reviewed voice",
            "available plan allowance",
            "human media review",
        ],
    }


def visual_dependencies(data: dict) -> dict:
    return {
        "live_enabled": bool(data.get("live_enabled")),
        "image_generation_ready": bool(data.get("gemini_configured")),
        # Saved clips can still finish when the new-generation flag is disabled.
        "clip_generation_ready": bool(data.get("higgsfield_configured")),
        "upload_ready": bool(
            data.get("upload_hosts_configured") and data.get("public_hosts_configured")
        ),
        "output_ready": bool(data.get("output_hosts_configured")),
        "automatic_publishing": False,
    }


def media_run(data: dict) -> dict:
    result = _pick(data, RUN_FIELDS)
    if "manifest" in data:
        result["manifest"] = media_manifest(data["manifest"])
    if isinstance(data.get("preflight"), dict) and "blockers" in data["preflight"]:
        result["preflight"] = {
            **data["preflight"],
            "blockers": customer_blockers(data["preflight"].get("blockers", [])),
        }
    result["jobs"] = attempts(data.get("jobs", []), artifact_result=True)
    return result


def media_collection(data: dict) -> dict:
    return {
        "profiles": profiles(data.get("profiles", [])),
        "dependencies": media_dependencies(data.get("dependencies", {})),
        "allowance": data.get("allowance"),
        "runs": [media_run(record) for record in data.get("runs", [])],
    }


def visual_run(data: dict) -> dict:
    result = _pick(data, RUN_FIELDS)
    for field in ("manifest", "image_manifest"):
        if field in data:
            result[field] = media_manifest(data[field])
    result["jobs"] = attempts(data.get("jobs", []))
    return result


def media_manifest(data: dict | None) -> dict | None:
    """Expose exact file proof while retaining the original opaque approval hash.

    SQL stores image-generation receipts inside its immutable manifest. Projection
    strips their accounting and provider URLs; it never re-hashes or changes storage.
    """
    if not isinstance(data, dict):
        return None
    result = _pick(data, MANIFEST_FIELDS)
    if "shots" in data:
        result["shots"] = []
        for shot in data["shots"]:
            public = _pick(
                shot, frozenset({"block_id", "direction", "duration_seconds", "image_sha256"})
            )
            for kind in ("image", "video"):
                if isinstance(shot.get(kind), dict):
                    public[kind] = _pick(shot[kind], ARTIFACT_RESULT_FIELDS)
            result["shots"].append(public)
    for kind in ("speech", "presenter", "image", "video"):
        if isinstance(data.get(kind), dict):
            result[kind] = _pick(data[kind], ARTIFACT_RESULT_FIELDS)
    return result


def visual_collection(data: dict) -> dict:
    reviewed_profiles = profiles(data.get("profiles", []))
    deps = visual_dependencies(data.get("dependencies", {}))
    return {
        "profiles": reviewed_profiles,
        "dependencies": deps,
        "generation_ready": bool(
            deps["live_enabled"]
            and deps["image_generation_ready"]
            and any(p["reviewed"] for p in reviewed_profiles)
        ),
        "run": visual_run(data["run"]) if data.get("run") else None,
    }


def video_plan(data: dict) -> dict:
    result = _pick(data, RUN_FIELDS)
    if isinstance(result.get("request"), dict):
        result["request"] = _pick(result["request"], PLAN_REQUEST_FIELDS)
    result["steps"] = attempts(data.get("steps", []))
    result["model_attempt"] = (
        attempts([data["model_attempt"]])[0] if data.get("model_attempt") else None
    )
    return result


def video_collection(data: dict) -> dict:
    generation = data.get("generation", {})
    return {
        "schema_version": data.get("schema_version", 1),
        "allowance": data.get("allowance"),
        "defaults": data.get("defaults", {}),
        "facts": data.get("facts", []),
        "plans": [video_plan(record) for record in data.get("plans", [])],
        "generation": {
            "mode": generation.get("mode", "mock"),
            "configured": bool(generation.get("configured")),
            "policy_id": generation.get("policy_id"),
            "notice": "Review the exact script before creating and approving its video.",
        },
    }


def video_estimate(data: dict) -> dict:
    result = _pick(
        data,
        frozenset(
            {
                "schema_version",
                "characters",
                "estimated_duration_seconds",
                "measured_duration_seconds",
                "profile_id",
                "eligible",
                "execution_enabled",
                "blockers",
            }
        ),
    )
    result["notice"] = (
        "Generation availability and duration are checked again before execution. Your plan allowance and approval requirements apply."
    )
    result["blockers"] = customer_blockers(data.get("blockers", []))
    return result


def customer_blockers(records: list) -> list:
    """Project operational readiness copy, never source or creative financial facts."""
    messages = {
        "RATE_CARD_EXPIRED": "Generation setup needs a platform update. Contact support.",
        "MEDIA_BUDGET_UNAVAILABLE": "Generation is temporarily unavailable. Contact support.",
        "MEDIA_BUDGET_EXHAUSTED": "Generation is temporarily unavailable. Try later or contact support.",
    }
    result: list[dict[str, Any] | str] = []
    for record in records:
        if isinstance(record, dict):
            item = {key: record[key] for key in ("code", "message") if key in record}
            code = item.get("code")
            message = str(item.get("message", ""))
            if code in messages:
                item["message"] = messages[code]
            elif _operational_finance_message(message):
                item["message"] = (
                    "This request needs platform support before it can continue. "
                    "Uncertain submissions require review before trying again."
                )
            result.append(item)
        elif isinstance(record, str):
            result.append(
                "Generation is temporarily unavailable. Contact support."
                if _operational_finance_message(record)
                else record
            )
    return result


def _operational_finance_message(message: str) -> bool:
    lower = message.lower()
    return any(
        term in lower
        for term in (
            "provider cost",
            "provider rate",
            "rate card",
            "spending ceiling",
            "spending policy",
            "media budget",
            "cost reservation",
        )
    )


def workflow_artifacts(data: dict) -> dict:
    result = dict(data)
    result["skill_runs"] = attempts(data.get("skill_runs", []))
    result.pop("cost_events", None)
    return result


def audit(records: list[dict]) -> list[dict]:
    return [
        {
            **_pick(record, AUDIT_FIELDS),
            "details": _pick(record.get("details", {}), AUDIT_DETAIL_FIELDS),
        }
        for record in records
    ]


def dashboard(data: dict) -> dict:
    result = dict(data)
    result["metrics"] = {
        key: value
        for key, value in data.get("metrics", {}).items()
        if key not in {"model_cost", "model_tokens"}
    }
    result.pop("usage_scope", None)
    result.pop("usage_currency", None)
    result["dependencies"] = [
        {
            **dependency,
            "action": "Drafting needs platform setup before it is available. Contact support.",
        }
        if dependency.get("id") == "grounded_writing"
        else dependency
        for dependency in data.get("dependencies", [])
    ]
    result["notice"] = (
        "Saved research, drafts and measured post outcomes are shown here. Unmeasured outcomes remain unknown."
    )
    return result


def research_cycle(data: dict) -> dict:
    result = dict(data)
    result["attempts"] = []
    for record in data.get("attempts", []):
        attempt = attempts([record])[0]
        outcome = record.get("result")
        attempt["result"] = (
            _pick(
                outcome,
                frozenset(
                    {
                        "id",
                        "attempt_id",
                        "status",
                        "output",
                        "ended_at",
                        "latency_ms",
                        "error_category",
                        "retryable",
                        "retry_at",
                    }
                ),
            )
            if isinstance(outcome, dict)
            else None
        )
        result["attempts"].append(attempt)
    result["audit"] = audit(data.get("audit", []))
    result["ingestions"] = [ingestion_run(record) for record in data.get("ingestions", [])]
    return result


def story_generation(data):
    """Keep the validated story envelope while projecting its operational cycle."""
    from app.organization.schemas import ResearchCycleDetail

    cycle = ResearchCycleDetail.model_validate(research_cycle(data.cycle.model_dump()))
    return data.model_copy(update={"cycle": cycle})


def ingestion_run(data: dict) -> dict:
    result = dict(data)
    result["counters"] = {
        key: value
        for key, value in data.get("counters", {}).items()
        if key not in {"cost", "input_tokens", "output_tokens", "model_calls"}
    }
    return result


def ingestion_detail(data: dict) -> dict:
    return {**data, "run": ingestion_run(data["run"])}


def community(data: Any) -> Any:
    if isinstance(data, list):
        return [community(record) for record in data]
    result = dict(data)
    if "attempts" in data:
        result["attempts"] = attempts(data["attempts"])
    if "reviews" in data:
        result["reviews"] = [community(record) for record in data["reviews"]]
    return result


def delivery(data: Any) -> Any:
    if isinstance(data, list):
        return [delivery(record) for record in data]
    result = dict(data)
    result["attempts"] = attempts(data.get("attempts", []))
    return result
