from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.billing.paddle import BillingUnavailable, verify_signature
from app.billing.schemas import BillingSummary, CheckoutInput, CheckoutResult
from app.billing.service import checkout, summary
from app.config import get_settings
from app.db.repository import engine, transaction

router = APIRouter(prefix="/v1/billing", tags=["billing"])


@router.get("/summary", response_model=BillingSummary)
def get_summary(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return summary(repo)


@router.post("/checkout", response_model=CheckoutResult)
async def create_checkout(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, CheckoutInput)
    with transaction(ctx.tenant, ctx.token) as repo:
        repo.require("ADMIN")
    try:
        return await run_in_threadpool(checkout, ctx.tenant, ctx.token, data)
    except BillingUnavailable as exc:
        raise HTTPException(503, "Checkout requires verified Paddle configuration") from exc


def _apply_webhook(raw: str, signature: str, environment: str) -> str:
    with engine().begin() as conn:
        return conn.execute(
            text("SELECT billing_apply_paddle(:raw,:signature,:environment)"),
            {"raw": raw, "signature": signature, "environment": environment},
        ).scalar_one()


@router.post("/paddle/webhook")
async def receive_webhook(request: Request):
    settings = get_settings()
    if not settings.billing_checkout_enabled or not settings.paddle_webhook_secret:
        raise HTTPException(503, "Billing webhook is not enabled")
    raw = await request.body()
    signatures = request.headers.getlist("paddle-signature")
    if len(signatures) != 1:
        raise HTTPException(401, "Invalid webhook signature")
    try:
        verify_signature(raw, signatures[0], settings.paddle_webhook_secret.get_secret_value())
        decoded = raw.decode("utf-8")
    except (ValueError, UnicodeError) as exc:
        raise HTTPException(401, "Invalid webhook signature") from exc
    result = await run_in_threadpool(
        _apply_webhook, decoded, signatures[0], settings.paddle_environment
    )
    return {"status": result}
