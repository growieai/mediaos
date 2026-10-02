"""Real persisted API responses retain downstream review pins without provider costs."""

import re
from uuid import uuid4

import test_media_integration as media_tests
import test_video_plans as video_tests
from conftest import headers
from test_generated_visuals_integration import generated_profile, request_data

media_identities = media_tests.media_identities
media_parent = media_tests.media_parent
mock_writer = video_tests.mock_writer
forbid_media_network = media_tests.forbid_media_network


def test_public_script_review_media_and_scene_preparation_preserve_exact_contracts(
    client, media_parent, mock_writer, forbid_media_network
):
    identity, workflow, _ = media_parent
    plan = video_tests.create_plan(client, media_parent)
    assert re.fullmatch(r"[0-9a-f]{64}", plan["plan_hash"])
    assert plan["asset_version_id"] == workflow["asset_version_id"]
    assert plan["research_version_id"] == workflow["research_version_id"]
    assert plan["qa_report_id"] == workflow["qa_report_id"]
    assert "model_policy_limit_usd" not in plan["request"]
    assert all("cost" not in step and "tokens" not in step for step in plan["steps"])
    collection = video_tests.collection(client, media_parent)
    assert collection["plans"][-1]["plan_hash"] == plan["plan_hash"]
    assert "policy_limit_usd" not in collection["generation"]

    approved = video_tests.approve_plan(client, identity, plan)
    assert approved["status"] == "APPROVED" and approved["plan_hash"] == plan["plan_hash"]
    media = video_tests.prepare_media(client, media_parent, approved)
    assert media["video_plan_id"] == plan["id"] and media["plan_current"]
    assert media["script_hash"] and media["script"] == plan["payload"]["script"]
    assert media["manifest_hash"] is None and media["manifest"] is None
    assert "spend_policy" not in media and "cost_events" not in media
    media_tests.budget(identity)
    profile = generated_profile(identity)
    response = client.post(
        f"/v1/media-runs/{media['id']}/generated-visuals",
        headers=headers(identity),
        json={
            "profile_id": str(profile),
            "request": request_data(),
            "idempotency_key": str(uuid4()),
        },
    )
    assert response.status_code == 200, response.text
    scene = response.json()
    assert scene["media_run_id"] == media["id"]
    assert scene["video_plan_id"] == plan["id"]
    assert scene["script_hash"] == media["script_hash"]
    assert scene["image_manifest_hash"] is None and scene["manifest_hash"] is None
    assert scene["request"]["shots"][0]["block_id"] == "hook"
    refreshed = client.get(
        f"/v1/media-runs/{media['id']}/generated-visuals", headers=headers(identity)
    )
    assert refreshed.status_code == 200, refreshed.text
    assert refreshed.json()["run"]["media_run_id"] == media["id"]
    assert refreshed.json()["run"]["script_hash"] == media["script_hash"]
    assert "payload" not in refreshed.json()["profiles"][0]
    assert scene["jobs"] == []  # Preparing the saved lineage makes no provider call.
