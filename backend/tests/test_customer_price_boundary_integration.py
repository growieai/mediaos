"""Disposable PostgreSQL customer-price contracts; never paid generation or network."""

import base64
import hashlib
import io
import json
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4, uuid5

import pytest
from conftest import headers
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.billing.admin import enroll
from app.characters import files, service
from app.characters.schemas import GenerationPolicy
from app.config import get_settings
from app.db.repository import transaction
from app.media.schemas import SpendPolicy
from app.media.service import spend_policy
from app.models.schemas import CharacterConfig
from app.rendering.seed import seed_visual_config
from app.seed import seed


def character_config():
    return CharacterConfig(
        persona="An original virtual local business assistant",
        voice="Plain language",
        visual_policy="An original fictional adult",
        brand_policy="No product promotion",
        language="en",
        audience=["Local business owners"],
        franchise="Verified notes",
        objective="Explain verified information",
        tone="clear",
        disclosure="This is an AI creator.",
        headline="For your reference",
        cta="Read the source.",
        cta_type="READ_SOURCE",
        brand_association_level=0,
        max_brand_association_level=0,
        min_slides=1,
        max_slides=10,
        creative_allowlist=["For your reference", "Read the source."],
    )


def price_policy(amount="4.20"):
    return {
        "schema_version": 1,
        "image_usd_per_image": amount,
        "price_reference": "Offline synthetic integration fixture; no provider price claim",
        "price_checked_at": datetime.now(UTC).isoformat(),
        "enabled": True,
    }


@pytest.fixture
def price_identity(database, monkeypatch, tmp_path):
    """Every test owns new accounts; no exemptions leak into shared fixtures."""
    original = get_settings()
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: original.model_copy(
            update={
                "character_generation_live_enabled": True,
                "gemini_api_key": SecretStr("offline-fixture-never-a-real-provider-key"),
            }
        ),
    )
    monkeypatch.setattr(
        files, "get_settings", lambda: original.model_copy(update={"media_storage_path": tmp_path})
    )

    def forbid_provider(*args, **kwargs):
        raise AssertionError("Customer-price boundary tests must never construct a provider")

    monkeypatch.setattr(service, "Gemini", forbid_provider)

    def make(*, owner_exempt):
        tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
        config = character_config()
        ids = seed(
            database,
            f"customer-price-{uuid4()}",
            "Disposable price workspace",
            "Original creator",
            "Verified information",
            config,
            tokens,
        )
        tenant = UUID(ids["tenant_id"])
        influencer = UUID(ids["influencer_id"])
        visual_id = seed_visual_config(database, tenant, influencer, "Creator", config.disclosure)
        with database.begin() as conn:
            character_id = conn.execute(
                text(
                    "SELECT character_config_version_id FROM influencer_versions "
                    "WHERE tenant_id=:t AND influencer_id=:i ORDER BY version DESC LIMIT 1"
                ),
                {"t": tenant, "i": influencer},
            ).scalar_one()

        # Stage immutable operational configuration before enrollment so a customer's
        # later rejection proves the commercial gate, rather than a missing policy.
        policy = service.set_policy(
            tenant,
            tokens["ADMIN"],
            GenerationPolicy.model_validate_json(json.dumps(price_policy())),
        )
        spend_policy(
            tenant,
            tokens["ADMIN"],
            SpendPolicy(
                per_run_usd="5.00",
                per_day_usd="10.00",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                enabled=True,
            ),
        )
        owner = uuid5(tenant, "ADMIN")
        with database.begin() as conn:
            account = enroll(
                conn,
                tenant_id=tenant,
                owner_principal_id=owner,
                owner_exempt=owner_exempt,
                environment="live",
                reason="Explicit disposable customer-price boundary test enrollment",
            )
            # An ADMIN in the same exempt workspace is not the named platform owner.
            other_admin = uuid4()
            other_token = secrets.token_urlsafe(32)
            conn.execute(
                text("INSERT INTO principals(id,name,token_hash) VALUES(:p,'Other test admin',:h)"),
                {"p": other_admin, "h": hashlib.sha256(other_token.encode()).hexdigest()},
            )
            conn.execute(
                text(
                    "INSERT INTO tenant_memberships(tenant_id,principal_id,roles) "
                    "VALUES(:t,:p,ARRAY['ADMIN'])"
                ),
                {"t": tenant, "p": other_admin},
            )
        return {
            **ids,
            "tokens": tokens | {"OTHER_ADMIN": other_token},
            "owner": owner,
            "account_id": account,
            "character_config_version_id": str(character_id),
            "visual_config_version_id": str(visual_id),
            "offer_id": str(policy["id"]),
        }

    return make


def path(identity):
    return f"/v1/studio/influencers/{identity['influencer_id']}/character-runs"


def request_data(identity, **changes):
    return {
        "character_config_version_id": identity["character_config_version_id"],
        "visual_config_version_id": identity["visual_config_version_id"],
        "idempotency_key": str(uuid4()),
        "mode": "GENERATE",
        "offer_id": identity["offer_id"],
        **changes,
    }


def assert_costs_private(payload):
    forbidden = {
        "provider",
        "model",
        "adapter",
        "maximum_cost_usd",
        "generation_maximum_cost_usd",
        "image_usd_per_image",
        "expected_max_cost",
        "actual_cost",
        "provider_usage",
        "token_usage",
        "input_hash",
        "prompt_version",
        "price_reference",
    }
    if isinstance(payload, dict):
        assert forbidden.isdisjoint(payload)
        for value in payload.values():
            assert_costs_private(value)
    elif isinstance(payload, list):
        for value in payload:
            assert_costs_private(value)


def assert_no_execution(identity):
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert repo.all("character_jobs") == []


def test_platform_operator_requires_named_owner_admin_and_exempt_account(database, price_identity):
    owner = price_identity(owner_exempt=True)
    customer = price_identity(owner_exempt=False)
    for identity, role, allowed in (
        (owner, "ADMIN", True),
        (owner, "OPERATOR", False),
        (owner, "OTHER_ADMIN", False),
        (customer, "ADMIN", False),
        (customer, "OTHER_ADMIN", False),
    ):
        with transaction(UUID(identity["tenant_id"]), identity["tokens"][role]) as repo:
            assert (
                repo.connection.execute(text("SELECT billing_platform_operator()")).scalar_one()
                is allowed
            )
    # Even the named principal loses operator access if maintenance removes ADMIN.
    with database.begin() as conn:
        conn.execute(
            text(
                "UPDATE tenant_memberships SET roles=ARRAY['OPERATOR'] "
                "WHERE tenant_id=:t AND principal_id=:p"
            ),
            {"t": UUID(owner["tenant_id"]), "p": owner["owner"]},
        )
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["ADMIN"]) as repo:
        assert (
            repo.connection.execute(text("SELECT billing_platform_operator()")).scalar_one()
            is False
        )


def test_customer_and_nonowner_workspace_admin_cannot_read_operational_costs(
    client, price_identity
):
    owner = price_identity(owner_exempt=True)
    customer = price_identity(owner_exempt=False)
    routes = (
        "/v1/billing/unit-economics",
        "/v1/billing/unit-economics/observations",
        "/v1/studio/character-generation-policy",
        "/v1/media-spend-policy",
        "/v1/text-ai-policy",
    )
    for route in routes:
        permitted = client.get(route, headers=headers(owner, "ADMIN"))
        assert permitted.status_code == 200, permitted.text
        for identity, role in ((customer, "ADMIN"), (owner, "OTHER_ADMIN"), (owner, "OPERATOR")):
            denied = client.get(route, headers=headers(identity, role))
            assert denied.status_code == 403, (route, role, denied.text)


def test_runtime_sql_policy_write_requires_named_platform_owner(price_identity):
    owner = price_identity(owner_exempt=True)
    customer = price_identity(owner_exempt=False)
    for identity, role in ((owner, "OTHER_ADMIN"), (customer, "ADMIN")):
        with pytest.raises(DBAPIError) as rejected:
            with transaction(UUID(identity["tenant_id"]), identity["tokens"][role]) as repo:
                repo.connection.execute(
                    text("SELECT set_character_generation_policy(CAST(:policy AS jsonb))"),
                    {"policy": json.dumps(price_policy())},
                )
        assert getattr(rejected.value.orig, "sqlstate", None) == "42501"
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["ADMIN"]) as repo:
        saved = repo.connection.execute(
            text("SELECT set_character_generation_policy(CAST(:policy AS jsonb))"),
            {"policy": json.dumps(price_policy())},
        ).scalar_one()
        assert repo.one("character_generation_policies", id=saved)["version"] == 2


def test_customer_generation_accepts_only_opaque_offer_never_provider_maximum(
    client, price_identity
):
    owner = price_identity(owner_exempt=True)
    valid = request_data(owner)
    invalid = [valid | {"maximum_cost_usd": "4.20"}, valid | {"offer_id": None}]
    missing_offer = dict(valid)
    missing_offer.pop("offer_id")
    invalid.append(missing_offer)
    for payload in invalid:
        response = client.post(path(owner), headers=headers(owner), json=payload)
        assert response.status_code == 422, response.text
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["OPERATOR"]) as repo:
        assert repo.all("character_runs") == []
    assert_no_execution(owner)


def test_owner_offer_is_zero_retail_price_and_public_run_hides_reservation(client, price_identity):
    owner = price_identity(owner_exempt=True)
    collection = client.get(path(owner), headers=headers(owner))
    assert collection.status_code == 200, collection.text
    body = collection.json()
    assert body["schema_version"] == 2
    dependencies = body["dependencies"]
    assert dependencies["generation_available"] is True
    assert dependencies["offer"] == {
        "status": "OWNER_INCLUDED",
        "offer_id": owner["offer_id"],
        "customer_price_cents": 0,
        "currency": "USD",
        "label": "Included for platform administrator",
    }
    assert_costs_private(body)
    created = client.post(path(owner), headers=headers(owner), json=request_data(owner))
    assert created.status_code == 200, created.text
    run = created.json()
    assert run["schema_version"] == 2 and run["status"] == "CREATED"
    assert run["jobs"] == []
    assert_costs_private(run)
    detail = client.get(f"/v1/studio/character-runs/{run['id']}", headers=headers(owner))
    assert detail.status_code == 200 and detail.json() == run
    assert_costs_private(client.get(path(owner), headers=headers(owner)).json())
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["OPERATOR"]) as repo:
        stored = repo.one("character_runs", id=run["id"])
        assert stored["maximum_cost_usd"] == Decimal("4.20")
        assert str(stored["policy_id"]) == owner["offer_id"]
    assert_no_execution(owner)


def test_enrolled_customer_generation_closed_and_plan_unchanged(client, price_identity):
    customer = price_identity(owner_exempt=False)
    collection = client.get(path(customer), headers=headers(customer))
    assert collection.status_code == 200, collection.text
    dependencies = collection.json()["dependencies"]
    assert dependencies["generation_available"] is False
    assert dependencies["offer"]["status"] == "PRICING_NOT_CONFIGURED"
    assert dependencies["offer"]["offer_id"] is None
    assert dependencies["offer"]["customer_price_cents"] is None
    assert_costs_private(collection.json())
    for role in ("OPERATOR", "ADMIN"):
        response = client.post(
            path(customer), headers=headers(customer, role), json=request_data(customer)
        )
        assert response.status_code == 403, response.text
    summary = client.get("/v1/billing/summary", headers=headers(customer))
    assert summary.status_code == 200, summary.text
    plan = summary.json()["plan"]
    assert plan["monthly_price_cents"] == 4900
    assert plan["paid_videos"] == 10 and plan["paid_carousels"] == 10
    assert_no_execution(customer)


def test_runtime_sql_cannot_bypass_customer_generation_offer(price_identity):
    customer = price_identity(owner_exempt=False)
    for function, price in (
        ("start_character_run", Decimal("4.20")),
        ("start_customer_character_run", UUID(customer["offer_id"])),
    ):
        with pytest.raises(DBAPIError) as rejected:
            with transaction(UUID(customer["tenant_id"]), customer["tokens"]["ADMIN"]) as repo:
                repo.connection.execute(
                    text(
                        f"SELECT {function}(:i,:c,:v,'GENERATE',NULL,:price,NULL,:k,:correlation)"
                    ),
                    {
                        "i": UUID(customer["influencer_id"]),
                        "c": UUID(customer["character_config_version_id"]),
                        "v": UUID(customer["visual_config_version_id"]),
                        "price": price,
                        "k": str(uuid4()),
                        "correlation": uuid4(),
                    },
                )
        assert getattr(rejected.value.orig, "sqlstate", None) == "42501"
    with transaction(UUID(customer["tenant_id"]), customer["tokens"]["OPERATOR"]) as repo:
        assert repo.all("character_runs") == []
    assert_no_execution(customer)


def test_same_offer_replay_after_policy_change_keeps_saved_limit_and_id(client, price_identity):
    owner = price_identity(owner_exempt=True)
    request = request_data(owner)
    initial = client.post(path(owner), headers=headers(owner), json=request)
    assert initial.status_code == 200, initial.text
    new_policy = client.post(
        "/v1/studio/character-generation-policy",
        headers=headers(owner, "ADMIN"),
        json=price_policy("5.00"),
    )
    assert new_policy.status_code == 200, new_policy.text
    assert new_policy.json()["id"] != owner["offer_id"]
    replay = client.post(path(owner), headers=headers(owner), json=request)
    assert replay.status_code == 200, replay.text
    assert replay.json()["id"] == initial.json()["id"]
    assert_costs_private(replay.json())
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["OPERATOR"]) as repo:
        runs = repo.all("character_runs")
        assert len(runs) == 1
        assert runs[0]["maximum_cost_usd"] == Decimal("4.20")
        assert str(runs[0]["policy_id"]) == owner["offer_id"]
    assert_no_execution(owner)


@pytest.mark.parametrize("amount", ["4.20", "5.00"])
def test_stale_offer_new_key_rejected_even_if_replacement_price_equal(
    client, price_identity, amount
):
    owner = price_identity(owner_exempt=True)
    new_policy = client.post(
        "/v1/studio/character-generation-policy",
        headers=headers(owner, "ADMIN"),
        json=price_policy(amount),
    )
    assert new_policy.status_code == 200, new_policy.text
    rejected = client.post(path(owner), headers=headers(owner), json=request_data(owner))
    assert rejected.status_code == 409, rejected.text
    with transaction(UUID(owner["tenant_id"]), owner["tokens"]["OPERATOR"]) as repo:
        assert repo.all("character_runs") == []
    assert_no_execution(owner)


def test_cross_tenant_offer_and_candidate_cannot_be_reused(client, price_identity):
    first = price_identity(owner_exempt=True)
    second = price_identity(owner_exempt=True)
    denied = client.post(
        path(second),
        headers=headers(second),
        json=request_data(second, offer_id=first["offer_id"]),
    )
    assert denied.status_code == 409, denied.text
    created = client.post(path(first), headers=headers(first), json=request_data(first))
    assert created.status_code == 200, created.text
    assert (
        client.get(
            f"/v1/studio/character-runs/{created.json()['id']}", headers=headers(second)
        ).status_code
        == 404
    )
    assert_no_execution(first)
    assert_no_execution(second)


def test_import_public_manifest_and_attempt_exclude_provider_economics(client, price_identity):
    customer = price_identity(owner_exempt=False)
    image = io.BytesIO()
    Image.new("RGB", (768, 1376), (48, 80, 128)).save(image, "PNG")
    request = request_data(
        customer, mode="UPLOAD", image_base64=base64.b64encode(image.getvalue()).decode()
    )
    request.pop("offer_id")
    imported = client.post(path(customer), headers=headers(customer), json=request)
    assert imported.status_code == 200, imported.text
    public = imported.json()
    assert public["status"] == "AWAITING_APPROVAL"
    assert public["manifest"]["angle"] == "PORTRAIT"
    assert public["jobs"][0]["status"] == "SUCCEEDED"
    assert_costs_private(public)
    assert_costs_private(client.get(path(customer), headers=headers(customer)).json())
    with transaction(UUID(customer["tenant_id"]), customer["tokens"]["OPERATOR"]) as repo:
        job = repo.one("character_jobs", character_run_id=public["id"])
        assert job["provider"] == "deterministic" and job["actual_cost"] == 0
