"""Explicit maintenance CLI. It never connects using a browser/customer identity."""

import argparse
import os
from typing import Literal
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, make_url

from app.billing.paddle import PaddleAdapter
from app.config import REPO_ROOT, get_settings


def enroll(
    conn: Connection,
    *,
    tenant_id: UUID,
    owner_principal_id: UUID,
    owner_exempt: bool = False,
    environment: Literal["sandbox", "live"] = "live",
    reason: str,
) -> UUID:
    if not 10 <= len(reason.strip()) <= 1000:
        raise ValueError("A bounded maintenance reason is required")
    principal = conn.execute(
        text(
            "SELECT p.id FROM public.principals p JOIN public.tenant_memberships m ON m.principal_id=p.id "
            "WHERE m.tenant_id=:tenant AND p.id=:owner AND p.active AND 'ADMIN'=ANY(m.roles)"
        ),
        {"tenant": tenant_id, "owner": owner_principal_id},
    ).scalar_one_or_none()
    if principal is None:
        raise ValueError("An active named billing owner with tenant ADMIN membership is required")
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "billing-owner:" + str(owner_principal_id)},
    )
    row = (
        conn.execute(
            text(
                "SELECT id,owner_exempt,environment FROM private.billing_accounts WHERE owner_principal_id=:owner FOR UPDATE"
            ),
            {"owner": owner_principal_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is not None:
        if row["owner_exempt"] != owner_exempt or row["environment"] != environment:
            raise ValueError("Enrollment cannot silently alter an existing exemption")
        account_id = row["id"]
    else:
        account_id = conn.execute(
            text(
                "INSERT INTO private.billing_accounts(owner_principal_id,owner_exempt,exemption_reason,environment) VALUES(:owner,:exempt,:reason,:environment) RETURNING id"
            ),
            {
                "owner": owner_principal_id,
                "exempt": owner_exempt,
                "reason": reason if owner_exempt else None,
                "environment": environment,
            },
        ).scalar_one()
    existing = conn.execute(
        text("SELECT account_id FROM private.billing_tenants WHERE tenant_id=:tenant"),
        {"tenant": tenant_id},
    ).scalar_one_or_none()
    if existing is not None and existing != account_id:
        raise ValueError("Tenant already belongs to another billing account")
    conn.execute(
        text(
            "INSERT INTO private.billing_tenants(tenant_id,account_id) VALUES(:tenant,:account) ON CONFLICT(tenant_id) DO NOTHING"
        ),
        {"tenant": tenant_id, "account": account_id},
    )
    for influencer_id in conn.execute(
        text("SELECT id FROM public.influencers WHERE tenant_id=:tenant ORDER BY created_at,id"),
        {"tenant": tenant_id},
    ).scalars():
        conn.execute(
            text("SELECT private.billing_assign_slot(:tenant,:influencer)"),
            {"tenant": tenant_id, "influencer": influencer_id},
        )
    conn.execute(
        text(
            "INSERT INTO private.billing_audit(account_id,tenant_id,event_type,details) VALUES(:account,:tenant,'ACCOUNT_ENROLLED',jsonb_build_object('reason',CAST(:reason AS text),'owner_exempt',CAST(:exempt AS boolean)))"
        ),
        {"account": account_id, "tenant": tenant_id, "reason": reason, "exempt": owner_exempt},
    )
    return account_id


def reconcile_usage(conn: Connection, usage_id: UUID, *, outcome: str, reason: str) -> None:
    if outcome not in {"SETTLED", "RELEASED"} or not 10 <= len(reason.strip()) <= 1000:
        raise ValueError("Provider reconciliation outcome and evidence reason required")
    account_id = conn.execute(
        text("SELECT account_id FROM private.billing_usage WHERE id=:id"), {"id": usage_id}
    ).scalar_one()
    conn.execute(
        text("SELECT 1 FROM private.billing_accounts WHERE id=:id FOR UPDATE"), {"id": account_id}
    )
    row = (
        conn.execute(
            text("SELECT * FROM private.billing_usage WHERE id=:id FOR UPDATE"), {"id": usage_id}
        )
        .mappings()
        .one()
    )
    if row["status"] != "UNKNOWN_OUTCOME":
        raise ValueError("Only an uncertain usage reservation may be reconciled")
    conn.execute(
        text(
            "UPDATE private.billing_usage SET status=:status,updated_at=clock_timestamp() WHERE id=:id"
        ),
        {"id": usage_id, "status": outcome},
    )
    conn.execute(
        text(
            "INSERT INTO private.billing_audit(account_id,tenant_id,event_type,details) VALUES(:account,:tenant,'USAGE_RECONCILED',jsonb_build_object('usage_id',CAST(:id AS text),'outcome',CAST(:outcome AS text),'reason',CAST(:reason AS text)))"
        ),
        {
            "account": account_id,
            "tenant": row["tenant_id"],
            "id": usage_id,
            "outcome": outcome,
            "reason": reason,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Maintenance-only customer billing administration")
    commands = parser.add_subparsers(dest="command", required=True)
    enrollment = commands.add_parser("enroll")
    enrollment.add_argument("--tenant", type=UUID, required=True)
    enrollment.add_argument("--owner-principal", type=UUID, required=True)
    enrollment.add_argument("--owner-exempt", action="store_true")
    enrollment.add_argument("--reason", required=True)
    enrollment.add_argument("--environment", choices=["sandbox", "live"], default="live")
    binding = commands.add_parser("bind-customer")
    binding.add_argument("--account", type=UUID, required=True)
    binding.add_argument("--customer", required=True)
    binding.add_argument("--environment", choices=["sandbox", "live"], required=True)
    commands.add_parser("configure-provider")
    reconciliation = commands.add_parser("reconcile-usage")
    reconciliation.add_argument("--usage", type=UUID, required=True)
    reconciliation.add_argument("--outcome", choices=["SETTLED", "RELEASED"], required=True)
    reconciliation.add_argument("--reason", required=True)
    review = commands.add_parser("clear-payment-review")
    review.add_argument("--account", type=UUID, required=True)
    review.add_argument("--reason", required=True)
    args = parser.parse_args()
    load_dotenv(REPO_ROOT / ".env")
    url = os.environ["MIGRATION_DATABASE_URL"]
    if make_url(url).username == "mediaos_runtime":
        raise ValueError("Maintenance credentials required")
    database = create_engine(url, hide_parameters=True)
    try:
        with database.begin() as conn:
            if args.command == "enroll":
                account_id = enroll(
                    conn,
                    tenant_id=args.tenant,
                    owner_principal_id=args.owner_principal,
                    owner_exempt=args.owner_exempt,
                    environment=args.environment,
                    reason=args.reason,
                )
                print(f"Billing account enrolled: {account_id}")
            elif args.command == "bind-customer":
                conn.execute(
                    text(
                        "INSERT INTO private.billing_customers(environment,customer_id,account_id) VALUES(:environment,:customer,:account)"
                    ),
                    {
                        "environment": args.environment,
                        "customer": args.customer,
                        "account": args.account,
                    },
                )
                conn.execute(
                    text(
                        "INSERT INTO private.billing_audit(account_id,event_type,details) VALUES(:account,'PROVIDER_CUSTOMER_BOUND',jsonb_build_object('environment',CAST(:environment AS text)))"
                    ),
                    {"account": args.account, "environment": args.environment},
                )
                print("Provider customer bound; no payment was requested.")
            elif args.command == "configure-provider":
                settings = get_settings()
                if (
                    not settings.paddle_webhook_secret
                    or len(settings.paddle_webhook_secret.get_secret_value()) < 20
                ):
                    raise ValueError("PADDLE_WEBHOOK_SECRET must be configured privately")
                adapter = PaddleAdapter(
                    enabled=True,
                    environment=settings.paddle_environment,
                    api_key=settings.paddle_api_key,
                    price_id=settings.paddle_price_id,
                    checkout_origin=settings.auth_public_origin,
                )
                adapter.verify_catalog()
                conn.execute(
                    text(
                        "INSERT INTO private.billing_provider_config(environment,price_id,webhook_secret,enabled) VALUES(:environment,:price,:secret,true) ON CONFLICT(environment) DO UPDATE SET price_id=excluded.price_id,webhook_secret=excluded.webhook_secret,enabled=true,catalog_checked_at=clock_timestamp()"
                    ),
                    {
                        "environment": settings.paddle_environment,
                        "price": settings.paddle_price_id,
                        "secret": settings.paddle_webhook_secret.get_secret_value(),
                    },
                )
                print(
                    "Provider catalog verified with a read-only request and webhook proof configured."
                )
            elif args.command == "clear-payment-review":
                if not 10 <= len(args.reason.strip()) <= 1000:
                    raise ValueError("Documented payment resolution required")
                conn.execute(
                    text(
                        "UPDATE private.billing_accounts SET payment_review_required=false WHERE id=:id"
                    ),
                    {"id": args.account},
                )
                conn.execute(
                    text(
                        "INSERT INTO private.billing_audit(account_id,event_type,details) VALUES(:id,'PAYMENT_REVIEW_CLEARED',jsonb_build_object('reason',CAST(:reason AS text)))"
                    ),
                    {"id": args.account, "reason": args.reason},
                )
                print(
                    "Payment review cleared; subscription status and period checks remain enforced."
                )
            else:
                reconcile_usage(conn, args.usage, outcome=args.outcome, reason=args.reason)
                print("Uncertain usage reconciled; original provider cost records are unchanged.")
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
