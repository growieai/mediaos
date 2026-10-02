"""Cost-free customer views and server-pinned script consent, with no provider or DB IO."""

import copy
import importlib
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.billing import privacy
from app.organization.schemas import ResearchCycleDetail, StoryGenerationResult
from app.services.workflows import ConflictError
from app.video import service
from app.video.schemas import CustomerPlanRequest, PlanRequest


@pytest.fixture(scope="session", autouse=True)
def database():
    yield None


def job():
    return {
        "id": uuid4(),
        "status": "SUCCEEDED",
        "stage": "SPEECH",
        "attempt": 1,
        "provider": "elevenlabs",
        "model": "provider-model",
        "expected_max_cost": "4.20",
        "actual_cost": None,
        "input_tokens": 10,
        "output_tokens": 20,
        "provider_usage": {"totalTokenCount": 30},
        "cost": "0.10",
        "input": {"price": "7"},
        "output": {"cost_usd": "0.10"},
        "result": {
            "audio_sha256": "a" * 64,
            "duration_seconds": 12,
            "cost_usd": "0.10",
            "provider_usage": {"tokens": 30},
        },
        "is_mock": False,
    }


def profile():
    return {
        "id": uuid4(),
        "version": 1,
        "content_hash": "c" * 64,
        "visual_config_version_id": uuid4(),
        "display_name": "Selected voice",
        "payload": {
            "voice_id": "private-provider-id",
            "tts_usd_per_1000_characters": "1.25",
            "avatar_usd_per_second": "0.10",
            "image_usd_per_image": "4.20",
            "video_usd_per_second": "0.20",
            "image_model": "provider-image",
            "video_model": "provider-video",
            "price_reference": "https://vendor.invalid/prices",
            "price_checked_at": datetime.now(UTC).isoformat(),
        },
    }


def assert_no_operating_costs(value):
    forbidden = {
        "cost",
        "cost_events",
        "expected_max_cost",
        "actual_cost",
        "provider_usage",
        "input_tokens",
        "output_tokens",
        "policy_limit_usd",
        "model_policy_limit_usd",
        "spend_policies",
        "speech_usd",
        "presenter_usd",
        "total_usd",
        "tts_usd_per_1000_characters",
        "avatar_usd_per_second",
        "image_usd_per_image",
        "video_usd_per_second",
        "price_reference",
        "price_checked_at",
        "model_cost",
        "model_tokens",
    }
    if isinstance(value, dict):
        assert not forbidden.intersection(value)
        for item in value.values():
            assert_no_operating_costs(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_operating_costs(item)


def test_media_projection_retains_proof_audio_and_server_permission_without_rates():
    original = {
        "profiles": [profile()],
        "spend_policies": [{"per_day_usd": "10"}],
        "dependencies": {
            "live_enabled": True,
            "elevenlabs_configured": True,
            "heygen_configured": True,
            "higgsfield_configured": True,
            "ffmpeg_available": True,
            "ffprobe_available": True,
        },
        "allowance": {"remaining": 1},
        "runs": [
            {
                "id": uuid4(),
                "status": "SPEECH_READY",
                "asset_version_id": uuid4(),
                "script": {
                    "text": "Funding covers costs up to EUR 5,000.",
                    "fact_ids": [str(uuid4())],
                },
                "jobs": [job()],
                "preflight": {"allowed": True, "action": "CONTINUE_PAID"},
                "approvals": [],
            }
        ],
    }
    saved = copy.deepcopy(original)
    result = privacy.media_collection(original)
    assert_no_operating_costs(result)
    assert result["profiles"][0]["reviewed"] is True
    assert result["profiles"][0]["content_hash"] == "c" * 64
    assert result["dependencies"]["voice_generation_ready"] is True
    assert result["runs"][0]["preflight"] == original["runs"][0]["preflight"]
    assert result["runs"][0]["jobs"][0]["result"] == {
        "audio_sha256": "a" * 64,
        "duration_seconds": 12,
    }
    assert result["runs"][0]["script"] == original["runs"][0]["script"]
    assert original == saved


@pytest.mark.parametrize(
    "checked",
    [
        "invalid",
        (datetime.now(UTC) - timedelta(days=31)).isoformat(),
        (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        None,
    ],
)
def test_profile_reviewed_flag_fails_closed(checked):
    record = profile()
    record["payload"]["price_checked_at"] = checked
    assert privacy.profiles([record])[0]["reviewed"] is False


def test_speaking_presenter_does_not_require_cutaway_provider():
    deps = privacy.media_dependencies(
        {
            "heygen_configured": True,
            "higgsfield_configured": False,
            "ffmpeg_available": True,
            "ffprobe_available": True,
        }
    )
    assert deps["presenter_generation_ready"] is True


def test_generated_projection_keeps_free_completion_ready_when_new_generation_is_off():
    result = privacy.visual_collection(
        {
            "profiles": [profile()],
            "dependencies": {
                "live_enabled": False,
                "gemini_configured": True,
                "higgsfield_configured": True,
                "upload_hosts_configured": True,
                "public_hosts_configured": True,
                "output_hosts_configured": True,
            },
            "run": {
                "id": uuid4(),
                "status": "VIDEO_PENDING",
                "current": True,
                "next_stage": "VIDEO_POLL",
                "jobs": [job()],
                "manifest_hash": "a" * 64,
                "request": {
                    "shots": [{"block_id": "opening", "direction": "Original illustration"}]
                },
            },
        }
    )
    assert_no_operating_costs(result)
    assert result["generation_ready"] is False
    assert result["dependencies"]["clip_generation_ready"] is True
    assert result["dependencies"]["upload_ready"] is True
    assert result["run"]["next_stage"] == "VIDEO_POLL"
    assert "provider" not in result["run"]["jobs"][0]


def test_video_plan_projection_preserves_financial_facts_and_content():
    fact = {
        "fact_id": str(uuid4()),
        "amount": "5000",
        "currency": "EUR",
        "eligible_cost_percentage": "40",
        "normalized_value": {"cost": "5000"},
    }
    original = {
        "schema_version": 1,
        "defaults": {"objective": "Teach eligibility"},
        "facts": [fact],
        "generation": {
            "mode": "model-opt-in",
            "configured": True,
            "policy_id": uuid4(),
            "policy_limit_usd": "2",
        },
        "plans": [
            {
                "id": uuid4(),
                "status": "READY",
                "current": True,
                "request": {
                    "audience": "SMB owners",
                    "model_policy_id": uuid4(),
                    "model_policy_limit_usd": "2",
                    "allow_model_spend": True,
                },
                "payload": {
                    "script": {
                        "text": "Eligible costs up to EUR 5,000.",
                        "fact_ids": [fact["fact_id"]],
                    }
                },
                "steps": [job()],
                "model_attempt": job(),
            }
        ],
    }
    result = privacy.video_collection(original)
    assert result["facts"] == [fact]
    # The fact's own financial value must survive; cost sanitization is contextual.
    assert result["facts"][0]["normalized_value"]["cost"] == "5000"
    assert result["plans"][0]["payload"] == original["plans"][0]["payload"]
    assert_no_operating_costs(result["generation"])
    assert_no_operating_costs(result["plans"])


def test_customer_video_and_scene_views_preserve_all_current_review_action_pins():
    plan_id, parent_id, profile_id, visual_id = uuid4(), uuid4(), uuid4(), uuid4()
    common = {
        "id": plan_id,
        "version": 1,
        "status": "AWAITING_APPROVAL",
        "current": True,
        "workflow_run_id": uuid4(),
        "asset_version_id": uuid4(),
        "research_version_id": uuid4(),
        "qa_report_id": uuid4(),
        "character_config_version_id": uuid4(),
        "visual_config_version_id": visual_id,
        "profile_id": profile_id,
        "script_hash": "b" * 64,
        "input_hash": "c" * 64,
        "plan_hash": "d" * 64,
        "payload": {"schema_version": 1},
        "request": {"schema_version": 1, "shots": []},
        "approvals": [],
        "next_stage": None,
        "next_poll_at": None,
        "error_category": None,
        "expected_max_cost": "4.20",
    }
    plan = privacy.video_plan(common)
    assert plan["plan_hash"] == common["plan_hash"]
    for key in (
        "workflow_run_id",
        "asset_version_id",
        "research_version_id",
        "qa_report_id",
        "character_config_version_id",
        "visual_config_version_id",
        "current",
        "payload",
        "approvals",
    ):
        assert plan[key] == common[key]
    scene = privacy.visual_run({**common, "media_run_id": parent_id, "video_plan_id": plan_id})
    assert scene["media_run_id"] == parent_id and scene["video_plan_id"] == plan_id
    for key in (
        "visual_config_version_id",
        "profile_id",
        "script_hash",
        "input_hash",
        "request",
        "current",
        "next_stage",
        "next_poll_at",
        "error_category",
        "approvals",
    ):
        assert scene[key] == common[key]
    assert_no_operating_costs(plan)
    assert_no_operating_costs(scene)


def test_real_nested_scene_receipts_hide_usage_but_preserve_original_approval_hashes():
    run_id, media_id, plan_id = uuid4(), uuid4(), uuid4()
    image = {
        "schema_version": 1,
        "provider": "gemini",
        "model": "gemini-3.1-flash-image",
        "block_id": "opening",
        "image_sha256": "a" * 64,
        "image_size_bytes": 2048,
        "mime_type": "image/png",
        "width": 1080,
        "height": 1920,
        "request_id": "private-request",
        "provider_usage": {"input_tokens": 100, "output_tokens": 1120},
    }
    clip = {
        "schema_version": 1,
        "provider": "deterministic",
        "block_id": "opening",
        "image_sha256": image["image_sha256"],
        "video_sha256": "b" * 64,
        "video_size_bytes": 4096,
        "duration_seconds": 5.0,
        "width": 1080,
        "height": 1920,
        "fps": 24,
        "video_codec": "h264",
        "audio_present": False,
        "qa_status": "PASS",
        "source_video_sha256": "c" * 64,
        "source_video_size_bytes": 5000,
        "source_width": 1080,
        "source_height": 1920,
        "normalization": "vertical-center-crop-v1",
        "provider_usage": {"cost": "4.20"},
        "output_url": "https://vendor.invalid/private-token",
    }
    identity = {
        "schema_version": 1,
        "generated_visual_run_id": run_id,
        "media_run_id": media_id,
        "video_plan_id": plan_id,
        "plan_hash": "d" * 64,
        "script_hash": "e" * 64,
        "illustrative": True,
    }
    original = {
        "id": run_id,
        "image_manifest_hash": "f" * 64,
        "manifest_hash": "1" * 64,
        "image_manifest": {
            **identity,
            "profile_id": uuid4(),
            "profile_hash": "2" * 64,
            "visual_reference_sha256": "3" * 64,
            "shots": [
                {
                    "block_id": "opening",
                    "direction": "A supported illustrative scene",
                    "duration_seconds": 5,
                    "image": image,
                }
            ],
        },
        "manifest": {
            **identity,
            "image_manifest_hash": "f" * 64,
            "qa_status": "PASS",
            "shots": [
                {
                    "block_id": "opening",
                    "duration_seconds": 5,
                    "image_sha256": "a" * 64,
                    "video": clip,
                }
            ],
        },
    }
    saved = copy.deepcopy(original)
    result = privacy.visual_run(original)
    assert_no_operating_costs(result)
    assert result["manifest_hash"] == original["manifest_hash"]
    assert result["image_manifest_hash"] == original["image_manifest_hash"]
    public_image = result["image_manifest"]["shots"][0]["image"]
    public_clip = result["manifest"]["shots"][0]["video"]
    for key in ("block_id", "image_sha256", "image_size_bytes", "mime_type", "width", "height"):
        assert public_image[key] == image[key]
    for key in (
        "block_id",
        "image_sha256",
        "video_sha256",
        "video_size_bytes",
        "duration_seconds",
        "width",
        "height",
        "fps",
        "video_codec",
        "audio_present",
        "qa_status",
        "source_video_sha256",
        "source_video_size_bytes",
        "normalization",
    ):
        assert public_clip[key] == clip[key]
    assert not {"provider", "model", "request_id"}.intersection(public_image)
    assert "output_url" not in public_clip
    assert original == saved


def test_final_speaking_manifest_keeps_content_proof_and_removes_nested_provider_receipts():
    manifest = {
        "schema_version": 1,
        "script_hash": "a" * 64,
        "narration_sha256": "b" * 64,
        "portrait_sha256": "c" * 64,
        "speech_sha256": "d" * 64,
        "alignment_sha256": "e" * 64,
        "source_video_sha256": "f" * 64,
        "video_sha256": "1" * 64,
        "video_size_bytes": 10000,
        "captions_sha256": "2" * 64,
        "caption_text": "Eligible costs up to EUR 5,000.",
        "disclosure": "This is an AI creator.",
        "width": 1080,
        "height": 1920,
        "fps": 24,
        "duration_seconds": 15.0,
        "audio_present": True,
        "video_codec": "h264",
        "audio_codec": "aac",
        "sample_rate": 48000,
        "disclosure_burned_in": True,
    }
    result = privacy.media_run(
        {
            "manifest_hash": "3" * 64,
            "manifest": {
                **manifest,
                "speech": {**job()["result"], "provider": "elevenlabs"},
                "presenter": {
                    "provider": "heygen",
                    "provider_usage": {"tokens": 20},
                    "output_url": "https://vendor.invalid/private",
                },
            },
        }
    )
    assert result["manifest_hash"] == "3" * 64
    for key, value in manifest.items():
        assert result["manifest"][key] == value
    assert_no_operating_costs(result)
    assert result["manifest"]["presenter"] == {}


def test_estimate_excludes_provider_amounts_but_keeps_readiness_and_duration():
    result = privacy.video_estimate(
        {
            "schema_version": 1,
            "eligible": False,
            "blockers": ["Review required"],
            "estimated_duration_seconds": 15,
            "measured_duration_seconds": None,
            "profile_id": uuid4(),
            "execution_enabled": True,
            "speech_usd": "0.10",
            "presenter_usd": "0.50",
            "total_usd": "0.60",
            "policy_id": uuid4(),
            "notice": "Configured provider prices",
        }
    )
    assert_no_operating_costs(result)
    assert result["estimated_duration_seconds"] == 15
    assert result["blockers"] == ["Review required"]
    assert "policy_id" not in result


def test_workflow_artifacts_keep_evidence_and_revisions_without_raw_skill_costs():
    source = {"raw_content": "Eligible costs are EUR 5,000."}
    original = {
        "source_snapshots": [source],
        "research_pack_versions": [{"payload": {"amount": "5000", "currency": "EUR"}}],
        "content_asset_versions": [
            {"id": uuid4(), "payload": {"caption": "EUR 5,000 in eligible costs"}}
        ],
        "skill_runs": [job()],
        "cost_events": [{"cost": None}],
    }
    result = privacy.workflow_artifacts(original)
    assert result["source_snapshots"] == [source]
    assert result["research_pack_versions"] == original["research_pack_versions"]
    assert result["content_asset_versions"] == original["content_asset_versions"]
    assert_no_operating_costs(result)
    assert result["skill_runs"][0]["is_mock"] is False


@pytest.mark.parametrize(
    "provider,is_mock,mode",
    [("mock", True, "MOCK"), ("deterministic", False, "DETERMINISTIC"), ("openai", False, "MODEL")],
)
def test_public_attempts_keep_current_artifact_lineage_and_safe_execution_mode(
    provider, is_mock, mode
):
    asset, research = uuid4(), uuid4()
    result = privacy.attempts(
        [
            {
                **job(),
                "provider": provider,
                "is_mock": is_mock,
                "asset_version_id": asset,
                "research_version_id": research,
            }
        ]
    )[0]
    assert result["execution_mode"] == mode
    assert result["asset_version_id"] == asset and result["research_version_id"] == research
    assert "provider" not in result


def test_operational_blocker_copy_hides_internal_rates_without_changing_permissions():
    result = privacy.media_run(
        {
            "status": "FAILED",
            "preflight": {
                "action": "NONE",
                "allowed": False,
                "blockers": [
                    {
                        "code": "MEDIA_BUDGET_EXHAUSTED",
                        "message": "The next generation exceeds the $4.20 spending ceiling.",
                    },
                    {"code": "MEDIA_TERMINAL", "message": "Provider costs are retained."},
                    {"code": "STALE_MEDIA", "message": "Review the current source."},
                ],
            },
        }
    )
    assert result["preflight"]["allowed"] is False and result["preflight"]["action"] == "NONE"
    blockers = result["preflight"]["blockers"]
    assert blockers[0]["code"] == "MEDIA_BUDGET_EXHAUSTED"
    assert "4.20" not in str(blockers) and "Provider cost" not in str(blockers)
    assert blockers[2]["message"] == "Review the current source."
    result = privacy.video_estimate(
        {
            "blockers": [
                "Configure a current spending policy.",
                "Refresh the dated provider rate card.",
                "Review the exact current script.",
            ]
        }
    )
    assert result["blockers"][-1] == "Review the exact current script."
    assert not any("spending" in message or "provider" in message for message in result["blockers"])


def test_audit_and_customer_dashboard_hide_internal_receipts():
    event = {
        "id": uuid4(),
        "event_type": "MODEL_RESERVED",
        "created_at": datetime.now(UTC),
        "from_state": "CONTENT_GENERATING",
        "to_state": "CONTENT_COMPLETE",
        "sequence": 42,
        "details": {
            "from_state": "CONTENT_GENERATING",
            "to_state": "CONTENT_COMPLETE",
            "expected_max_cost": "4.20",
            "provider_usage": {"tokens": 100},
            "private_price": "0.10",
        },
    }
    projected = privacy.audit([event])[0]
    assert projected["event_type"] == "MODEL_RESERVED"
    assert projected["from_state"] == "CONTENT_GENERATING"
    assert projected["to_state"] == "CONTENT_COMPLETE"
    assert projected["sequence"] == 42
    assert projected["details"] == {
        "from_state": "CONTENT_GENERATING",
        "to_state": "CONTENT_COMPLETE",
    }
    overview = privacy.dashboard(
        {
            "metrics": {"awaiting_approval": 2, "model_cost": 4.2, "model_tokens": 100},
            "usage_currency": "USD",
            "usage_scope": "PROVIDER",
            "dependencies": [
                {
                    "id": "grounded_writing",
                    "ready": False,
                    "action": "Remaining reserved daily budget is $4.20",
                }
            ],
            "notice": "Original",
        }
    )
    assert_no_operating_costs(overview)
    assert overview["metrics"]["awaiting_approval"] == 2
    assert "4.20" not in overview["dependencies"][0]["action"]
    assert_no_operating_costs(privacy.delivery({"id": uuid4(), "attempts": [job()]}))


def test_ingestion_and_community_project_operational_costs_without_rewriting_evidence():
    ingest = {
        "id": uuid4(),
        "counters": {
            "documents_fetched": 3,
            "cost": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "model_calls": 1,
        },
    }
    detail = privacy.ingestion_detail({"run": ingest, "attempts": [{"status": "SUCCEEDED"}]})
    assert detail["run"]["counters"] == {"documents_fetched": 3}
    event = {
        "id": uuid4(),
        "payload": {"text": "Eligible costs are EUR 5,000."},
        "reviews": [{"draft": {"text": "EUR 5,000"}, "attempts": [job()]}],
    }
    projected = privacy.community(event)
    assert projected["payload"] == event["payload"]
    assert projected["reviews"][0]["draft"] == event["reviews"][0]["draft"]
    assert_no_operating_costs(projected)


def test_typed_story_generation_projects_cycle_attempts_and_ingestion_counters():
    original = StoryGenerationResult(
        status="NEEDS_INPUT",
        cycle=ResearchCycleDetail(
            cycle={"state": "NEEDS_INPUT"},
            proposals=[],
            attempts=[
                {
                    **job(),
                    "provider": "deterministic",
                    "tokens": 0,
                    "skill_id": "supervisor.plan",
                    "result": {
                        "status": "SUCCEEDED",
                        "output": {"schema_version": 1, "input_requests": 1, "sources": []},
                        "cost": 0,
                    },
                }
            ],
            ingestions=[
                {
                    "counters": {
                        "documents_fetched": 1,
                        "cost": 0,
                        "input_tokens": 0,
                        "output_tokens": 0,
                    }
                }
            ],
            audit=[],
        ),
    )
    result = privacy.story_generation(original)
    assert isinstance(result, StoryGenerationResult)
    assert_no_operating_costs(result.model_dump())
    attempt = result.cycle.attempts[0]
    assert attempt["execution_mode"] == "DETERMINISTIC" and attempt["skill_id"] == "supervisor.plan"
    assert attempt["result"]["output"] == original.cycle.attempts[0]["result"]["output"]
    assert "tokens" not in attempt
    assert original.cycle.attempts[0]["cost"] == "0.10"


@pytest.mark.parametrize(
    "module_name,function_name",
    [
        ("app.media.routes", "policies"),
        ("app.ai.routes", "policies"),
        ("app.economics.routes", "reference"),
        ("app.economics.routes", "observations"),
    ],
)
def test_internal_financial_routes_do_not_treat_customer_admin_as_platform_operator(
    monkeypatch, module_name, function_name
):
    module = importlib.import_module(module_name)
    repo = SimpleNamespace(
        connection=SimpleNamespace(
            execute=lambda statement: SimpleNamespace(scalar_one=lambda: False)
        )
    )

    @contextmanager
    def transaction(*args):
        yield repo

    monkeypatch.setattr(module, "transaction", transaction)
    with pytest.raises(PermissionError, match="Platform operator"):
        getattr(module, function_name)(SimpleNamespace(tenant=uuid4(), token="synthetic-token"))


@pytest.mark.parametrize("authority", [False, None, 1, "true", {"status": "OWNER_EXEMPT"}])
def test_platform_financial_access_requires_database_proved_exact_authority(authority):
    seen = []
    repo = SimpleNamespace(
        connection=SimpleNamespace(
            execute=lambda statement: (
                seen.append(str(statement)),
                SimpleNamespace(scalar_one=lambda: authority),
            )[1]
        )
    )
    with pytest.raises(PermissionError, match="Platform operator"):
        privacy.require_platform_operator(repo)
    assert seen == ["SELECT billing_platform_operator()"]


def test_platform_financial_access_accepts_only_true_projection():
    repo = SimpleNamespace(
        connection=SimpleNamespace(
            execute=lambda statement: SimpleNamespace(scalar_one=lambda: True)
        )
    )
    privacy.require_platform_operator(repo)


def request(**changes):
    return CustomerPlanRequest(
        idempotency_key="customer-script",
        audience="SMB owners",
        objective="Explain one supported opportunity",
        model_policy_id=uuid4(),
        **changes,
    )


def policy(policy_id, **changes):
    now = datetime.now(UTC)
    return {
        "id": policy_id,
        "version": 1,
        "payload": {
            "schema_version": 1,
            "enabled": True,
            "model": "configured-model",
            "max_input_bytes": 4096,
            "max_output_tokens": 256,
            "max_calls_per_run": 1,
            "max_calls_per_day": 10,
            "input_usd_per_million_tokens": "0.50",
            "output_usd_per_million_tokens": "2",
            "per_run_usd": "2.00",
            "per_day_usd": "10",
            "price_reference": "Reviewed internal rates",
            "price_checked_at": (now - timedelta(days=1)).isoformat(),
            "expires_at": (now + timedelta(days=1)).isoformat(),
            **changes,
        },
    }


def fake_transaction(monkeypatch, *, existing=(), policies=()):
    class Repo:
        def require(self, role):
            assert role == "OPERATOR"

        def one(self, table, **filters):
            assert table == "workflow_runs"
            return {"id": filters["id"]}

        def all(self, table, **filters):
            if table == "video_plans":
                return existing
            assert table == "text_ai_policies"
            return policies

    @contextmanager
    def transaction(*args):
        yield Repo()

    monkeypatch.setattr(service, "transaction", transaction)


def test_customer_script_schema_forbids_provider_budget_even_if_null():
    for value in (None, "0.01", "1000"):
        with pytest.raises(ValidationError):
            CustomerPlanRequest(**request().model_dump(), model_policy_limit_usd=value)
    assert (
        PlanRequest(**request().model_dump(), model_policy_limit_usd="2").model_policy_limit_usd
        == "2"
    )


def test_customer_script_derives_internal_ceiling_from_exact_current_policy(monkeypatch):
    data = request(allow_model_spend=True)
    fake_transaction(monkeypatch, policies=[policy(data.model_policy_id)])
    captured = []
    monkeypatch.setattr(
        service, "create", lambda t, k, w, private: captured.append(private) or {"status": "READY"}
    )
    result = service.create_for_customer(uuid4(), "synthetic-token", uuid4(), data)
    assert result == {"status": "READY"}
    assert captured[0].model_policy_limit_usd == "2.00"
    assert captured[0].model_policy_id == data.model_policy_id


@pytest.mark.parametrize(
    "changes",
    [{"enabled": False}, {"expires_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat()}],
)
def test_customer_script_rejects_unavailable_policy_without_dispatch(monkeypatch, changes):
    data = request(allow_model_spend=True)
    fake_transaction(monkeypatch, policies=[policy(data.model_policy_id, **changes)])
    with pytest.raises(ConflictError, match="Refresh"):
        service.create_for_customer(uuid4(), "synthetic-token", uuid4(), data)


def test_customer_script_rejects_replaced_policy_id_without_dispatch(monkeypatch):
    data = request(allow_model_spend=True)
    fake_transaction(monkeypatch, policies=[policy(uuid4())])
    with pytest.raises(ConflictError, match="Refresh"):
        service.create_for_customer(uuid4(), "synthetic-token", uuid4(), data)


def test_customer_script_replay_uses_original_request_without_loading_new_price(monkeypatch):
    data = request(allow_model_spend=True)
    workflow_id, plan_id = uuid4(), uuid4()
    saved = PlanRequest(**data.model_dump(), model_policy_limit_usd="1.50")
    fake_transaction(
        monkeypatch,
        existing=[
            {
                "id": plan_id,
                "workflow_run_id": workflow_id,
                "idempotency_key": data.idempotency_key,
                "request": saved.model_dump(mode="json", exclude={"idempotency_key"}),
            }
        ],
    )
    seen = []
    monkeypatch.setattr(
        service, "execute", lambda t, k, pid: seen.append(pid) or {"status": "UNKNOWN_OUTCOME"}
    )
    monkeypatch.setattr(
        service, "create", lambda *a: pytest.fail("Replay must not create a new request")
    )
    assert (
        service.create_for_customer(uuid4(), "synthetic-token", workflow_id, data)["status"]
        == "UNKNOWN_OUTCOME"
    )
    assert seen == [plan_id]


@pytest.mark.parametrize("changed", ["workflow", "payload"])
def test_customer_script_replay_rejects_different_workflow_or_input(monkeypatch, changed):
    data = request(allow_model_spend=True)
    workflow_id = uuid4()
    saved = PlanRequest(**data.model_dump(), model_policy_limit_usd="1.50")
    fake_transaction(
        monkeypatch,
        existing=[
            {
                "id": uuid4(),
                "workflow_run_id": uuid4() if changed == "workflow" else workflow_id,
                "idempotency_key": data.idempotency_key,
                "request": saved.model_dump(mode="json", exclude={"idempotency_key"}),
            }
        ],
    )
    if changed == "payload":
        data = data.model_copy(update={"angle": "Different input"})
    with pytest.raises(ConflictError, match="idempotency"):
        service.create_for_customer(uuid4(), "synthetic-token", workflow_id, data)
