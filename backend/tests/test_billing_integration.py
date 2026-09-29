"""Disposable PostgreSQL billing contracts, never real Paddle payments."""

import hashlib
import hmac
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4, uuid5

import pytest
import test_media_integration as media_helpers
from conftest import artifact_data, create, headers, revise
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_community_unit import character_config
from test_media_integration import (
    budget,
    finish,
    profile,
    start,
    synthetic_result,
)
from test_media_integration import reserve as reserve_media
from test_studio_integration import studio_payload
from test_visual_workflow import approve_content

from app.billing import service as billing_service
from app.billing.admin import enroll, reconcile_usage
from app.billing.paddle import UnknownPaymentOutcome
from app.billing.schemas import CheckoutInput
from app.config import get_settings
from app.db.repository import engine, transaction
from app.seed import seed

SECRET = "whsec_disposable_test_only_never_a_real_secret"
PRICE = "pri_" + "a" * 26
media_identities = media_helpers.media_identities


@pytest.fixture
def billing_customer(database):
    slug = "billing-test-" + str(uuid4())
    tokens = {role: secrets.token_urlsafe(32) for role in ("OPERATOR", "APPROVER", "ADMIN")}
    ids = seed(database, slug, "Customer", "Creator", "Mission", character_config(), tokens)
    owner = uuid5(UUID(ids["tenant_id"]), "ADMIN")
    with database.begin() as conn:
        account = enroll(
            conn,
            tenant_id=UUID(ids["tenant_id"]),
            owner_principal_id=owner,
            environment="sandbox",
            reason="Disposable test enrollment",
        )
    return {**ids, "tokens": tokens, "account_id": account, "owner": owner}


def reserve(database, identity, operation=None, kind="CAROUSEL"):
    with database.begin() as conn:
        return conn.execute(
            text("SELECT private.billing_reserve(:tenant,:influencer,:kind,:operation)"),
            {
                "tenant": identity["tenant_id"],
                "influencer": identity["influencer_id"],
                "kind": kind,
                "operation": operation or uuid4(),
            },
        ).scalar_one()


def configure_provider(database, identity):
    customer_id = "ctm_" + uuid4().hex[:26]
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO private.billing_provider_config(environment,price_id,webhook_secret,enabled) VALUES('sandbox',:price,:secret,true) ON CONFLICT(environment) DO UPDATE SET webhook_secret=excluded.webhook_secret,enabled=true,catalog_checked_at=clock_timestamp()"
            ),
            {"price": PRICE, "secret": SECRET},
        )
        conn.execute(
            text(
                "INSERT INTO private.billing_customers(environment,customer_id,account_id) VALUES('sandbox',:customer,:account)"
            ),
            {"customer": customer_id, "account": identity["account_id"]},
        )
    return customer_id


def provider_event(customer, **changes):
    now = datetime.now(UTC)
    data = {
        "id": "sub_" + uuid4().hex[:26],
        "customer_id": customer,
        "status": "active",
        "items": [
            {
                "price": {
                    "id": PRICE,
                    "unit_price": {"amount": "4900", "currency_code": "USD"},
                    "billing_cycle": {"interval": "month", "frequency": 1},
                },
                "quantity": 1,
            }
        ],
        "current_billing_period": {
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(days=29)).isoformat(),
        },
    } | changes
    return {
        "event_id": "evt_" + uuid4().hex[:26],
        "notification_id": "ntf_" + uuid4().hex[:26],
        "event_type": "subscription.updated",
        "occurred_at": now.isoformat(),
        "data": data,
    }


def apply(event, *, secret=SECRET, timestamp=None, environment="sandbox"):
    stamp = int(time.time()) if timestamp is None else timestamp
    raw = json.dumps(event)
    signature = (
        f"ts={stamp};h1="
        + hmac.new(secret.encode(), f"{stamp}:{raw}".encode(), hashlib.sha256).hexdigest()
    )
    with engine().begin() as conn:
        return conn.execute(
            text("SELECT billing_apply_paddle(:body,:signature,:environment)"),
            {"body": raw, "signature": signature, "environment": environment},
        ).scalar_one()


def summary(identity):
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        return repo.connection.execute(text("SELECT billing_summary()")).scalar_one()


def test_enrolled_admin_not_owner_exempt_and_private_data_hidden(database, billing_customer):
    saved = summary(billing_customer)
    assert saved["status"] == "ENROLLED"
    assert saved["influencers"][0]["plan"] == "FREE"
    for statement in (
        "SELECT * FROM private.billing_accounts",
        "UPDATE private.billing_accounts SET owner_exempt=true",
        "SELECT private.billing_reserve(NULL,NULL,'VIDEO',gen_random_uuid())",
    ):
        with (
            pytest.raises(DBAPIError),
            transaction(
                UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
            ) as repo,
        ):
            repo.connection.execute(text(statement))


def test_unenrolled_is_explicit_not_owner_exemption(identities):
    assert summary(identities[0])["status"] == "UNENROLLED"


def test_tenant_cannot_see_other_account(client, billing_customer, identities):
    response = client.get("/v1/billing/summary", headers=headers(billing_customer))
    assert response.status_code == 200
    assert response.json()["plan"]["monthly_price_cents"] == 4900
    assert response.json()["checkout_ready"] is False
    assert (
        client.get(
            "/v1/billing/summary",
            headers=headers(billing_customer) | {"X-Tenant-ID": identities[0]["tenant_id"]},
        ).status_code
        == 401
    )
    assert client.get("/v1/billing/summary").status_code == 401


def test_no_second_free_slot_even_with_admin(client, billing_customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "enable_external_creators", True)
    response = client.post(
        "/v1/studio/influencers", headers=headers(billing_customer, "ADMIN"), json=studio_payload()
    )
    assert response.status_code == 409
    assert len(summary(billing_customer)["influencers"]) == 1


def test_free_slot_serializes_across_two_tenants(database, billing_customer):
    # A second workspace shares the verified account rather than a second free benefit.
    tenant2 = uuid4()
    with database.begin() as conn:
        conn.execute(
            text("INSERT INTO tenants(id,slug,name) VALUES(:id,:slug,'Second workspace')"),
            {"id": tenant2, "slug": str(tenant2)},
        )
        conn.execute(
            text(
                "INSERT INTO private.billing_tenants(tenant_id,account_id) VALUES(:tenant,:account)"
            ),
            {"tenant": tenant2, "account": billing_customer["account_id"]},
        )
    with pytest.raises(DBAPIError), database.begin() as conn:
        iid = uuid4()
        conn.execute(
            text(
                "INSERT INTO influencers(id,tenant_id,slug,name) VALUES(:id,:tenant,:slug,'No second free slot')"
            ),
            {"id": iid, "tenant": tenant2, "slug": str(iid)},
        )


def test_last_carousel_concurrency_and_idempotent_replay(database, billing_customer):
    operation = uuid4()
    first = reserve(database, billing_customer, operation)
    assert reserve(database, billing_customer, operation) == first
    reserve(database, billing_customer)

    def contender(_):
        try:
            return str(reserve(database, billing_customer))
        except DBAPIError:
            return None

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(contender, range(6)))
    assert sum(item is not None for item in results) == 1
    assert summary(billing_customer)["influencers"][0]["carousel_used"] == 3


def test_unknown_trial_stays_held_until_maintenance_reconciles(database, billing_customer):
    operation = uuid4()
    uid = reserve(database, billing_customer, operation, "VIDEO")
    with database.begin() as conn:
        conn.execute(
            text("SELECT private.billing_finish(:tenant,'VIDEO',:operation,'UNKNOWN_OUTCOME')"),
            {"tenant": billing_customer["tenant_id"], "operation": operation},
        )
    with pytest.raises(DBAPIError):
        reserve(database, billing_customer, kind="VIDEO")
    with database.begin() as conn:
        reconcile_usage(
            conn, uid, outcome="RELEASED", reason="Provider lookup proved no output was generated"
        )
    reserve(database, billing_customer, kind="VIDEO")
    with pytest.raises(DBAPIError):
        reserve(database, billing_customer, operation, "VIDEO")


def test_free_video_trial_not_renewed_at_month_boundary(database, billing_customer):
    uid = reserve(database, billing_customer, kind="VIDEO")
    with database.begin() as conn:
        conn.execute(
            text(
                "UPDATE private.billing_usage SET period_start=period_start-interval '1 month',period_end=period_end-interval '1 month',status='SETTLED' WHERE id=:id"
            ),
            {"id": uid},
        )
    with pytest.raises(DBAPIError):
        reserve(database, billing_customer, kind="VIDEO")


def test_workflow_hook_settles_once_and_blocks_raw_api_bypass(client, database, billing_customer):
    run = create(client, billing_customer)
    assert run["state"] == "AWAITING_APPROVAL"
    assert summary(billing_customer)["influencers"][0]["carousel_used"] == 1
    assert (
        client.post(
            f"/v1/workflow-runs/{run['id']}/execute", headers=headers(billing_customer)
        ).status_code
        == 200
    )
    reserve(database, billing_customer)
    reserve(database, billing_customer)
    next_run = create(client, billing_customer, execute=False)
    response = client.post(
        f"/v1/workflow-runs/{next_run['id']}/execute", headers=headers(billing_customer)
    )
    assert response.status_code == 409
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT status FROM private.billing_usage WHERE operation_id=:run"),
                {"run": run["id"]},
            ).scalar_one()
            == "SETTLED"
        )


def test_blocked_workflow_releases_usage(client, database, billing_customer):
    run = create(client, billing_customer, verify=False)
    assert run["state"] == "BLOCKED"
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT status FROM private.billing_usage WHERE operation_id=:run"),
                {"run": run["id"]},
            ).scalar_one()
            == "RELEASED"
        )


def test_customer_admin_cannot_raise_provider_budgets(client, billing_customer):
    from test_text_ai_integration import policy

    response = client.post(
        "/v1/text-ai-policy", headers=headers(billing_customer, "ADMIN"), json=policy()
    )
    assert response.status_code == 403


def test_blocked_enrolled_draft_can_be_repaired_with_fresh_qa(
    client, database, billing_customer, monkeypatch
):
    from app.skills import creator

    original = creator.create_carousel

    def missing_disclosure(*args, **kwargs):
        return original(*args, **kwargs).model_copy(update={"disclosure": ""})

    with monkeypatch.context() as patch:
        patch.setattr(creator, "create_carousel", missing_disclosure)
        blocked = create(client, billing_customer)
    assert blocked["state"] == "BLOCKED"
    assert summary(billing_customer)["influencers"][0]["carousel_used"] == 0
    payload = artifact_data(client, billing_customer, blocked)["content_asset_versions"][-1][
        "payload"
    ]
    payload["disclosure"] = character_config().disclosure
    repaired = revise(client, billing_customer, blocked, payload)
    assert repaired["state"] == "AWAITING_APPROVAL"
    assert summary(billing_customer)["influencers"][0]["carousel_used"] == 1


@pytest.mark.parametrize("kind", ["tampered", "stale", "future", "wrong_environment"])
def test_database_independently_verifies_paddle_proof(database, billing_customer, kind):
    customer = configure_provider(database, billing_customer)
    kwargs = (
        {"secret": SECRET + "wrong"}
        if kind == "tampered"
        else {"timestamp": int(time.time()) - 30}
        if kind == "stale"
        else {"timestamp": int(time.time()) + 30}
        if kind == "future"
        else {"environment": "live"}
    )
    with pytest.raises(DBAPIError):
        apply(provider_event(customer), **kwargs)


def test_signed_subscription_replay_stale_cancellation(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    assert apply(event) == "DUPLICATE"
    old = provider_event(customer, id=event["data"]["id"], status="past_due")
    old["occurred_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    assert apply(old) == "STALE"
    canceled = provider_event(
        customer, id=event["data"]["id"], status="canceled", current_billing_period=None
    )
    assert apply(canceled) == "APPLIED"
    assert apply(provider_event(customer, id=event["data"]["id"])) == "CONFLICT"
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT status FROM private.billing_subscriptions WHERE id=:id"),
                {"id": event["data"]["id"]},
            ).scalar_one()
            == "canceled"
        )


def test_equal_timestamp_conflict_fails_closed(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    conflict = provider_event(customer, id=event["data"]["id"], status="past_due")
    conflict["occurred_at"] = event["occurred_at"]
    assert apply(conflict) == "CONFLICT"


def test_custom_data_does_not_bind_unknown_customer(database, billing_customer):
    configure_provider(database, billing_customer)
    event = provider_event(
        "ctm_" + "z" * 26,
        custom_data={
            "account_id": str(billing_customer["account_id"]),
            "tenant_id": billing_customer["tenant_id"],
        },
    )
    assert apply(event) == "IGNORED"
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM private.billing_subscriptions WHERE account_id=:id"),
                {"id": billing_customer["account_id"]},
            ).scalar_one()
            == 0
        )


def test_signed_wrong_price_cannot_grant_entitlement(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    event["data"]["items"][0]["price"]["unit_price"]["amount"] = "1"
    with pytest.raises(DBAPIError):
        apply(event)


def test_paid_slot_concurrency_and_quota(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"

    def creator(_):
        iid = uuid4()
        try:
            with database.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO influencers(id,tenant_id,slug,name) VALUES(:id,:tenant,:slug,'Paid creator')"
                    ),
                    {"id": iid, "tenant": billing_customer["tenant_id"], "slug": str(iid)},
                )
            return iid
        except DBAPIError:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = [item for item in pool.map(creator, range(4)) if item is not None]
    assert len(ids) == 1
    paid = billing_customer | {"influencer_id": ids[0]}
    for _ in range(10):
        reserve(database, paid, kind="VIDEO")
    with pytest.raises(DBAPIError):
        reserve(database, paid, kind="VIDEO")
    with database.begin() as conn:
        assert (
            conn.execute(
                text(
                    "SELECT DISTINCT duration_limit FROM private.billing_usage WHERE influencer_id=:id"
                ),
                {"id": ids[0]},
            ).scalar_one()
            == 30
        )


def test_checkout_cannot_be_started_by_other_admin_or_operator(database, billing_customer):
    configure_provider(database, billing_customer)
    with (
        pytest.raises(DBAPIError),
        transaction(
            UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["OPERATOR"]
        ) as repo,
    ):
        repo.connection.execute(text("SELECT billing_begin_checkout('one','sandbox')"))
    with transaction(
        UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
    ) as repo:
        first = repo.connection.execute(
            text("SELECT billing_begin_checkout('one','sandbox')")
        ).scalar_one()
    with transaction(
        UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
    ) as repo:
        replay = repo.connection.execute(
            text("SELECT billing_begin_checkout('one','sandbox')")
        ).scalar_one()
        assert replay["id"] == first["id"] and replay["execute"] is False
    with transaction(
        UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
    ) as repo:
        resumed = repo.connection.execute(
            text("SELECT billing_begin_checkout('different-key','sandbox')")
        ).scalar_one()
        assert resumed["id"] == first["id"] and resumed["execute"] is False


def test_verified_subscription_completes_checkout_allows_next_purchase(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    with transaction(
        UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
    ) as repo:
        pending = repo.connection.execute(
            text("SELECT billing_begin_checkout('first','sandbox')")
        ).scalar_one()
        repo.connection.execute(
            text("SELECT billing_finish_checkout(:id,'READY',:tx,:url)"),
            {
                "id": pending["id"],
                "tx": "txn_" + "c" * 26,
                "url": "https://example.test/?_ptxn=txn_" + "c" * 26,
            },
        )
    assert (
        apply(provider_event(customer, custom_data={"mediaos_checkout_id": pending["id"]}))
        == "APPLIED"
    )
    with transaction(
        UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
    ) as repo:
        replay = repo.connection.execute(
            text("SELECT billing_begin_checkout('first','sandbox')")
        ).scalar_one()
        assert replay["status"] == "COMPLETED" and replay["execute"] is False
        assert (
            repo.connection.execute(
                text("SELECT billing_begin_checkout('second','sandbox')")
            ).scalar_one()["execute"]
            is True
        )


@pytest.mark.parametrize("action", ["refund", "chargeback", "chargeback_warning"])
def test_signed_payment_dispute_holds_future_paid_generations(database, billing_customer, action):
    customer = configure_provider(database, billing_customer)
    initial = provider_event(customer)
    assert apply(initial) == "APPLIED"
    adjustment = provider_event(
        customer,
        id="adj_" + uuid4().hex[:26],
        subscription_id=initial["data"]["id"],
        status="approved",
        action=action,
    )
    adjustment["event_type"] = "adjustment.created"
    assert apply(adjustment) == "CONFLICT"
    updated = provider_event(customer, id=initial["data"]["id"])
    assert apply(updated) == "APPLIED"
    with database.begin() as conn:
        assert conn.execute(
            text("SELECT payment_review_required FROM private.billing_accounts WHERE id=:id"),
            {"id": billing_customer["account_id"]},
        ).scalar_one()
    with (
        pytest.raises(DBAPIError),
        transaction(
            UUID(billing_customer["tenant_id"]), billing_customer["tokens"]["ADMIN"]
        ) as repo,
    ):
        repo.connection.execute(text("SELECT billing_begin_checkout('after-refund','sandbox')"))


def test_measured_video_cap_rechecked_before_avatar(client, database, media_identities):
    identity = media_identities[0]
    workflow = approve_content(client, identity, create(client, identity))["workflow"]
    profile_id = profile(identity)
    budget(identity)
    with database.begin() as conn:
        enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=uuid5(UUID(identity["tenant_id"]), "ADMIN"),
            reason="Disposable test enrollment",
        )
    run_id = start(identity, workflow, profile_id)
    job_id = reserve_media(identity, run_id, "SPEECH")
    finish(
        identity, job_id, synthetic_result(identity, run_id, "SPEECH") | {"duration_seconds": 16.0}
    )
    for stage in ("IMAGE_UPLOAD", "AUDIO_UPLOAD"):
        job_id = reserve_media(identity, run_id, stage)
        finish(identity, job_id, synthetic_result(identity, run_id, stage))
    with pytest.raises(DBAPIError, match="duration exceeds"):
        reserve_media(identity, run_id, "AVATAR_SUBMIT")
    assert summary(identity)["influencers"][0]["video_used"] == 1


def test_maintenance_owner_exemption_does_not_waive_content_qa(client, database, media_identities):
    identity = media_identities[0]
    with database.begin() as conn:
        enroll(
            conn,
            tenant_id=UUID(identity["tenant_id"]),
            owner_principal_id=uuid5(UUID(identity["tenant_id"]), "ADMIN"),
            owner_exempt=True,
            reason="Explicit platform owner test exemption",
        )
    assert summary(identity)["status"] == "OWNER_EXEMPT"
    for _ in range(12):
        reserve(database, identity)
    run = create(client, identity, verify=False)
    assert run["state"] == "BLOCKED"


def test_account_environment_immutable_and_live_customer_binding_rejected(
    database, billing_customer
):
    with pytest.raises(DBAPIError), database.begin() as conn:
        conn.execute(
            text("UPDATE private.billing_accounts SET environment='live' WHERE id=:id"),
            {"id": billing_customer["account_id"]},
        )
    with pytest.raises(DBAPIError), database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO private.billing_customers(environment,customer_id,account_id) VALUES('live',:customer,:account)"
            ),
            {"customer": "ctm_" + uuid4().hex[:26], "account": billing_customer["account_id"]},
        )


def test_sandbox_entitlements_cannot_enable_live_provider_skill(client, database, billing_customer):
    run = create(client, billing_customer)
    with pytest.raises(DBAPIError, match="Sandbox billing"), database.begin() as conn:
        conn.execute(
            text(
                "UPDATE public.skill_runs SET provider='openai' WHERE tenant_id=:tenant AND workflow_run_id=:run"
            ),
            {"tenant": billing_customer["tenant_id"], "run": run["id"]},
        )


def test_paid_cancellation_rechecks_reserved_generation(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    iid = uuid4()
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO influencers(id,tenant_id,slug,name) VALUES(:id,:tenant,:slug,'Paid creator')"
            ),
            {"id": iid, "tenant": billing_customer["tenant_id"], "slug": str(iid)},
        )
    paid = billing_customer | {"influencer_id": iid}
    operation = uuid4()
    reserve(database, paid, operation)
    assert apply(provider_event(customer, id=event["data"]["id"], status="past_due")) == "APPLIED"
    with pytest.raises(DBAPIError):
        reserve(database, paid, operation)


def test_event_id_reuse_with_different_payload_is_rejected(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    event["data"]["status"] = "past_due"
    with pytest.raises(DBAPIError):
        apply(event)


def test_same_provider_event_new_notification_is_idempotent(database, billing_customer):
    customer = configure_provider(database, billing_customer)
    event = provider_event(customer)
    assert apply(event) == "APPLIED"
    event["notification_id"] = "ntf_" + uuid4().hex[:26]
    assert apply(event) == "DUPLICATE"
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM private.billing_events WHERE event_id=:id"),
                {"id": event["event_id"]},
            ).scalar_one()
            == 1
        )


def test_concurrent_first_free_slot_across_workspaces(database):
    owner = uuid4()
    tenants = [uuid4(), uuid4()]
    with database.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO principals(id,name,token_hash) VALUES(:id,'Disposable billing owner',:hash)"
            ),
            {"id": owner, "hash": hashlib.sha256(secrets.token_bytes(32)).hexdigest()},
        )
        for tenant in tenants:
            conn.execute(
                text("INSERT INTO tenants(id,slug,name) VALUES(:id,:slug,'Disposable workspace')"),
                {"id": tenant, "slug": str(tenant)},
            )
            conn.execute(
                text(
                    "INSERT INTO tenant_memberships(tenant_id,principal_id,roles) VALUES(:tenant,:owner,ARRAY['ADMIN'])"
                ),
                {"tenant": tenant, "owner": owner},
            )
            enroll(
                conn,
                tenant_id=tenant,
                owner_principal_id=owner,
                reason="Same verified account across workspaces",
            )

    def contender(tenant):
        try:
            with database.begin() as conn:
                iid = uuid4()
                conn.execute(
                    text(
                        "INSERT INTO influencers(id,tenant_id,slug,name) VALUES(:id,:tenant,:slug,'First creator')"
                    ),
                    {"id": iid, "tenant": tenant, "slug": str(iid)},
                )
            return True
        except DBAPIError:
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(contender, tenants)) == 1


@pytest.mark.parametrize("outcome", ["READY", "PENDING", "UNKNOWN_OUTCOME"])
def test_reloaded_checkout_key_resumes_exact_attempt_without_provider_post(
    database, billing_customer, monkeypatch, outcome
):
    from pydantic import SecretStr

    customer = configure_provider(database, billing_customer)
    calls = []

    class Provider:
        environment = "sandbox"
        price_id = PRICE

        def verify_catalog(self):
            return None

        def create_checkout(self, *, customer_id, checkout_id):
            assert customer_id == customer
            calls.append(checkout_id)
            if outcome == "UNKNOWN_OUTCOME":
                raise UnknownPaymentOutcome("Simulated interrupted provider response")
            txn = "txn_" + "c" * 26
            return txn, "https://media.example.test/?_ptxn=" + txn

    monkeypatch.setattr(billing_service, "adapter", Provider)
    monkeypatch.setattr(get_settings(), "paddle_client_token", "test_" + "a" * 27)
    monkeypatch.setattr(get_settings(), "paddle_webhook_secret", SecretStr(SECRET))
    tenant = UUID(billing_customer["tenant_id"])
    token = billing_customer["tokens"]["ADMIN"]
    if outcome == "PENDING":
        with transaction(tenant, token) as repo:
            first = repo.connection.execute(
                text("SELECT billing_begin_checkout('before-reload','sandbox')")
            ).scalar_one()
        checkout_id = first["id"]
    else:
        initial = billing_service.checkout(
            tenant, token, CheckoutInput(idempotency_key="before-reload")
        )
        assert initial.status == outcome
        checkout_id = str(initial.id)
    resumed = billing_service.checkout(
        tenant, token, CheckoutInput(idempotency_key="new-key-after-reload")
    )
    assert resumed.status == outcome and str(resumed.id) == checkout_id
    assert len(calls) == (0 if outcome == "PENDING" else 1)
    with database.begin() as conn:
        assert (
            conn.execute(
                text("SELECT count(*) FROM private.billing_checkouts WHERE account_id=:account"),
                {"account": billing_customer["account_id"]},
            ).scalar_one()
            == 1
        )
