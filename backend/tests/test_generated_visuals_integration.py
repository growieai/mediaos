"""Disposable generated-visual SQL/API guards; synthetic receipts never call providers."""

# ruff: noqa: F811
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_media_integration import (  # noqa: F401
    aged_media_prices,
    budget,
    budget_payload,
    decision,
    finish,
    forbid_media_network,
    media_identities,
    media_parent,
    prepare_until,
    reserve,
    sql,
    synthetic_result,
)
from test_media_integration import (
    row as media_row,
)
from test_video_allowances import enroll_media
from test_video_plans import approve_plan, create_plan, mock_writer, prepare_media  # noqa: F401

from app.db.repository import canonical_hash, transaction

TABLES = (
    "generated_visual_profiles",
    "generated_visual_runs",
    "generated_visual_jobs",
    "generated_visual_approvals",
    "generated_visual_compositions",
)
IMAGE_CHECKS = dict.fromkeys(
    ("identity", "illustrative_non_factual", "no_text_or_logos", "story_fit"), True
)
VIDEO_CHECKS = IMAGE_CHECKS | {"motion": True, "continuity": True}
USAGE = {"input_tokens": 123, "output_tokens": 45, "total_tokens": 168}


def record(identity, table, identifier):
    assert table in TABLES or table in ("skill_runs", "cost_events")
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        return dict(
            repo.connection.execute(text(f"SELECT * FROM {table} WHERE id=:id"), {"id": identifier})
            .mappings()
            .one()
        )


def profile_data(**changes):
    return {
        "schema_version": 1,
        "image_model": "gemini-3.1-flash-image",
        "video_model": "kling-video/v3.0/pro/image-to-video",
        "image_usd_per_image": "4.20",
        "video_usd_per_second": "0.1",
        "price_reference": "Synthetic reviewed test ceilings, not provider account prices.",
        "price_checked_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
    } | changes


def generated_profile(identity, payload=None, role="ADMIN"):
    return sql(
        identity,
        "SELECT create_generated_visual_profile(:iid,:visual,CAST(:p AS jsonb))",
        {
            "iid": UUID(identity["influencer_id"]),
            "visual": identity["visual_id"],
            "p": json.dumps(payload or profile_data()),
        },
        role,
    )


def request_data(blocks=("hook",)):
    return {
        "schema_version": 1,
        "shots": [
            {
                "block_id": bid,
                "direction": "Illustrative small business desk in the reviewed character style.",
                "duration_seconds": 5,
            }
            for bid in blocks
        ],
    }


def start_generated(identity, mid, pid, request=None, key=None):
    supplied = request or request_data()
    return sql(
        identity,
        "SELECT start_generated_visual_run(:mid,:profile,CAST(:p AS jsonb),:key,:hash)",
        {
            "mid": UUID(str(mid)),
            "profile": pid,
            "p": json.dumps(supplied),
            "key": key or str(uuid4()),
            "hash": canonical_hash(
                {"media_run_id": str(mid), "profile_id": str(pid), "request": supplied}
            ),
        },
    )


def generated_reserve(identity, rid, stage="IMAGE_GENERATE", bid="hook", **changes):
    saved = record(identity, "generated_visual_runs", rid)
    return sql(
        identity,
        "SELECT reserve_generated_visual_job(:rid,:bid,:stage,CAST(:p AS jsonb))",
        {
            "rid": rid,
            "bid": bid,
            "stage": stage,
            "p": json.dumps({"schema_version": 1, "run_input_hash": saved["input_hash"]} | changes),
        },
    )


def generated_finish(identity, jid, result):
    return sql(
        identity,
        "SELECT finish_generated_visual_job(:jid,CAST(:p AS jsonb))",
        {"jid": jid, "p": json.dumps(result)},
    )


def generated_decision(
    identity, rid, phase="IMAGE", decision_name="APPROVE", checks=None, digest=None, role="APPROVER"
):
    saved = record(identity, "generated_visual_runs", rid)
    return sql(
        identity,
        "SELECT review_generated_visual_run(:id,:phase,:hash,:decision,CAST(:checks AS jsonb),NULL)",
        {
            "id": rid,
            "phase": phase,
            "hash": digest or saved["image_manifest_hash" if phase == "IMAGE" else "manifest_hash"],
            "decision": decision_name,
            "checks": json.dumps(checks or (IMAGE_CHECKS if phase == "IMAGE" else VIDEO_CHECKS)),
        },
        role,
    )


def receipt(stage="IMAGE_GENERATE", bid="hook", **changes):
    common = {"schema_version": 1, "block_id": bid}
    return (
        common
        | {
            "IMAGE_GENERATE": {
                "provider": "gemini",
                "model": "gemini-3.1-flash-image",
                "image_sha256": "1" * 64,
                "image_size_bytes": 2048,
                "mime_type": "image/png",
                "width": 768,
                "height": 1344,
                "request_id": "synthetic-gemini-image",
                "provider_usage": USAGE,
            },
            "IMAGE_UPLOAD": {
                "provider": "higgsfield",
                "image_sha256": "1" * 64,
                "image_url": "https://example.invalid/private-synthetic-image.png",
                "request_id": "synthetic-image-upload",
            },
            "VIDEO_SUBMIT": {
                "provider": "higgsfield",
                "model": "kling-video/v3.0/pro/image-to-video",
                "request_id": "synthetic-cutaway",
                "status": "QUEUED",
            },
            "VIDEO_POLL": {
                "provider": "higgsfield",
                "request_id": "synthetic-cutaway",
                "status": "COMPLETED",
                "output_url": "https://example.invalid/never-fetched-synthetic-cutaway.mp4",
                "error_category": None,
            },
            "VIDEO_VALIDATE": {
                "provider": "deterministic",
                "image_sha256": "1" * 64,
                "video_sha256": "2" * 64,
                "video_size_bytes": 3000,
                "source_video_sha256": "3" * 64,
                "source_video_size_bytes": 2800,
                "source_width": 720,
                "source_height": 1280,
                "normalization": "vertical-center-crop-v1",
                "duration_seconds": 5.0,
                "width": 1080,
                "height": 1920,
                "fps": 24,
                "video_codec": "h264",
                "audio_present": False,
                "qa_status": "PASS",
            },
        }[stage]
        | changes
    )


@pytest.fixture
def generated_parent(client, media_parent):
    identity, _, _ = media_parent
    plan = approve_plan(client, identity, create_plan(client, media_parent))
    media = prepare_media(client, media_parent, plan)
    pid = generated_profile(identity)
    budget(identity)
    return identity, UUID(media["id"]), pid


@pytest.fixture
def generated_run(generated_parent):
    identity, mid, pid = generated_parent
    return identity, mid, start_generated(identity, mid, pid)


def age_submission(database, jid):
    # Only the migration role of the disposable database accelerates this clock.
    with database.begin() as conn:
        conn.execute(text("ALTER TABLE generated_visual_jobs DISABLE TRIGGER history"))
        conn.execute(
            text("UPDATE generated_visual_jobs SET ended_at=now()-interval '1 hour' WHERE id=:id"),
            {"id": jid},
        )
        conn.execute(text("ALTER TABLE generated_visual_jobs ENABLE TRIGGER history"))


def age_retry(database, jid):
    # Accelerate only the disposable migration database's persisted retry clock.
    with database.begin() as conn:
        conn.execute(text("ALTER TABLE generated_visual_jobs DISABLE TRIGGER history"))
        conn.execute(
            text("UPDATE generated_visual_jobs SET retry_at=now()-interval '1 hour' WHERE id=:id"),
            {"id": jid},
        )
        conn.execute(text("ALTER TABLE generated_visual_jobs ENABLE TRIGGER history"))


def image_ready(identity, rid, bid="hook"):
    generated_finish(identity, generated_reserve(identity, rid, bid=bid), receipt(bid=bid))


def video_ready(identity, rid, database, bid="hook"):
    for stage in ("IMAGE_UPLOAD", "VIDEO_SUBMIT", "VIDEO_POLL", "VIDEO_VALIDATE"):
        jid = generated_reserve(identity, rid, stage, bid)
        generated_finish(identity, jid, receipt(stage, bid))
        if stage == "VIDEO_SUBMIT":
            age_submission(database, jid)


def test_exact_image_preview_requires_human_review_before_animation(generated_run):
    identity, mid, rid = generated_run
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid, "IMAGE_UPLOAD")
    jid = generated_reserve(identity, rid)
    job = record(identity, "generated_visual_jobs", jid)
    parent = media_row(identity, "media_runs", mid)
    assert job["expected_max_cost"] == Decimal("4.20") and job["actual_cost"] is None
    assert job["spend_policy_id"] and job["skill_run_id"]
    assert job["input"]["prompt_context"]["script"] == parent["script"]
    assert job["input"]["prompt_context"]["character"]["persona"]
    assert job["input"]["script_hash"] == parent["script_hash"]
    generated_finish(identity, jid, receipt())
    saved = record(identity, "generated_visual_runs", rid)
    assert saved["status"] == "IMAGE_REVIEW" and saved["manifest"] is None
    preview = sql(identity, "SELECT check_generated_visual_access(:id,'IMAGE',false)", {"id": rid})
    assert preview["shots"][0]["image"]["image_sha256"] == "1" * 64
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid, "IMAGE_UPLOAD")
    generated_decision(identity, rid)
    assert record(identity, "generated_visual_runs", rid)["status"] == "IMAGE_APPROVED"
    uploaded = generated_reserve(identity, rid, "IMAGE_UPLOAD")
    assert record(identity, "generated_visual_jobs", uploaded)["expected_max_cost"] == 0
    skill = record(identity, "skill_runs", job["skill_run_id"])
    assert skill["cost"] is None and skill["input_tokens"] == 123 and skill["output_tokens"] == 45


def test_two_images_are_a_single_ordered_review_bundle(generated_parent):
    identity, mid, pid = generated_parent
    rid = start_generated(identity, mid, pid, request_data(("hook", "takeaway")))
    image_ready(identity, rid)
    assert record(identity, "generated_visual_runs", rid)["status"] == "CREATED"
    image_ready(identity, rid, "takeaway")
    saved = record(identity, "generated_visual_runs", rid)
    assert saved["status"] == "IMAGE_REVIEW"
    assert [s["block_id"] for s in saved["image_manifest"]["shots"]] == ["hook", "takeaway"]


def test_full_exact_cutaway_binding_cannot_bypass_existing_final_media_review(
    generated_run, database
):
    identity, mid, rid = generated_run
    image_ready(identity, rid)
    generated_decision(identity, rid)
    video_ready(identity, rid, database)
    saved = record(identity, "generated_visual_runs", rid)
    assert saved["status"] == "AWAITING_APPROVAL" and saved["manifest"]["qa_status"] == "PASS"
    prepare_until(identity, mid, database)
    with pytest.raises(DBAPIError):
        reserve(identity, mid, "COMPOSE")
    aid = generated_decision(identity, rid, "VIDEO")
    jid = reserve(identity, mid, "COMPOSE")
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        binding = (
            repo.connection.execute(
                text("SELECT * FROM generated_visual_compositions WHERE media_job_id=:id"),
                {"id": jid},
            )
            .mappings()
            .one()
        )
    assert binding["generated_visual_run_id"] == rid and binding["approval_id"] == aid
    assert binding["manifest_hash"] == saved["manifest_hash"]
    finish(identity, jid, synthetic_result(identity, mid, "COMPOSE"))
    assert media_row(identity, "media_runs", mid)["status"] == "AWAITING_APPROVAL"
    with pytest.raises(DBAPIError):
        sql(identity, "SELECT check_media_access(:id,true)", {"id": mid})
    decision(identity, mid)
    sql(identity, "SELECT check_media_access(:id,true)", {"id": mid})


@pytest.mark.parametrize(
    "changes",
    [
        {"image_usd_per_image": "4.19"},
        {"image_model": "unreviewed-model"},
        {"video_model": "wan/v2.7/image-to-video"},
        {"price_checked_at": "2020-01-01T00:00:00Z"},
        {"model_cost": "0"},
    ],
)
def test_profile_prices_models_and_request_bounds_are_database_owned(generated_parent, changes):
    identity, _, _ = generated_parent
    with pytest.raises(DBAPIError):
        generated_profile(identity, profile_data(**changes))
    with pytest.raises(DBAPIError):
        generated_profile(identity, role="OPERATOR")


@pytest.mark.parametrize(
    "supplied",
    [
        request_data(("invented_block",)),
        request_data(("hook", "hook")),
        request_data(("hook", "takeaway", "cta")),
        {
            "schema_version": 1,
            "shots": [{"block_id": "hook", "direction": "x", "duration_seconds": 15}],
        },
        {
            "schema_version": 1,
            "shots": [
                {
                    "block_id": "hook",
                    "direction": "x",
                    "duration_seconds": 5,
                    "narration": "new fact",
                }
            ],
        },
    ],
)
def test_only_bounded_existing_shots_and_illustrative_direction_are_accepted(
    generated_parent, supplied
):
    identity, mid, pid = generated_parent
    with pytest.raises(DBAPIError):
        start_generated(identity, mid, pid, supplied)


def test_concurrent_create_is_idempotent_and_changed_request_conflicts(generated_parent):
    identity, mid, pid = generated_parent
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        identifiers = list(
            pool.map(lambda _: start_generated(identity, mid, pid, key=key), range(2))
        )
    assert identifiers[0] == identifiers[1]
    with pytest.raises(DBAPIError):
        start_generated(identity, mid, pid, request_data(("cta",)), key)
    with pytest.raises(DBAPIError):
        start_generated(identity, mid, pid)


def test_shared_budget_counts_retained_failed_images_and_old_speech_in_both_directions(
    generated_run,
):
    identity, mid, rid = generated_run
    budget(identity, budget_payload(per_run_usd="4.20"))
    jid = generated_reserve(identity, rid)
    sql(
        identity,
        "SELECT fail_generated_visual_job(:id,'RATE_LIMITED',true,false,60,NULL)",
        {"id": jid},
    )
    with pytest.raises(DBAPIError):
        reserve(identity, mid, "SPEECH")
    assert record(identity, "generated_visual_jobs", jid)["expected_max_cost"] == Decimal("4.20")


def test_old_speech_consumes_new_cutaway_reservation_ceiling(generated_run):
    identity, mid, rid = generated_run
    budget(identity, budget_payload(per_run_usd="4.20"))
    reserve(identity, mid, "SPEECH")
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid)


def test_unknown_paid_outcome_holds_reservation_and_typed_usage(generated_run):
    identity, _, rid = generated_run
    jid = generated_reserve(identity, rid)
    usage = USAGE | {"finish_reason": "SAFETY", "model": "gemini-3.1-flash-image"}
    sql(
        identity,
        "SELECT fail_generated_visual_job(:id,'UNKNOWN_OUTCOME',false,true,NULL,:rid,CAST(:usage AS jsonb))",
        {"id": jid, "rid": "safe-provider-request", "usage": json.dumps(usage)},
    )
    saved = record(identity, "generated_visual_jobs", jid)
    assert saved["status"] == "UNKNOWN_OUTCOME" and saved["provider_usage"] == usage
    assert saved["actual_cost"] is None and saved["expected_max_cost"] == Decimal("4.20")
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid)
    with pytest.raises(DBAPIError):
        generated_decision(identity, rid, digest="0" * 64)


@pytest.mark.parametrize(
    "changes",
    [
        {"provider": "mock"},
        {"model": "another-model"},
        {"block_id": "cta"},
        {"provider_usage": USAGE | {"input_tokens": -1}},
        {"width": 20000},
        {"actual_cost": "0"},
    ],
)
def test_provider_receipts_cannot_relabel_identity_usage_or_cost(generated_run, changes):
    identity, _, rid = generated_run
    jid = generated_reserve(identity, rid)
    with pytest.raises(DBAPIError):
        generated_finish(identity, jid, receipt(**changes))
    assert record(identity, "generated_visual_jobs", jid)["status"] == "RUNNING"


def test_every_exact_image_human_check_and_approver_role_are_required(generated_run):
    identity, _, rid = generated_run
    image_ready(identity, rid)
    for checks in (IMAGE_CHECKS | {"identity": False}, IMAGE_CHECKS | {"approve": True}):
        with pytest.raises(DBAPIError):
            generated_decision(identity, rid, checks=checks)
    with pytest.raises(DBAPIError):
        generated_decision(identity, rid, role="OPERATOR")
    with pytest.raises(DBAPIError):
        generated_decision(identity, rid, digest="0" * 64)
    generated_decision(identity, rid, decision_name="REJECT")
    with pytest.raises(DBAPIError):
        sql(identity, "SELECT check_generated_visual_access(:id,'IMAGE',false)", {"id": rid})


def test_price_expiry_blocks_paid_work_and_current_profile_change_invalidates_preview(
    generated_run, database
):
    identity, _, rid = generated_run
    with aged_media_prices(database), pytest.raises(DBAPIError):
        generated_reserve(identity, rid)
    image_ready(identity, rid)
    generated_profile(identity)
    assert not sql(identity, "SELECT generated_visual_current(:id)", {"id": rid})
    with pytest.raises(DBAPIError):
        sql(identity, "SELECT check_generated_visual_access(:id,'IMAGE',false)", {"id": rid})


def test_rls_tenant_roles_and_guarded_writes_cover_every_generated_table(
    generated_run, media_identities
):
    identity, _, rid = generated_run
    other = media_identities[1]
    with transaction(UUID(other["tenant_id"]), other["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.connection.execute(
                text("SELECT count(*) FROM generated_visual_runs WHERE id=:id"), {"id": rid}
            ).scalar_one()
            == 0
        )
    with pytest.raises(DBAPIError):
        sql(
            other,
            "SELECT reserve_generated_visual_job(:id,'hook','IMAGE_GENERATE','{}'::jsonb)",
            {"id": rid},
        )
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        for table in TABLES:
            for privilege in ("INSERT", "UPDATE", "DELETE"):
                assert not repo.connection.execute(
                    text("SELECT has_table_privilege(current_user,:table,:privilege)"),
                    {"table": table, "privilege": privilege},
                ).scalar_one()
    with pytest.raises(DBAPIError):
        sql(
            identity,
            "UPDATE generated_visual_runs SET status='APPROVED' WHERE id=:id RETURNING id",
            {"id": rid},
        )


def test_api_never_turns_sql_synthetic_receipts_into_public_media(client, generated_run):
    identity, _, rid = generated_run
    image_ready(identity, rid)
    response = client.get(
        f"/v1/generated-visual-runs/{rid}/preview/IMAGE/hook/{'1' * 64}",
        headers=headers(identity),
    )
    assert response.status_code == 409


def test_concurrent_stage_reservation_creates_only_one_paid_attempt(generated_run):
    identity, _, rid = generated_run

    def attempt(_):
        try:
            return generated_reserve(identity, rid)
        except DBAPIError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        result = list(pool.map(attempt, range(2)))
    assert sum(value is not None for value in result) == 1
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.connection.execute(
                text(
                    "SELECT count(*) FROM generated_visual_jobs WHERE generated_visual_run_id=:id"
                ),
                {"id": rid},
            ).scalar_one()
            == 1
        )


def test_first_keyframe_and_voice_share_one_video_allowance_and_unknown_hold(
    generated_run, database
):
    identity, mid, rid = generated_run
    enroll_media(database, identity, owner=True)
    image = generated_reserve(identity, rid)
    speech = reserve(identity, mid, "SPEECH")
    with database.begin() as conn:
        rows = (
            conn.execute(
                text(
                    "SELECT * FROM private.billing_usage WHERE tenant_id=:t AND kind='VIDEO' AND operation_id=:id"
                ),
                {"t": identity["tenant_id"], "id": mid},
            )
            .mappings()
            .all()
        )
        assert len(rows) == 1 and rows[0]["status"] == "RESERVED"
    sql(
        identity,
        "SELECT fail_generated_visual_job(:id,'UNKNOWN_OUTCOME',false,true,NULL,NULL)",
        {"id": image},
    )
    sql(identity, "SELECT fail_media_job(:id,'TEST_FAILURE',false,false)", {"id": speech})
    assert (
        sql(identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": mid})[
            "reservation_status"
        ]
        == "UNKNOWN_OUTCOME"
    )


def test_parent_preflight_cannot_release_an_active_generated_paid_attempt(generated_run, database):
    identity, mid, rid = generated_run
    enroll_media(database, identity, owner=True)
    generated_reserve(identity, rid)
    sql(identity, "SELECT block_media_preflight(:id,'TIMELINE_REVISION_REQUIRED')", {"id": mid})
    assert (
        sql(identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": mid})[
            "reservation_status"
        ]
        == "UNKNOWN_OUTCOME"
    )
    assert not sql(identity, "SELECT generated_visual_current(:id)", {"id": rid})


@pytest.mark.parametrize("category,attempts", [("RATE_LIMITED", 3), ("MODERATION_BLOCKED", 1)])
def test_definite_generated_failure_releases_shared_allowance_but_retains_all_spend(
    generated_run, database, category, attempts
):
    identity, mid, rid = generated_run
    budget(identity, budget_payload(per_run_usd="20.0"))
    enroll_media(database, identity, owner=True)
    job_ids = []
    for attempt in range(attempts):
        jid = generated_reserve(identity, rid)
        job_ids.append(jid)
        sql(
            identity,
            "SELECT fail_generated_visual_job(:id,:category,:retryable,false,NULL,NULL)",
            {"id": jid, "category": category, "retryable": category == "RATE_LIMITED"},
        )
        if attempt + 1 < attempts:
            assert record(identity, "generated_visual_runs", rid)["status"] == "CREATED"
            assert (
                sql(
                    identity,
                    "SELECT video_allowance(:i,:r)",
                    {"i": identity["influencer_id"], "r": mid},
                )["reservation_status"]
                == "RESERVED"
            )
            age_retry(database, jid)
    expected_status = "BLOCKED" if category == "MODERATION_BLOCKED" else "FAILED"
    assert record(identity, "generated_visual_runs", rid)["status"] == expected_status
    assert media_row(identity, "media_runs", mid)["status"] == expected_status
    assert (
        sql(identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": mid})[
            "reservation_status"
        ]
        == "RELEASED"
    )
    jobs = [record(identity, "generated_visual_jobs", jid) for jid in job_ids]
    assert sum(job["expected_max_cost"] for job in jobs) == Decimal("4.20") * attempts
    assert all(job["actual_cost"] is None for job in jobs)
    for job in jobs:
        assert record(identity, "skill_runs", job["skill_run_id"])["cost"] is None
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid)


def test_definite_child_failure_cannot_release_an_in_flight_paid_speech(generated_run, database):
    identity, mid, rid = generated_run
    enroll_media(database, identity, owner=True)
    image = generated_reserve(identity, rid)
    speech = reserve(identity, mid, "SPEECH")
    sql(
        identity,
        "SELECT fail_generated_visual_job(:id,'MODERATION_BLOCKED',false,false,NULL,NULL)",
        {"id": image},
    )
    assert media_row(identity, "media_runs", mid)["status"] == "BLOCKED"
    assert media_row(identity, "media_jobs", speech)["status"] == "RUNNING"
    assert (
        sql(identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": mid})[
            "reservation_status"
        ]
        == "UNKNOWN_OUTCOME"
    )


def test_malformed_paid_provider_output_holds_quota_even_if_caller_claims_definite_failure(
    generated_run, database
):
    identity, mid, rid = generated_run
    enroll_media(database, identity, owner=True)
    image = generated_reserve(identity, rid)
    sql(
        identity,
        "SELECT fail_generated_visual_job(:id,'INVALID_OUTPUT',false,false,NULL,NULL,CAST(:usage AS jsonb))",
        {"id": image, "usage": json.dumps(USAGE)},
    )
    job = record(identity, "generated_visual_jobs", image)
    assert job["status"] == "UNKNOWN_OUTCOME" and not job["retryable"]
    assert job["expected_max_cost"] == Decimal("4.20") and job["actual_cost"] is None
    assert job["provider_usage"] == USAGE
    assert record(identity, "generated_visual_runs", rid)["status"] == "UNKNOWN_OUTCOME"
    assert (
        sql(identity, "SELECT video_allowance(:i,:r)", {"i": identity["influencer_id"], "r": mid})[
            "reservation_status"
        ]
        == "UNKNOWN_OUTCOME"
    )


def test_sandbox_cannot_generate_and_customer_admin_cannot_set_prices(generated_run, database):
    identity, _, rid = generated_run
    enroll_media(database, identity, environment="sandbox")
    with pytest.raises(DBAPIError):
        generated_reserve(identity, rid)
    with pytest.raises(DBAPIError):
        generated_profile(identity)


def test_expired_rate_allows_private_saved_image_review_but_no_new_animation(
    generated_run, database
):
    identity, _, rid = generated_run
    image_ready(identity, rid)
    with aged_media_prices(database):
        preview = sql(
            identity, "SELECT check_generated_visual_access(:id,'IMAGE',false)", {"id": rid}
        )
        assert preview["shots"][0]["image"]["image_sha256"] == "1" * 64
        generated_decision(identity, rid)
        generated_finish(
            identity, generated_reserve(identity, rid, "IMAGE_UPLOAD"), receipt("IMAGE_UPLOAD")
        )
        with pytest.raises(DBAPIError):
            generated_reserve(identity, rid, "VIDEO_SUBMIT")


def test_normalized_cutaway_pins_original_provider_bytes_and_dimensions(generated_run, database):
    identity, _, rid = generated_run
    image_ready(identity, rid)
    generated_decision(identity, rid)
    for stage in ("IMAGE_UPLOAD", "VIDEO_SUBMIT", "VIDEO_POLL"):
        jid = generated_reserve(identity, rid, stage)
        generated_finish(identity, jid, receipt(stage))
        if stage == "VIDEO_SUBMIT":
            age_submission(database, jid)
    jid = generated_reserve(identity, rid, "VIDEO_VALIDATE")
    for changes in (
        {"source_video_sha256": "not-a-checksum"},
        {"source_width": 480},
        {"source_height": 720},
        {"source_width": 1024, "source_height": 1280},
        {"duration_seconds": 4.90},
        {"duration_seconds": 5.10},
        {"normalization": "unknown-upscale"},
    ):
        with pytest.raises(DBAPIError):
            generated_finish(identity, jid, receipt("VIDEO_VALIDATE", **changes))
    generated_finish(identity, jid, receipt("VIDEO_VALIDATE"))
    manifest = record(identity, "generated_visual_runs", rid)["manifest"]
    assert manifest["shots"][0]["video"]["source_video_sha256"] == "3" * 64
    assert manifest["shots"][0]["video"]["source_width"] == 720


@pytest.mark.parametrize(
    "outcome", ["REJECTED", "MODERATION_BLOCKED", "TEST_FAILURE", "UNKNOWN_OUTCOME"]
)
def test_terminal_child_prevents_further_paid_parent_generation(generated_run, outcome):
    identity, mid, rid = generated_run
    if outcome == "REJECTED":
        image_ready(identity, rid)
        generated_decision(identity, rid, decision_name="REJECT")
    else:
        jid = generated_reserve(identity, rid)
        sql(
            identity,
            "SELECT fail_generated_visual_job(:id,:category,false,:unknown,NULL,NULL)",
            {"id": jid, "category": outcome, "unknown": outcome == "UNKNOWN_OUTCOME"},
        )
    with pytest.raises(DBAPIError):
        reserve(identity, mid, "SPEECH")
    assert not sql(identity, "SELECT media_run_current(:id)", {"id": mid})


def test_valid_generated_webp_receipt_is_not_rejected_as_a_presenter_reference(generated_run):
    identity, _, rid = generated_run
    jid = generated_reserve(identity, rid)
    generated_finish(identity, jid, receipt(mime_type="image/webp"))
    saved = record(identity, "generated_visual_runs", rid)
    assert saved["status"] == "IMAGE_REVIEW"
    assert saved["image_manifest"]["shots"][0]["image"]["mime_type"] == "image/webp"
