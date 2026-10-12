"""Disposable PostgreSQL proof: no paid network call, publication or production database."""

import base64
import io
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

import pytest
from conftest import headers
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_community_unit import character_config

from app.billing.admin import enroll
from app.characters import files, service
from app.config import get_settings
from app.db.repository import transaction
from app.media.files import MediaFileError
from app.media_providers.gemini import GeminiImageResult, GeminiUsage
from app.media_providers.http import ProviderError
from app.models.schemas import CharacterConfig
from app.rendering.service import visual_config
from app.seed import seed
from app.studio import service as studio_service


def raster(color=(52, 84, 132)):
    result = io.BytesIO()
    Image.new("RGB", (768, 1376), color).save(result, "PNG")
    return result.getvalue()


@pytest.fixture
def identities(database):
    """Isolate platform-owner tests from session customer and unenrolled fixtures."""
    result = []
    for index in range(2):
        tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
        ids = seed(
            database,
            f"portrait-test-{uuid4()}",
            "Portrait test",
            "Creator",
            "Mission",
            character_config(),
            tokens,
        )
        identity = {**ids, "tokens": tokens}
        if index == 0:
            with database.begin() as conn:
                enroll(
                    conn,
                    tenant_id=UUID(ids["tenant_id"]),
                    owner_principal_id=uuid5(UUID(ids["tenant_id"]), "ADMIN"),
                    owner_exempt=True,
                    environment="live",
                    reason="Offline platform owner test fixture",
                )
        result.append(identity)
    return result


def internal_job(identity, run):
    with transaction(identity["tenant_id"], identity["tokens"]["ADMIN"]) as repo:
        return repo.one("character_jobs", character_run_id=run["id"])


@pytest.fixture
def creator(client, identities, monkeypatch, tmp_path):
    original = get_settings()
    monkeypatch.setattr(
        studio_service,
        "get_settings",
        lambda: original.model_copy(update={"enable_external_creators": True}),
    )
    monkeypatch.setattr(
        files, "get_settings", lambda: original.model_copy(update={"media_storage_path": tmp_path})
    )
    response = client.post(
        "/v1/studio/influencers",
        headers=headers(identities[0]),
        json={
            "idempotency_key": str(uuid4()),
            "name": "Aarav fixture",
            "category_id": "business",
            "language": "en",
            "tone": "CLEAR",
            "audience": ["Indian small business owners"],
            "objective": "Explain verified business opportunities.",
            "target_country": "IN",
            "character_presentation": "MASCULINE",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def upload(client, identity, creator, **overrides):
    response = client.post(
        f"/v1/studio/influencers/{creator['id']}/character-runs",
        headers=headers(identity),
        json={
            "character_config_version_id": creator["character_config_version_id"],
            "visual_config_version_id": creator["visual_config_version_id"],
            "idempotency_key": str(uuid4()),
            "mode": "UPLOAD",
            "image_base64": base64.b64encode(raster()).decode(),
            **overrides,
        },
    )
    return response


def review(client, identity, run, role="APPROVER", **overrides):
    return client.post(
        f"/v1/studio/character-runs/{run['id']}/review",
        headers=headers(identity, role),
        json={
            "manifest_hash": run["manifest_hash"],
            "decision": "APPROVE",
            "checks": {
                "original_or_authorized": True,
                "identity_matches": True,
                "adult": True,
                "no_text_or_logos": True,
            },
            **overrides,
        },
    )


def test_import_persists_review_required_then_exact_private_visual(client, identities, creator):
    identity = identities[0]
    candidate = upload(client, identity, creator)
    assert candidate.status_code == 200, candidate.text
    run = candidate.json()
    assert run["status"] == "AWAITING_APPROVAL"
    assert internal_job(identity, run)["provider"] == "deterministic"
    assert internal_job(identity, run)["actual_cost"] == 0
    assert "actual_cost" not in run["jobs"][0]
    assert run["manifest"]["angle"] == "PORTRAIT"
    setup = client.get(
        f"/v1/studio/influencers/{creator['id']}/setup", headers=headers(identity)
    ).json()
    assert setup["character"]["has_reference"] is False
    assert (
        client.get(
            f"/v1/studio/character-runs/{run['id']}/portrait", headers=headers(identity)
        ).status_code
        == 200
    )
    approved = review(client, identity, run)
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "APPROVED" and body["current"] is True
    assert body["resulting_visual_config_version_id"] != creator["visual_config_version_id"]
    setup = client.get(
        f"/v1/studio/influencers/{creator['id']}/setup", headers=headers(identity)
    ).json()
    assert setup["character"]["has_reference"] is True
    assert setup["character"]["angle_coverage"] == []
    assert setup["voice"]["current"] is False
    assert (
        client.get(
            f"/v1/studio/influencers/{creator['id']}/portrait", headers=headers(identity)
        ).status_code
        == 200
    )
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        history = repo.all("character_events", character_run_id=run["id"])
        assert {event["event_type"] for event in history} == {
            "CHARACTER_REQUEST_CREATED",
            "CHARACTER_HUMAN_DECISION",
        }


@pytest.mark.parametrize("damage", ["MISSING", "TAMPERED"])
def test_approved_private_portrait_integrity_failure_is_a_setup_prerequisite(
    client, identities, creator, damage
):
    identity = identities[0]
    run = upload(client, identity, creator).json()
    approved = review(client, identity, run)
    assert approved.status_code == 200, approved.text
    visual_id = approved.json()["resulting_visual_config_version_id"]
    voice = client.post(
        f"/v1/influencers/{creator['id']}/media-profiles",
        headers=headers(identity, "ADMIN"),
        json={
            "visual_config_version_id": visual_id,
            "payload": {
                "schema_version": 1,
                "voice_id": "offline-private-reference-fixture",
                "tts_model": "eleven_multilingual_v2",
                "presenter_provider": "heygen",
                "tts_usd_per_1000_characters": "0.1",
                "avatar_usd_per_second": "0.1",
                "price_reference": "offline fixture only",
                "price_checked_at": datetime.now(UTC).isoformat(),
            },
        },
    )
    assert voice.status_code == 200, voice.text
    setup_path = f"/v1/studio/influencers/{creator['id']}/setup"
    before = client.get(setup_path, headers=headers(identity))
    assert before.status_code == 200, before.text
    assert before.json()["character"]["has_reference"]
    assert before.json()["voice"]["current"]

    target = files.path(identity["tenant_id"], creator["id"], run["manifest"]["image_sha256"])
    if damage == "MISSING":
        target.unlink()
    else:
        target.write_bytes(b"changed after exact human approval")

    response = client.get(setup_path, headers=headers(identity))
    assert response.status_code == 200, response.text
    setup = response.json()
    assert setup["character"]["status"] == "REFERENCE_REQUIRED"
    assert not setup["character"]["has_reference"] and setup["character"]["angle_coverage"] == []
    assert setup["voice"]["status"] == "NOT_CONFIGURED" and not setup["voice"]["current"]
    assert setup["voice"]["profile_id"] == voice.json()["id"]
    assert "CHARACTER_IMAGE_INTEGRITY_FAILED" not in response.text
    for path in (
        f"/v1/studio/influencers/{creator['id']}/portrait",
        f"/v1/studio/character-runs/{run['id']}/portrait",
    ):
        assert client.get(path, headers=headers(identity)).status_code == 409
    with transaction(identity["tenant_id"], identity["tokens"]["OPERATOR"]) as repo:
        with pytest.raises(MediaFileError):
            visual_config(repo.one("visual_config_versions", id=visual_id))


def test_operator_cannot_approve_or_mutate_protected_character_status(client, identities, creator):
    run = upload(client, identities[0], creator).json()
    assert review(client, identities[0], run, role="OPERATOR").status_code == 403
    with pytest.raises(DBAPIError):
        with transaction(identities[0]["tenant_id"], identities[0]["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("UPDATE character_runs SET status='APPROVED' WHERE id=:id"), {"id": run["id"]}
            )


def test_cross_tenant_candidate_retrieval_evidence_reference_approval_and_mutation_denied(
    client, identities, creator
):
    run = upload(client, identities[0], creator).json()
    for path in (
        f"/v1/studio/character-runs/{run['id']}",
        f"/v1/studio/character-runs/{run['id']}/portrait",
        f"/v1/studio/influencers/{creator['id']}/character-runs",
    ):
        assert client.get(path, headers=headers(identities[1])).status_code == 404
    assert review(client, identities[1], run).status_code == 404
    assert upload(client, identities[1], creator).status_code == 404
    with transaction(identities[1]["tenant_id"], identities[1]["tokens"]["OPERATOR"]) as repo:
        assert (
            repo.connection.execute(
                text("SELECT count(*) FROM character_runs WHERE id=:id"), {"id": run["id"]}
            ).scalar_one()
            == 0
        )


def test_import_same_key_same_bytes_replays_even_after_approval_and_changed_bytes_conflict(
    client, identities, creator
):
    key = str(uuid4())
    first = upload(client, identities[0], creator, idempotency_key=key).json()
    assert review(client, identities[0], first).status_code == 200
    repeated = upload(client, identities[0], creator, idempotency_key=key)
    assert repeated.status_code == 200 and repeated.json()["id"] == first["id"]
    changed = upload(
        client,
        identities[0],
        creator,
        idempotency_key=key,
        image_base64=base64.b64encode(raster((80, 20, 100))).decode(),
    )
    assert changed.status_code == 409


@pytest.mark.parametrize("_attempt", range(5))
def test_concurrent_same_key_import_commits_one_candidate(
    client, identities, creator, _attempt, monkeypatch
):
    failures = []

    def observe(stage, function):
        def call(*args, **kwargs):
            try:
                return function(*args, **kwargs)
            except MediaFileError as error:
                # These exceptions contain fixed categories, never raw paths/keys.
                failures.append((stage, str(error)))
                raise

        return call

    for stage in ("decode", "store", "load"):
        monkeypatch.setattr(files, stage, observe(stage, getattr(files, stage)))
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(
            pool.map(
                lambda _: upload(client, identities[0], creator, idempotency_key=key), range(3)
            )
        )
    assert all(response.status_code == 200 for response in responses), {
        "status_codes": [response.status_code for response in responses],
        "fixed_categories": failures,
    }
    assert len({response.json()["id"] for response in responses}) == 1


def test_approval_requires_current_candidate_hash_revision_and_unaltered_bytes(
    client, identities, creator
):
    run = upload(client, identities[0], creator).json()
    assert review(client, identities[0], run, manifest_hash="0" * 64).status_code == 409
    newer = upload(
        client,
        identities[0],
        creator,
        image_base64=base64.b64encode(raster((60, 120, 30))).decode(),
    ).json()
    assert review(client, identities[0], run).status_code == 409
    assert review(client, identities[0], newer).status_code == 200
    assert review(client, identities[0], run).status_code == 409
    files.path(
        identities[0]["tenant_id"], creator["id"], newer["manifest"]["image_sha256"]
    ).write_bytes(b"changed")
    assert (
        client.get(
            f"/v1/studio/influencers/{creator['id']}/portrait", headers=headers(identities[0])
        ).status_code
        == 409
    )


def test_rejected_candidate_never_becomes_reference(client, identities, creator):
    run = upload(client, identities[0], creator).json()
    result = review(
        client,
        identities[0],
        run,
        decision="REJECT",
        checks={
            "original_or_authorized": False,
            "identity_matches": False,
            "adult": False,
            "no_text_or_logos": False,
        },
    )
    assert result.status_code == 200 and result.json()["status"] == "REJECTED"
    assert result.json()["resulting_visual_config_version_id"] is None
    assert review(client, identities[0], run).status_code == 409


def activate_fake_generation(
    client, identity, monkeypatch, maximum="50", day="10000", fail=None, during_generation=None
):
    from types import SimpleNamespace

    original = get_settings()
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: original.model_copy(
            update={
                "character_generation_live_enabled": True,
                "gemini_api_key": SecretStr("fixture-key"),
            }
        ),
    )
    policy = client.post(
        "/v1/studio/character-generation-policy",
        headers=headers(identity, "ADMIN"),
        json={
            "image_usd_per_image": "4.20",
            "price_reference": "fixture-only offline reviewed bound",
            "price_checked_at": datetime.now(UTC).isoformat(),
            "enabled": True,
        },
    )
    assert policy.status_code == 200, policy.text
    spend = client.post(
        "/v1/media-spend-policy",
        headers=headers(identity, "ADMIN"),
        json={
            "per_run_usd": maximum,
            "per_day_usd": day,
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            "enabled": True,
        },
    )
    assert spend.status_code == 200, spend.text
    calls = []

    class FakeGemini:
        def __init__(self, key):
            pass

        def verify_capacity(self):
            return SimpleNamespace(input_token_limit=131072, output_token_limit=65536)

        def generate_portrait(self, parameters):
            calls.append(parameters)
            if fail:
                raise ProviderError(fail)
            if during_generation:
                during_generation()
            return GeminiImageResult(
                image=raster(),
                mime_type="image/png",
                width=768,
                height=1376,
                usage=GeminiUsage(
                    prompt_token_count=60,
                    candidates_token_count=1124,
                    thoughts_token_count=10,
                    total_token_count=1194,
                ),
                model_version="gemini-3.1-flash-image",
                response_id="fixture-response",
                request_id="fixture-request",
            )

    monkeypatch.setattr(service, "Gemini", FakeGemini)
    return calls


def generate(client, identity, creator, **overrides):
    collection = client.get(
        f"/v1/studio/influencers/{creator['id']}/character-runs", headers=headers(identity)
    ).json()
    return client.post(
        f"/v1/studio/influencers/{creator['id']}/character-runs",
        headers=headers(identity),
        json={
            "character_config_version_id": creator["character_config_version_id"],
            "visual_config_version_id": creator["visual_config_version_id"],
            "idempotency_key": str(uuid4()),
            "mode": "GENERATE",
            "offer_id": collection["dependencies"]["offer"]["offer_id"],
            **overrides,
        },
    )


def test_generation_persists_reserved_typed_attempt_and_unknown_actual_cost(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch)
    result = generate(client, identities[0], creator)
    assert result.status_code == 200, result.text
    run = result.json()
    assert run["status"] == "CREATED" and run["jobs"] == []
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "AWAITING_APPROVAL"
    job = internal_job(identities[0], body)
    assert job["expected_max_cost"] == Decimal("4.20")
    assert job["actual_cost"] is None
    assert GeminiUsage.model_validate(job["provider_usage"]).total_token_count == 1194
    assert len(calls) == 1
    assert (
        client.post(
            f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
        ).json()["status"]
        == "AWAITING_APPROVAL"
    )
    assert len(calls) == 1
    assert review(client, identities[0], body).status_code == 200
    costs = client.get(
        "/v1/billing/unit-economics/observations", headers=headers(identities[0], "ADMIN")
    ).json()
    assert costs["unknown_cost_events"] >= 1 and costs["total_actual_usd"] is None
    assert float(costs["media_reserved_usd"]) >= 4.20
    assert any(
        row["provider"] == "gemini" and row["unknown_events"] >= 1 for row in costs["providers"]
    )


def test_budget_and_disabled_gate_fail_before_paid_execution(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch, maximum="1", day="1")
    assert generate(client, identities[0], creator, maximum_cost_usd="1").status_code == 422
    run = generate(client, identities[0], creator).json()
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert response.status_code == 409 and calls == []
    assert (
        client.get(f"/v1/studio/character-runs/{run['id']}", headers=headers(identities[0])).json()[
            "jobs"
        ]
        == []
    )
    original = get_settings()
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: original.model_copy(update={"character_generation_live_enabled": False}),
    )
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert response.status_code == 409 and calls == []


def test_uncertain_paid_submission_retains_reservation_blocks_replay_and_replacement(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch, fail="UNKNOWN_OUTCOME")
    run = generate(client, identities[0], creator).json()
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "UNKNOWN_OUTCOME"
    assert internal_job(identities[0], body)["expected_max_cost"] == Decimal("4.20")
    assert internal_job(identities[0], body)["actual_cost"] is None
    assert (
        client.post(
            f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
        ).json()["status"]
        == "UNKNOWN_OUTCOME"
    )
    assert generate(client, identities[0], creator).status_code == 409
    assert len(calls) == 1


def test_restart_without_receipt_never_resubmits_and_enters_unknown(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch)
    run = generate(client, identities[0], creator).json()
    with transaction(identities[0]["tenant_id"], identities[0]["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(text("SELECT reserve_character_job(:r)"), {"r": run["id"]})
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "UNKNOWN_OUTCOME"
    assert calls == []


def test_stale_identity_during_generation_preserves_success_usage_but_blocks_reference(
    client, identities, creator, monkeypatch
):
    def change_identity():
        response = client.post(
            f"/v1/studio/influencers/{creator['id']}/identity",
            headers=headers(identities[0]),
            json={
                "configuration_version_id": creator["character_config_version_id"],
                "visual_config_version_id": creator["visual_config_version_id"],
                "name": "Aarav revised fixture",
                "character_presentation": "FEMININE",
            },
        )
        assert response.status_code == 200, response.text

    calls = activate_fake_generation(
        client, identities[0], monkeypatch, during_generation=change_identity
    )
    run = generate(client, identities[0], creator).json()
    result = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["status"] == "BLOCKED" and body["error_category"] == "STALE_IDENTITY"
    assert body["current"] is False and body["jobs"][0]["status"] == "SUCCEEDED"
    job = internal_job(identities[0], body)
    assert GeminiUsage.model_validate(job["provider_usage"]).total_token_count == 1194
    assert job["actual_cost"] is None and body["manifest"] is not None
    assert review(client, identities[0], body).status_code == 404
    assert len(calls) == 1


def test_free_recovery_does_not_generate_a_created_request(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch)
    run = generate(client, identities[0], creator).json()
    result = client.post(
        f"/v1/studio/character-runs/{run['id']}/resume-free", headers=headers(identities[0])
    )
    assert result.status_code == 409 and calls == []
    assert (
        client.get(f"/v1/studio/character-runs/{run['id']}", headers=headers(identities[0])).json()[
            "jobs"
        ]
        == []
    )


def test_completed_local_receipt_recovers_without_another_paid_call(
    client, identities, creator, monkeypatch
):
    calls = activate_fake_generation(client, identities[0], monkeypatch)
    run = generate(client, identities[0], creator).json()
    finish = service._finish

    def interrupt(*args):
        raise RuntimeError("fixture checkpoint interruption")

    monkeypatch.setattr(service, "_finish", interrupt)
    with pytest.raises(RuntimeError, match="fixture checkpoint interruption"):
        client.post(
            f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identities[0])
        )
    monkeypatch.setattr(service, "_finish", finish)
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/resume-free", headers=headers(identities[0])
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "AWAITING_APPROVAL"
    assert len(calls) == 1


def test_customer_admin_cannot_set_platform_generation_prices(database, client, identities):
    from app.config import REPO_ROOT

    config = CharacterConfig.model_validate_json(
        (REPO_ROOT / "characters/sofia/runtime.json").read_text(encoding="utf-8-sig")
    )
    tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
    suffix = str(uuid4())
    identity = {
        **seed(
            database,
            f"character-price-{suffix}",
            "Character price fixture",
            "Price fixture",
            "Fixture mission",
            config,
            tokens,
        ),
        "tokens": tokens,
    }
    with transaction(identity["tenant_id"], tokens["ADMIN"]) as repo:
        principal = repo.principal_id
    with database.begin() as conn:
        account = conn.execute(
            text(
                "INSERT INTO private.billing_accounts(owner_principal_id,environment) VALUES(:p,'live') RETURNING id"
            ),
            {"p": principal},
        ).scalar_one()
        conn.execute(
            text("INSERT INTO private.billing_tenants(tenant_id,account_id) VALUES(:t,:a)"),
            {"t": identity["tenant_id"], "a": account},
        )
    response = client.post(
        "/v1/studio/character-generation-policy",
        headers=headers(identity, "ADMIN"),
        json={
            "image_usd_per_image": "4.20",
            "price_reference": "fixture-only reviewed bound",
            "price_checked_at": datetime.now(UTC).isoformat(),
            "enabled": True,
        },
    )
    assert response.status_code == 403
