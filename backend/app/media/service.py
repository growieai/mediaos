"""Checkpoint before external calls; uncertain submissions are never automatically replayed."""

import hashlib
import io
import json
import logging
import os
import re
import shutil
from datetime import UTC, datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.billing.allowances import video_allowance
from app.config import get_settings
from app.db.repository import Repository, canonical_hash, engine, transaction
from app.media import files
from app.media.schemas import MediaDecision, MediaInput, ProfileInput, SpendPolicy
from app.media_providers.elevenlabs import ElevenLabs
from app.media_providers.heygen import HeyGen
from app.media_providers.higgsfield import Higgsfield
from app.media_providers.http import ProviderError
from app.rendering.service import visual_config
from app.services.workflows import ConflictError

log = logging.getLogger("mediaos")
TERMINAL = {"AWAITING_APPROVAL", "APPROVED", "REJECTED", "BLOCKED", "FAILED", "UNKNOWN_OUTCOME"}
STAGES = {
    "CREATED": "SPEECH",
    "SPEECH_READY": "IMAGE_UPLOAD",
    "IMAGE_READY": "AUDIO_UPLOAD",
    "ASSETS_READY": "AVATAR_SUBMIT",
    "AVATAR_PENDING": "AVATAR_POLL",
    "AVATAR_READY": "COMPOSE",
}


def dependencies():
    settings = get_settings()

    def present(value):
        return bool(value and value.get_secret_value())

    try:
        Higgsfield(
            settings.hf_api_key_id,
            settings.hf_api_key_secret,
            api_key=settings.hf_api_key,
        )
        higgsfield_configured = True
    except ProviderError:
        higgsfield_configured = False

    return {
        "live_enabled": settings.media_live_enabled,
        "elevenlabs_configured": present(settings.elevenlabs_api_key),
        "heygen_configured": present(settings.heygen_api_key),
        "higgsfield_configured": higgsfield_configured,
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "ffprobe_available": bool(shutil.which("ffprobe")),
        "text_mode": "mock" if settings.ai_mock_mode else "model-opt-in",
        "automatic_publishing": False,
        "required": [
            "approved source content",
            "versioned voice and price profile",
            "enabled unexpired spend policy",
            "human media review",
        ],
    }


def details(repo: Repository, run_id: UUID):
    row = repo.one("media_runs", id=run_id)
    row["plan_current"] = (
        repo.connection.execute(
            text("SELECT video_plan_current(:id)"), {"id": row["video_plan_id"]}
        ).scalar_one()
        if row["video_plan_id"]
        else not bool(repo.all("video_plans", workflow_run_id=row["workflow_run_id"]))
    )
    jobs = repo.all("media_jobs", media_run_id=run_id)
    # Signed provider URLs and filesystem locations never reach the console/logs.
    for job in jobs:
        if job["result"]:
            job["result"] = {k: v for k, v in job["result"].items() if k != "output_url"}
    row["jobs"] = jobs
    row["approvals"] = repo.all("media_approval_records", media_run_id=run_id)
    row["preflight"] = preflight(repo, row, jobs)
    return row


def preflight(repo: Repository, row: dict, jobs: list[dict]) -> dict:
    """Display the next server-permitted action; SQL rechecks before each reservation."""
    allowance = video_allowance(repo, row["influencer_id"], row["id"])
    blockers: list[dict] = []

    def block(code, message):
        blockers.append({"code": code, "message": message})

    status = row["status"]
    action = {
        "CREATED": "AUDITION",
        "SPEECH_READY": "CONTINUE_PAID",
        "IMAGE_READY": "CONTINUE_PAID",
        "ASSETS_READY": "CONTINUE_PAID",
        "AVATAR_PENDING": "RESUME_FREE",
        "AVATAR_READY": "RESUME_FREE",
        "AWAITING_APPROVAL": "REVIEW",
        "APPROVED": "DOWNLOAD",
    }.get(status, "NONE")
    current = repo.connection.execute(
        text("SELECT media_run_current(:r)"), {"r": row["id"]}
    ).scalar_one()
    if not current:
        block(
            "STALE_MEDIA",
            "Review the current source, script and character configuration before continuing.",
        )
    generated = repo.all("generated_visual_runs", media_run_id=row["id"])
    if status == "AVATAR_READY" and generated and generated[0]["status"] != "APPROVED":
        block(
            "GENERATED_VISUAL_REVIEW_REQUIRED",
            "Review and approve the exact generated scenes below before final composition.",
        )
    if action == "NONE":
        block(
            row.get("error_category") or "MEDIA_TERMINAL",
            "This saved request cannot continue. For a confirmed layout or duration failure, its video allowance is released and a revised script needs new approval. Provider costs are retained. Uncertain submissions require reconciliation.",
        )
        findings = repo.connection.execute(
            text(
                "SELECT details->'findings' FROM audit_events WHERE tenant_id=:t AND workflow_run_id=:w AND event_type='MEDIA_PREFLIGHT_BLOCKED' AND details->>'media_run_id'=:r ORDER BY created_at DESC LIMIT 1"
            ),
            {"t": repo.tenant_id, "w": row["workflow_run_id"], "r": str(row["id"])},
        ).scalar_one_or_none()
        for finding in findings or []:
            block(finding["code"], finding["message"])
    elif action in {"AUDITION", "CONTINUE_PAID", "RESUME_FREE"}:
        operator = repo.connection.execute(text("SELECT has_role('OPERATOR')")).scalar_one()
        if not operator:
            block(
                "OPERATOR_REQUIRED",
                "An operator must authorize video generation or resume processing.",
            )
        available = dependencies()
        if action == "RESUME_FREE":
            if not any(j["stage"] == "AVATAR_SUBMIT" and j["status"] == "SUCCEEDED" for j in jobs):
                block(
                    "SUBMISSION_REQUIRED",
                    "A saved successful avatar submission is required before free completion.",
                )
            if (
                allowance["status"] != "UNENROLLED"
                and allowance["reservation_status"] != "RESERVED"
            ):
                block(
                    "RESERVATION_REQUIRED",
                    "This video needs its existing reserved allowance before completion.",
                )
            required = (
                ["heygen_configured"]
                if status == "AVATAR_PENDING"
                else ["ffmpeg_available", "ffprobe_available"]
            )
        else:
            if not allowance["can_generate"]:
                blockers.extend(allowance["blockers"])
            required = [
                "live_enabled",
                "ffmpeg_available",
                "ffprobe_available",
                "elevenlabs_configured" if action == "AUDITION" else "heygen_configured",
            ]
            cap = allowance["max_narration_characters"]
            if cap is not None and len(row["script"]["text"]) > cap:
                block(
                    "NARRATION_ALLOWANCE",
                    "The complete narration exceeds this allowance. Revise it without truncating factual evidence.",
                )
            speech = next(
                (
                    j["result"]
                    for j in jobs
                    if j["stage"] == "SPEECH" and j["status"] == "SUCCEEDED"
                ),
                None,
            )
            if (
                cap is not None
                and speech
                and speech["duration_seconds"] > allowance["max_duration_seconds"]
            ):
                # This action only records a definite failure; it never submits paid work.
                action = "RECORD_FAILURE"
            policies = repo.all("media_spend_policies")
            policy = max(policies, key=lambda p: p["version"]) if policies else None
            now = datetime.now(UTC)
            profile = repo.one("media_profiles", id=row["profile_id"])["payload"]
            checked = datetime.fromisoformat(profile["price_checked_at"].replace("Z", "+00:00"))
            if not now - timedelta(days=30) <= checked <= now:
                block("RATE_CARD_EXPIRED", "Platform support must refresh the provider rate card.")
            if not policy or not policy["enabled"] or policy["expires_at"] <= now:
                block(
                    "MEDIA_BUDGET_UNAVAILABLE",
                    "Platform support must configure an enabled, current media budget.",
                )
            else:
                expected = (
                    (
                        Decimal(len(row["script"]["text"]))
                        * Decimal(profile["tts_usd_per_1000_characters"])
                        / 1000
                    ).quantize(Decimal("0.000001"), rounding=ROUND_CEILING)
                    if status == "CREATED"
                    else Decimal(
                        str(speech["duration_seconds"] if speech else 0)
                    ).to_integral_value(rounding=ROUND_CEILING)
                    * Decimal(profile["avatar_usd_per_second"])
                )
                spent = sum((j["expected_max_cost"] for j in jobs), Decimal(0)) + sum(
                    (
                        j["expected_max_cost"]
                        for j in repo.all("generated_visual_jobs", media_run_id=row["id"])
                    ),
                    Decimal(0),
                )
                daily = repo.connection.execute(
                    text(
                        "SELECT coalesce(sum(expected_max_cost),0) FROM (SELECT tenant_id,started_at,expected_max_cost FROM media_jobs UNION ALL SELECT tenant_id,started_at,expected_max_cost FROM generated_visual_jobs) jobs WHERE tenant_id=:t AND started_at>=date_trunc('day',clock_timestamp() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"
                    ),
                    {"t": repo.tenant_id},
                ).scalar_one()
                if (
                    spent + expected > policy["per_run_usd"]
                    or daily + expected > policy["per_day_usd"]
                ):
                    block(
                        "MEDIA_BUDGET_EXHAUSTED",
                        "The next generation would exceed the current media spending ceiling.",
                    )
        if action == "RECORD_FAILURE":
            blockers = [b for b in blockers if b["code"] in {"STALE_MEDIA", "OPERATOR_REQUIRED"}]
        elif any(not available.get(key) for key in required):
            block(
                "MEDIA_SETUP_REQUIRED",
                "Video processing needs platform setup before this step is available.",
            )
    return {
        "schema_version": 1,
        "action": action,
        "allowed": not blockers,
        "auto_resume": action == "RESUME_FREE" and not blockers,
        "blockers": blockers,
        "allowance": allowance,
    }


def workflow_media(repo: Repository, workflow_id: UUID):
    from app.voices.service import label_profiles

    workflow = repo.one("workflow_runs", id=workflow_id)
    return {
        "profiles": label_profiles(
            repo, repo.all("media_profiles", influencer_id=workflow["influencer_id"])
        ),
        "spend_policies": repo.all("media_spend_policies"),
        "dependencies": dependencies(),
        "allowance": video_allowance(repo, workflow["influencer_id"]),
        "runs": [
            details(repo, row["id"]) for row in repo.all("media_runs", workflow_run_id=workflow_id)
        ],
    }


def create_profile(tenant: UUID, token: str, influencer: UUID, data: ProfileInput):
    with transaction(tenant, token) as repo:
        repo.require("ADMIN")
        visual = repo.one("visual_config_versions", id=data.visual_config_version_id)
        _, reference = visual_config(visual)
        _portrait(reference, visual["reference_sha256"])
        result = repo.connection.execute(
            text("SELECT create_media_profile(:i,:v,CAST(:p AS jsonb))"),
            {
                "i": influencer,
                "v": data.visual_config_version_id,
                "p": data.payload.model_dump_json(),
            },
        ).scalar_one()
        return repo.one("media_profiles", id=result)


def spend_policy(tenant: UUID, token: str, data: SpendPolicy):
    with transaction(tenant, token) as repo:
        result = repo.connection.execute(
            text("SELECT set_media_spend_policy(CAST(:p AS jsonb))"), {"p": data.model_dump_json()}
        ).scalar_one()
        return repo.one("media_spend_policies", id=result)


def create(tenant: UUID, token: str, workflow_id: UUID, data: MediaInput):
    digest = canonical_hash(
        {
            "workflow_run_id": workflow_id,
            "profile_id": data.profile_id,
            "selected_paths": data.selected_paths,
        }
    )
    with transaction(tenant, token) as repo:
        run_id = repo.connection.execute(
            text("SELECT start_media_run(:w,:p,CAST(:paths AS jsonb),:k,:h)"),
            {
                "w": workflow_id,
                "p": data.profile_id,
                "paths": json.dumps(data.selected_paths),
                "k": data.idempotency_key,
                "h": digest,
            },
        ).scalar_one()
        return details(repo, run_id)


def _receipt(directory: Path, job: dict, result: dict | None = None):
    path = directory / f"receipt-{UUID(str(job['id']))}.json"
    if result is not None:
        envelope = {"job_id": str(job["id"]), "input_hash": job["input_hash"], "result": result}
        raw = json.dumps(
            envelope, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
        if len(raw) > 200_000 or path.is_symlink():
            raise ConflictError("Invalid media receipt")
        # Publish only a complete, fsynced receipt. A crash may orphan a temporary
        # file, but cannot expose a partial committed receipt or overwrite history.
        temporary = directory / f"receipt-{uuid4()}.partial"
        try:
            with temporary.open("xb") as handle:
                if os.name != "nt":
                    temporary.chmod(0o600)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
        return result
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_size > 200_000:
        raise ConflictError("Invalid media receipt")
    try:
        envelope = json.loads(path.read_bytes())
        if (
            set(envelope) != {"job_id", "input_hash", "result"}
            or envelope["job_id"] != str(job["id"])
            or envelope["input_hash"] != job["input_hash"]
            or not isinstance(envelope["result"], dict)
        ):
            raise ValueError
        return envelope["result"]
    except (ValueError, TypeError):
        raise ConflictError("Invalid media receipt") from None


def _finish(conn, tenant, token, job, result):
    with conn.begin():
        Repository(conn, tenant, token)
        conn.execute(
            text("SELECT finish_media_job(:j,CAST(:r AS jsonb))"),
            {"j": job["id"], "r": json.dumps(result)},
        )


def _safe_failure_request_id(value: str | None) -> str | None:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,255}", value):
        return None
    settings = get_settings()
    for name in (
        "elevenlabs_api_key",
        "heygen_api_key",
        "hf_api_key",
        "hf_api_key_id",
        "hf_api_key_secret",
        "gemini_api_key",
    ):
        secret = getattr(settings, name, None)
        credential_value = secret.get_secret_value() if secret else None
        if not credential_value:
            continue
        # Components of legacy combined credentials are secrets too. This is
        # metadata redaction only; authentication sends the copied value as-is.
        sensitive = (
            [credential_value, *credential_value.split(":")]
            if name == "hf_api_key"
            else [credential_value]
        )
        if any(part and (part in value or value in part) for part in sensitive):
            return None
    return value


def _fail(
    conn,
    tenant,
    token,
    job,
    category,
    retryable=False,
    unknown=False,
    retry_after=None,
    provider_request_id=None,
):
    with conn.begin():
        Repository(conn, tenant, token)
        conn.execute(
            text("SELECT fail_media_job(:j,:c,:r,:u,:delay,:provider_request_id)"),
            {
                "j": job["id"],
                "c": category,
                "r": retryable,
                "u": unknown,
                "delay": retry_after,
                "provider_request_id": _safe_failure_request_id(provider_request_id),
            },
        )
    log.warning(
        "media_job_failed",
        extra={
            "tenant_id": str(tenant),
            "workflow_run_id": str(job["workflow_run_id"]),
            "skill_run_id": str(job["skill_run_id"]),
            "attempt": job["attempt"],
            "error_category": category,
        },
    )


def _portrait(reference: Path | None, expected: str) -> tuple[bytes, str]:
    try:
        if (
            reference is None
            or reference.is_symlink()
            or not 0 < reference.stat().st_size <= 32_000_000
        ):
            raise ValueError
        raw = reference.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError
        with Image.open(io.BytesIO(raw)) as portrait:
            if portrait.format not in {"PNG", "JPEG"} or not all(
                0 < v <= 8192 for v in portrait.size
            ):
                raise ValueError
            mime = "image/png" if portrait.format == "PNG" else "image/jpeg"
            portrait.verify()
        return raw, mime
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ConflictError(
            "Speaking media requires an intact pinned PNG or JPEG portrait"
        ) from None


def _timeline_conflict(error: files.MediaTimelineError) -> ConflictError:
    findings = "; ".join(
        str(finding.get("code", "TIMELINE_REVISION_REQUIRED"))[:80]
        + ": "
        + str(finding.get("message", "Revise the approved video timeline."))[:240]
        for finding in error.findings[:5]
    )
    return ConflictError(
        "Video timeline needs revision before paid presenter generation. " + findings
    )


def _block_preflight(conn, tenant, token, run_id, category, findings=None):
    with conn.begin():
        repo = Repository(conn, tenant, token)
        safe = [
            {
                "code": str(f["code"])[:80],
                "message": str(f["message"])[:240],
                "block_id": str(f["block_id"])[:100] if f.get("block_id") is not None else None,
            }
            for f in (findings or [])[:5]
        ]
        conn.execute(
            text("SELECT block_media_preflight(:r,:c,CAST(:f AS jsonb))"),
            {"r": run_id, "c": category, "f": json.dumps(safe)},
        )
        return details(repo, run_id)


def _invoke(directory, row, job, profile, cfg, reference, successes, *, generated=None):
    settings = get_settings()
    stage = job["stage"]
    if stage == "COMPOSE":
        arguments = (
            directory,
            successes["AVATAR_POLL"]["output_url"],
            row["script"],
            successes["SPEECH"],
            job["input"]["visual_reference_sha256"],
            Path(cfg.regular_font_path),
            Path(cfg.bold_font_path),
        )
        return (
            files.compose(*arguments, generated=generated)
            if generated
            else files.compose(*arguments)
        )
    if stage == "SPEECH":
        assert settings.elevenlabs_api_key is not None
        result = ElevenLabs(settings.elevenlabs_api_key).speech(
            row["script"]["text"], profile["voice_id"], profile["tts_model"]
        )
        return files.store_speech(directory, result, row["script"]["text"], profile["tts_model"])
    assert settings.heygen_api_key is not None
    avatar = HeyGen(settings.heygen_api_key)
    if stage in {"IMAGE_UPLOAD", "AUDIO_UPLOAD"}:
        if stage == "IMAGE_UPLOAD":
            expected = job["input"]["visual_reference_sha256"]
            raw, mime = _portrait(reference, expected)
        else:
            expected = successes["SPEECH"]["audio_sha256"]
            raw = files.load_blob(directory, "speech.mp3", expected, 12_000_000)
            mime = "audio/mpeg"
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ConflictError("Media input bytes changed")
        uploaded = avatar.upload(raw, mime, str(job["request_id"]))
        return {
            "schema_version": 1,
            "provider": "heygen",
            **uploaded.model_dump(mode="json"),
            "sha256": expected,
        }
    if stage == "AVATAR_SUBMIT":
        submitted = avatar.create(
            successes["IMAGE_UPLOAD"]["asset_id"],
            successes["AUDIO_UPLOAD"]["asset_id"],
            submission=job["input"].get("heygen_submission"),
        )
        return {"schema_version": 1, "provider": "heygen", **submitted.model_dump(mode="json")}
    if stage == "AVATAR_POLL":
        polled = avatar.poll(successes["AVATAR_SUBMIT"]["request_id"])
        return {"schema_version": 1, "provider": "heygen", **polled.model_dump(mode="json")}
    return files.compose(
        directory,
        successes["AVATAR_POLL"]["output_url"],
        row["script"],
        successes["SPEECH"],
        job["input"]["visual_reference_sha256"],
        Path(cfg.regular_font_path),
        Path(cfg.bold_font_path),
    )


def execute(
    tenant: UUID,
    token: str,
    run_id: UUID,
    *,
    speech_only: bool = False,
    free_only: bool = False,
    preflight_only: bool = False,
):
    with engine().connect() as conn:
        with conn.begin():
            repo = Repository(conn, tenant, token)
            repo.require("OPERATOR")
            row = repo.one("media_runs", id=run_id)
            if row["status"] in TERMINAL:
                return details(repo, run_id)
            if free_only and row["status"] not in {"AVATAR_PENDING", "AVATAR_READY"}:
                raise ConflictError("Free resume only completes an already submitted video")
            if preflight_only and row["status"] not in {
                "CREATED",
                "SPEECH_READY",
                "IMAGE_READY",
                "ASSETS_READY",
            }:
                raise ConflictError("Only unsubmitted media can record a preflight failure")
            available = dependencies()
            required = [
                "live_enabled",
                "ffmpeg_available",
                "ffprobe_available",
            ]
            if row["status"] == "CREATED" or speech_only:
                required.append("elevenlabs_configured")
            if preflight_only:
                required = []
            elif free_only:
                required = (
                    ["heygen_configured"]
                    if row["status"] == "AVATAR_PENDING"
                    else ["ffmpeg_available", "ffprobe_available"]
                )
            elif not speech_only:
                required.append("heygen_configured")
            if not all(available.get(key) for key in required):
                raise ConflictError(
                    "Enable media and configure ElevenLabs and FFmpeg before voice preview"
                    if speech_only
                    else "Enable media and configure ElevenLabs, HeyGen and FFmpeg before execution"
                )
            locked = conn.execute(
                text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"),
                {"key": f"media:{tenant}:{run_id}"},
            ).scalar_one()
        if not locked:
            raise ConflictError("Media run is already executing")
        try:
            directory = files.media_directory(get_settings().media_storage_path, tenant, run_id)
            # One call advances local checkpoints, submits once, or performs one safe poll.
            for _ in range(7):
                with conn.begin():
                    repo = Repository(conn, tenant, token)
                    row = repo.one("media_runs", id=run_id)
                    if row["status"] in TERMINAL:
                        return details(repo, run_id)
                    if speech_only and row["status"] != "CREATED":
                        return details(repo, run_id)
                    if free_only and row["status"] not in {"AVATAR_PENDING", "AVATAR_READY"}:
                        raise ConflictError("Free resume cannot submit paid generation")
                    if row["next_poll_at"] and row["next_poll_at"] > datetime.now(UTC):
                        return details(repo, run_id)
                    jobs = repo.all("media_jobs", media_run_id=run_id)
                    active = next((j for j in jobs if j["status"] == "RUNNING"), None)
                    successes = {
                        j["stage"]: j["result"]
                        for j in sorted(jobs, key=lambda j: j["attempt"])
                        if j["status"] == "SUCCEEDED"
                    }
                    profile = repo.one("media_profiles", id=row["profile_id"])["payload"]
                    visual = repo.one("visual_config_versions", id=row["visual_config_version_id"])
                    cfg, reference = visual_config(visual)
                    _portrait(reference, visual["reference_sha256"])
                    allowance = video_allowance(repo, row["influencer_id"], run_id)
                if active:
                    # The advisory lock proves the prior executor ended. Recover a receipt,
                    # otherwise hold any submission which could have reached a provider.
                    try:
                        saved = _receipt(directory, active)
                    except (ConflictError, OSError):
                        saved = None
                    if saved is not None:
                        try:
                            if active["stage"] == "SPEECH":
                                files.validate_speech(directory, saved["audio_sha256"])
                            _finish(conn, tenant, token, active, saved)
                        except (files.MediaFileError, KeyError):
                            _fail(conn, tenant, token, active, "INVALID_MEDIA_OUTPUT")
                        except DBAPIError as exc:
                            if getattr(exc.orig, "sqlstate", None) != "23514":
                                # Keep the saved receipt recoverable after an operational
                                # database failure; do not mislabel it as a policy block.
                                raise
                            _fail(
                                conn,
                                tenant,
                                token,
                                active,
                                "POLICY_BLOCKED",
                                provider_request_id=saved.get("request_id")
                                if active["stage"] == "AVATAR_SUBMIT"
                                else None,
                            )
                    else:
                        safe = active["stage"] in {"AVATAR_POLL", "COMPOSE"}
                        _fail(
                            conn,
                            tenant,
                            token,
                            active,
                            "PROCESS_INTERRUPTED",
                            retryable=safe,
                            unknown=not safe,
                        )
                    with conn.begin():
                        return details(Repository(conn, tenant, token), run_id)
                if row["status"] == "CREATED":
                    try:
                        files.preflight_layout(
                            row["script"], Path(cfg.regular_font_path), Path(cfg.bold_font_path)
                        )
                    except files.MediaTimelineError as exc:
                        return _block_preflight(
                            conn, tenant, token, run_id, "TIMELINE_REVISION_REQUIRED", exc.findings
                        )
                    except files.MediaFileError:
                        raise ConflictError("Media layout must pass before paid speech") from None
                if row["status"] == "ASSETS_READY":
                    try:
                        files.validate_speech(directory, successes["SPEECH"]["audio_sha256"])
                    except files.MediaFileError:
                        raise ConflictError(
                            "Saved speech must contain decodable, non-silent audio before paid video"
                        ) from None
                if row["status"] in {"SPEECH_READY", "IMAGE_READY", "ASSETS_READY"}:
                    if (
                        allowance["max_narration_characters"] is not None
                        and successes["SPEECH"]["duration_seconds"]
                        > allowance["max_duration_seconds"]
                    ):
                        return _block_preflight(
                            conn, tenant, token, run_id, "SPEECH_DURATION_EXCEEDED"
                        )
                    try:
                        files.preflight_speech_layout(
                            directory,
                            row["script"],
                            successes["SPEECH"],
                            Path(cfg.regular_font_path),
                            Path(cfg.bold_font_path),
                        )
                    except files.MediaTimelineError as exc:
                        return _block_preflight(
                            conn, tenant, token, run_id, "TIMELINE_REVISION_REQUIRED", exc.findings
                        )
                    except files.MediaFileError:
                        raise ConflictError(
                            "Saved speech timing must pass before paid presenter generation"
                        ) from None
                if preflight_only:
                    with conn.begin():
                        return details(Repository(conn, tenant, token), run_id)
                with conn.begin():
                    repo = Repository(conn, tenant, token)
                    jid = conn.execute(
                        text("SELECT reserve_media_job(:r,:s,CAST(:p AS jsonb))"),
                        {
                            "r": run_id,
                            "s": STAGES[row["status"]],
                            "p": json.dumps(
                                {"schema_version": 1, "script_hash": row["script_hash"]}
                            ),
                        },
                    ).scalar_one()
                    job = repo.one("media_jobs", id=jid)
                    generated = None
                    if job["stage"] == "COMPOSE":
                        from app.generated_visuals.service import composition

                        generated = composition(repo, run_id)
                try:
                    arguments = (directory, row, job, profile, cfg, reference, successes)
                    result = (
                        _invoke(*arguments, generated=generated)
                        if generated
                        else _invoke(*arguments)
                    )
                    _receipt(directory, job, result)
                    try:
                        _finish(conn, tenant, token, job, result)
                    except DBAPIError as exc:
                        if getattr(exc.orig, "sqlstate", None) != "23514":
                            raise
                        _fail(
                            conn,
                            tenant,
                            token,
                            job,
                            "POLICY_BLOCKED",
                            provider_request_id=result.get("request_id")
                            if job["stage"] == "AVATAR_SUBMIT"
                            else None,
                        )
                except ProviderError as exc:
                    _fail(
                        conn,
                        tenant,
                        token,
                        job,
                        exc.category,
                        exc.retryable,
                        exc.category == "UNKNOWN_OUTCOME",
                        exc.retry_after_seconds,
                        exc.request_id,
                    )
                except files.MediaRetrievalError as exc:
                    _fail(
                        conn,
                        tenant,
                        token,
                        job,
                        "MEDIA_RETRIEVAL_UNAVAILABLE",
                        retryable=True,
                        retry_after=exc.retry_after_seconds,
                    )
                except (ConflictError, ValueError):
                    _fail(conn, tenant, token, job, "INVALID_MEDIA_OUTPUT")
                except (OSError, RuntimeError):
                    # A provider may have completed before a local write/process failed.
                    paid = job["stage"] in {
                        "SPEECH",
                        "AVATAR_SUBMIT",
                        "IMAGE_UPLOAD",
                        "AUDIO_UPLOAD",
                    }
                    _fail(conn, tenant, token, job, "LOCAL_EXECUTION_FAILED", unknown=paid)
                with conn.begin():
                    repo = Repository(conn, tenant, token)
                    finished_job = repo.one("media_jobs", id=job["id"])
                    if finished_job["status"] != "SUCCEEDED" or job["stage"] == "AVATAR_POLL":
                        return details(repo, run_id)
            with conn.begin():
                return details(Repository(conn, tenant, token), run_id)
        finally:
            if conn.in_transaction():
                conn.rollback()
            with conn.begin():
                conn.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"),
                    {"key": f"media:{tenant}:{run_id}"},
                )


def video(repo: Repository, run_id: UUID, export: bool = False):
    row = repo.one("media_runs", id=run_id)
    repo.connection.execute(
        text("SELECT check_media_access(:id,:approved)"), {"id": run_id, "approved": export}
    )
    directory = files.media_directory(get_settings().media_storage_path, repo.tenant_id, run_id)
    from app.generated_visuals.service import composition

    generated = composition(repo, run_id)
    data = files.validate_final(directory, row["manifest"])
    if generated:
        sidecar = json.loads(
            files.load_blob(
                directory, "captions.json", row["manifest"]["captions_sha256"], 1_000_000
            )
        )
        if (
            sidecar.get("generated_visuals", {}).get("manifest_hash") != generated["manifest_hash"]
            or sidecar.get("generated_visuals", {}).get("run_id") != generated["run_id"]
        ):
            raise ConflictError("Final video does not contain its exact reviewed generated scenes")
    return data


def audio(repo: Repository, run_id: UUID, expected_hash: str):
    # Ownership lookup keeps cross-tenant IDs indistinguishable from missing IDs.
    repo.one("media_runs", id=run_id)
    result = repo.connection.execute(
        text("SELECT check_media_audio_access(:id)"), {"id": run_id}
    ).scalar_one()
    if result["audio_sha256"] != expected_hash:
        raise ConflictError("Voice preview does not match the requested speech revision")
    return files.load_blob(
        files.media_directory(get_settings().media_storage_path, repo.tenant_id, run_id),
        "speech.mp3",
        expected_hash,
        12_000_000,
    )


def review(tenant: UUID, token: str, run_id: UUID, decision: MediaDecision):
    with transaction(tenant, token) as repo:
        repo.require("APPROVER")
        if decision.decision == "APPROVE":
            video(repo, run_id)
        repo.connection.execute(
            text("SELECT approve_media_run(:r,:h,:d,CAST(:c AS jsonb),:comment)"),
            {
                "r": run_id,
                "h": decision.manifest_hash,
                "d": decision.decision,
                "c": decision.checks.model_dump_json(),
                "comment": decision.comment,
            },
        )
        return details(repo, run_id)
