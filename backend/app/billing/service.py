import json
from uuid import UUID

from sqlalchemy import text

from app.billing.paddle import BillingUnavailable, PaddleAdapter, UnknownPaymentOutcome
from app.billing.schemas import BillingSummary, CheckoutInput, CheckoutResult
from app.config import get_settings
from app.db.repository import Repository, transaction


def adapter() -> PaddleAdapter:
    settings = get_settings()
    return PaddleAdapter(
        enabled=settings.billing_checkout_enabled,
        environment=settings.paddle_environment,
        api_key=settings.paddle_api_key,
        price_id=settings.paddle_price_id,
        checkout_origin=settings.auth_public_origin,
    )


def summary(repo: Repository) -> BillingSummary:
    data = repo.connection.execute(text("SELECT billing_summary()")).scalar_one()
    settings = get_settings()
    ready = bool(
        settings.billing_checkout_enabled
        and settings.paddle_api_key
        and settings.paddle_price_id
        and settings.paddle_webhook_secret
        and settings.paddle_client_token
    )
    if ready:
        ready = repo.connection.execute(
            text("SELECT billing_checkout_ready(:environment,:price)"),
            {"environment": settings.paddle_environment, "price": settings.paddle_price_id},
        ).scalar_one()
    reason = data.get("reason")
    if reason is None:
        if data["status"] == "OWNER_EXEMPT":
            reason = "Subscription fees are waived; provider budgets and publication approvals still apply."
        elif data["status"] == "UNENROLLED":
            reason = "Internal workspace has not been enrolled in customer billing."
        elif not ready:
            reason = "Checkout awaits Paddle configuration and sandbox acceptance."
    return BillingSummary.model_validate_json(
        json.dumps(
            {
                **data,
                "checkout_ready": ready and data["status"] == "ENROLLED",
                "checkout_client_token": settings.paddle_client_token if ready else None,
                "environment": data.get("environment", settings.paddle_environment),
                "reason": reason,
            }
        )
    )


def checkout(tenant: UUID, token: str, data: CheckoutInput) -> CheckoutResult:
    settings = get_settings()
    if not settings.paddle_client_token or not settings.paddle_webhook_secret:
        raise BillingUnavailable("Checkout requires verified Paddle configuration")
    provider = adapter()
    # Catalog verification is read-only and precedes the durable write reservation.
    provider.verify_catalog()
    with transaction(tenant, token) as repo:
        record = repo.connection.execute(
            text("SELECT billing_begin_checkout(:key,:environment)"),
            {"key": data.idempotency_key, "environment": provider.environment},
        ).scalar_one()
    if record["execute"]:
        transaction_id = url = None
        try:
            if record["price_id"] != provider.price_id:
                raise BillingUnavailable("Configured catalog does not match the verified plan")
            transaction_id, url = provider.create_checkout(
                customer_id=record["customer_id"], checkout_id=record["id"]
            )
            status = "READY"
        except UnknownPaymentOutcome:
            status = "UNKNOWN_OUTCOME"
        except Exception:
            # Failures before the POST are definite; a dispatched POST is always
            # wrapped by the adapter as unknown and cannot be retried implicitly.
            status = "FAILED"
        with transaction(tenant, token) as repo:
            repo.connection.execute(
                text("SELECT billing_finish_checkout(:id,:status,:transaction,:url)"),
                {"id": record["id"], "status": status, "transaction": transaction_id, "url": url},
            )
        record.update(status=status, transaction_id=transaction_id, checkout_url=url)
    return CheckoutResult.model_validate_json(
        json.dumps({key: record[key] for key in ("id", "status", "transaction_id", "checkout_url")})
    )
