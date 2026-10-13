"""Explicit bounded replacement preserves uncertainty, ownership and human approval."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

import pytest
from conftest import headers
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_character_references_integration import (
    activate_fake_generation,
    generate,
    internal_job,
    raster,
    review,
)
from test_character_references_integration import creator as portrait_creator_fixture
from test_character_references_integration import identities as portrait_identities_fixture

from app.characters import service
from app.db.repository import transaction
from app.media_providers.gemini import GeminiImageResult, GeminiUsage


@pytest.fixture(name="identities")
def portrait_identities(database):
    return portrait_identities_fixture.__wrapped__(database)


@pytest.fixture(name="creator")
def portrait_creator(client, identities, monkeypatch, tmp_path):
    return portrait_creator_fixture.__wrapped__(client, identities, monkeypatch, tmp_path)


@pytest.fixture
def uncertain(client, identities, creator, monkeypatch):
    identity = identities[0]
    calls = activate_fake_generation(
        client, identity, monkeypatch, maximum="4.20", day="10", fail="INVALID_OUTPUT"
    )
    run = generate(client, identity, creator).json()
    response = client.post(
        f"/v1/studio/character-runs/{run['id']}/execute", headers=headers(identity)
    )
    assert response.status_code == 200, response.text
    run = response.json()
    assert run["status"] == "UNKNOWN_OUTCOME"
    with transaction(identity["tenant_id"], identity["tokens"]["ADMIN"]) as repo:
        row = repo.one("character_runs", id=run["id"])
        job = repo.one("character_jobs", character_run_id=run["id"])
        budget = repo.all("media_spend_policies")[-1]
    body = {
        "schema_version": 1,
        "job_id": str(job["id"]),
        "input_hash": row["input_hash"],
        "character_config_version_id": str(row["character_config_version_id"]),
        "visual_config_version_id": str(row["visual_config_version_id"]),
        "spend_policy_id": str(budget["id"]),
        "maximum_combined_cost_usd": "8.40",
        "expires_at": (datetime.now(UTC) + timedelta(minutes=15)).isoformat(),
        "accepted_unknown_charge": True,
        "reason": "No valid portrait is saved; retain unknown charge and authorize one bounded replacement.",
        "idempotency_key": str(uuid4()),
    }
    return {"identity": identity, "run": run, "row": row, "job": job, "body": body, "calls": calls}


def reconcile(client, uncertain, role="ADMIN", **overrides):
    return client.post(
        f"/v1/studio/character-runs/{uncertain['run']['id']}/reconcile",
        headers=headers(uncertain["identity"], role),
        json={**uncertain["body"], **overrides},
    )


def replacement(client, uncertain, reconciliation_id, key=None, **overrides):
    offer = client.get(
        f"/v1/studio/influencers/{uncertain['row']['influencer_id']}/character-runs",
        headers=headers(uncertain["identity"]),
    ).json()["dependencies"]["offer"]["offer_id"]
    return client.post(
        f"/v1/studio/character-runs/{uncertain['run']['id']}/replacement",
        headers=headers(uncertain["identity"], "ADMIN"),
        json={
            "reconciliation_id": str(reconciliation_id),
            "offer_id": offer,
            "idempotency_key": key or str(uuid4()),
            **overrides,
        },
    )


def prepare_replacement(client, uncertain):
    response = reconcile(client, uncertain)
    assert response.status_code == 200, response.text
    previous = response.json()
    created = replacement(client, uncertain, previous["reconciliation_id"])
    assert created.status_code == 200, created.text
    return previous, created.json()


def successful_adapter(monkeypatch, uncertain):
    def portrait(_self, parameters):
        uncertain["calls"].append(parameters)
        return GeminiImageResult(
            image=raster(),
            mime_type="image/png",
            width=768,
            height=1376,
            usage=GeminiUsage(
                prompt_token_count=60, candidates_token_count=1124, total_token_count=1184
            ),
            model_version="gemini-3.1-flash-image",
            response_id="offline-replacement",
        )

    monkeypatch.setattr(service.Gemini, "generate_portrait", portrait)


def test_reconciliation_preserves_original_and_one_replacement_requires_human_review(
    client, uncertain, creator, monkeypatch
):
    previous, new = prepare_replacement(client, uncertain)
    assert previous["status"] == "UNKNOWN_OUTCOME" and previous["replacement_run_id"] is None
    assert new["status"] == "CREATED" and new["jobs"] == []
    assert new["id"] != previous["id"]
    successful_adapter(monkeypatch, uncertain)
    response = client.post(
        f"/v1/studio/character-runs/{new['id']}/execute", headers=headers(uncertain["identity"])
    )
    assert response.status_code == 200, response.text
    candidate = response.json()
    assert candidate["status"] == "AWAITING_APPROVAL"
    assert candidate["manifest"] and len(uncertain["calls"]) == 2
    assert (
        client.get(
            f"/v1/studio/character-runs/{new['id']}/portrait",
            headers=headers(uncertain["identity"]),
        ).headers["content-type"]
        == "image/png"
    )
    historical = client.get(
        f"/v1/studio/character-runs/{previous['id']}", headers=headers(uncertain["identity"])
    ).json()
    assert (
        historical["replacement_run_id"] == new["id"] and historical["status"] == "UNKNOWN_OUTCOME"
    )
    assert review(client, uncertain["identity"], candidate, role="OPERATOR").status_code == 403
    assert review(client, uncertain["identity"], candidate).status_code == 200
    with transaction(
        uncertain["identity"]["tenant_id"], uncertain["identity"]["tokens"]["ADMIN"]
    ) as repo:
        assert repo.one("character_runs", id=previous["id"]) == uncertain["row"]
        assert repo.one("character_jobs", id=uncertain["job"]["id"]) == uncertain["job"]
        jobs = repo.all("character_jobs", influencer_id=creator["id"])
        assert sum(row["expected_max_cost"] for row in jobs) == Decimal("8.40")
        assert all(row["actual_cost"] is None for row in jobs)
    # Reconciliation never opens the old run to blind execution or ordinary paid creation.
    assert generate(client, uncertain["identity"], creator).status_code == 409


@pytest.mark.parametrize("role", ["OPERATOR", "APPROVER"])
def test_reconciliation_requires_platform_owner_administrator(client, uncertain, role):
    assert reconcile(client, uncertain, role).status_code == 403


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"accepted_unknown_charge": False}, 422),
        ({"input_hash": "0" * 64}, 409),
        ({"job_id": str(uuid4())}, 409),
        ({"character_config_version_id": str(uuid4())}, 409),
        ({"visual_config_version_id": str(uuid4())}, 409),
        ({"spend_policy_id": str(uuid4())}, 409),
        ({"maximum_combined_cost_usd": "4.20"}, 409),
        ({"maximum_combined_cost_usd": "0"}, 422),
        ({"reason": "padded reason is forbidden "}, 422),
        ({"provider_charge_usd": "0"}, 422),
    ],
)
def test_exact_reconciliation_pins_and_unknown_charge_acknowledgement_fail_closed(
    client, uncertain, overrides, code
):
    assert reconcile(client, uncertain, **overrides).status_code == code
    assert len(uncertain["calls"]) == 1


@pytest.mark.parametrize("offset", [timedelta(seconds=-1), timedelta(days=2)])
def test_expired_or_unbounded_reconciliation_is_rejected(client, uncertain, offset):
    assert (
        reconcile(
            client, uncertain, expires_at=(datetime.now(UTC) + offset).isoformat()
        ).status_code
        == 409
    )


def test_same_reconciliation_key_replays_exactly_and_changed_payload_conflicts(client, uncertain):
    first = reconcile(client, uncertain)
    second = reconcile(client, uncertain)
    assert first.status_code == second.status_code == 200
    assert first.json()["reconciliation_id"] == second.json()["reconciliation_id"]
    assert (
        reconcile(
            client, uncertain, reason="A different acknowledgement cannot reuse the same key."
        ).status_code
        == 409
    )
    assert reconcile(client, uncertain, idempotency_key=str(uuid4())).status_code == 409


def test_concurrent_exact_reconciliation_and_replacement_commit_once(client, uncertain):
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(lambda _: reconcile(client, uncertain), range(3)))
    assert all(row.status_code == 200 for row in responses)
    reconciliation_id = responses[0].json()["reconciliation_id"]
    assert len({row.json()["reconciliation_id"] for row in responses}) == 1
    key = str(uuid4())
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(
            pool.map(lambda _: replacement(client, uncertain, reconciliation_id, key), range(3))
        )
    assert all(row.status_code == 200 for row in responses), [row.status_code for row in responses]
    assert len({row.json()["id"] for row in responses}) == 1
    assert replacement(client, uncertain, reconciliation_id).status_code == 409
    with transaction(
        uncertain["identity"]["tenant_id"], uncertain["identity"]["tokens"]["ADMIN"]
    ) as repo:
        assert len(repo.all("character_replacements", reconciliation_id=reconciliation_id)) == 1


def test_reconciliation_alone_cannot_bypass_ordinary_create_or_direct_reserve(
    client, uncertain, creator
):
    assert reconcile(client, uncertain).status_code == 200
    assert generate(client, uncertain["identity"], creator).status_code == 409
    with pytest.raises(DBAPIError):
        with transaction(
            uncertain["identity"]["tenant_id"], uncertain["identity"]["tokens"]["ADMIN"]
        ) as repo:
            repo.connection.execute(
                text("SELECT reserve_character_job(:r)"), {"r": uncertain["run"]["id"]}
            )
    assert len(uncertain["calls"]) == 1


def test_combined_ceiling_blocks_a_replacement_even_if_today_budget_fits(client, uncertain):
    first = reconcile(client, uncertain, maximum_combined_cost_usd="8.39")
    assert first.status_code == 200, first.text
    assert replacement(client, uncertain, first.json()["reconciliation_id"]).status_code == 409
    assert len(uncertain["calls"]) == 1


def test_policy_change_after_replacement_creation_blocks_reservation_before_paid_call(
    client, uncertain
):
    _old, new = prepare_replacement(client, uncertain)
    response = client.post(
        "/v1/media-spend-policy",
        headers=headers(uncertain["identity"], "ADMIN"),
        json={
            "per_run_usd": "4.20",
            "per_day_usd": "10",
            "enabled": True,
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    result = client.post(
        f"/v1/studio/character-runs/{new['id']}/execute", headers=headers(uncertain["identity"])
    )
    assert result.status_code == 409 and len(uncertain["calls"]) == 1
    assert internal_job(uncertain["identity"], uncertain["run"])["actual_cost"] is None


def test_reconciliation_and_replacement_are_invisible_cross_tenant(client, uncertain, identities):
    old, new = prepare_replacement(client, uncertain)
    other = identities[1]
    assert (
        client.post(
            f"/v1/studio/character-runs/{old['id']}/reconcile",
            headers=headers(other, "ADMIN"),
            json=uncertain["body"],
        ).status_code
        == 404
    )
    assert (
        client.get(f"/v1/studio/character-runs/{new['id']}", headers=headers(other)).status_code
        == 404
    )
    with transaction(other["tenant_id"], other["tokens"]["ADMIN"]) as repo:
        assert repo.all("character_reconciliations") == []
        assert repo.all("character_replacements") == []


@pytest.mark.parametrize("table", ["character_reconciliations", "character_replacements"])
def test_runtime_cannot_modify_or_insert_reconciliation_records(client, uncertain, table):
    prepare_replacement(client, uncertain)
    for operation in (
        f"DELETE FROM {table}",
        f"UPDATE {table} SET actor_id=actor_id",
        f"INSERT INTO {table}(tenant_id) VALUES(:t)",
    ):
        with pytest.raises(DBAPIError):
            with transaction(
                uncertain["identity"]["tenant_id"], uncertain["identity"]["tokens"]["ADMIN"]
            ) as repo:
                repo.connection.execute(text(operation), {"t": uncertain["identity"]["tenant_id"]})


def test_explicit_admin_maintenance_context_requires_actual_owner_and_exact_target(
    database, uncertain
):
    owner = uuid5(UUID(uncertain["identity"]["tenant_id"]), "ADMIN")
    with database.begin() as conn:
        conn.execute(
            text("SELECT private.authorize_character_maintenance(:t,:p,:r)"),
            {"t": uncertain["identity"]["tenant_id"], "p": owner, "r": uncertain["run"]["id"]},
        )
        reconciliation = conn.execute(
            text("SELECT reconcile_character_run(:r,CAST(:p AS jsonb),:c)"),
            {"r": uncertain["run"]["id"], "p": json.dumps(uncertain["body"]), "c": uuid4()},
        ).scalar_one()
        assert reconciliation
        event = conn.execute(
            text(
                "SELECT details FROM character_events WHERE character_run_id=:r AND event_type='CHARACTER_UNKNOWN_RECONCILED'"
            ),
            {"r": uncertain["run"]["id"]},
        ).scalar_one()
        assert event["authorization_mode"] == "ADMIN_MAINTENANCE"
    with pytest.raises(DBAPIError):
        with database.begin() as conn:
            conn.execute(
                text("SELECT private.authorize_character_maintenance(:t,:p,:r)"),
                {
                    "t": uncertain["identity"]["tenant_id"],
                    "p": uuid4(),
                    "r": uncertain["run"]["id"],
                },
            )
    with pytest.raises(DBAPIError):
        with transaction(
            uncertain["identity"]["tenant_id"], uncertain["identity"]["tokens"]["ADMIN"]
        ) as repo:
            repo.connection.execute(
                text("SELECT private.authorize_character_maintenance(:t,:p,:r)"),
                {"t": uncertain["identity"]["tenant_id"], "p": owner, "r": uncertain["run"]["id"]},
            )
