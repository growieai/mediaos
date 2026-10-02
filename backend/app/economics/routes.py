"""Internal contribution calculator. It changes no price, entitlement or spend policy."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from app.api.routes import Context, authenticated, body_as
from app.billing.privacy import require_platform_operator
from app.db.repository import transaction
from app.economics.schemas import EconomicsResult, EconomicsScenario
from app.economics.service import calculate_scenario, default_scenario
from app.economics.telemetry import CostObservation, money_text

router = APIRouter(prefix="/v1/billing/unit-economics")


@router.get("", response_model=EconomicsResult)
def reference(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        require_platform_operator(repo)
    return calculate_scenario(default_scenario())


@router.post("", response_model=EconomicsResult)
async def scenario(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        require_platform_operator(repo)
    data = await body_as(request, EconomicsScenario)
    return calculate_scenario(data)


@router.get("/observations", response_model=CostObservation)
def observations(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        require_platform_operator(repo)
        return observation_snapshot(repo, ctx.tenant)


def observation_snapshot(repo, tenant):
    """Internal tenant-scoped accounting, separately guarded by the HTTP boundary."""
    now = datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    snapshot = (
        repo.connection.execute(
            text(
                """
WITH attempts AS (
 SELECT skill_run_id,expected_max_cost,'MEDIA' AS kind FROM media_jobs
 WHERE tenant_id=:t AND started_at>=:start
 UNION ALL SELECT skill_run_id,expected_max_cost,'MEDIA' FROM generated_visual_jobs
 WHERE tenant_id=:t AND started_at>=:start
 UNION ALL SELECT skill_run_id,expected_max_cost,'TEXT' FROM text_ai_attempts
 WHERE tenant_id=:t AND started_at>=:start
 UNION ALL SELECT skill_run_id,expected_max_cost,'TEXT' FROM video_model_attempts
 WHERE tenant_id=:t AND started_at>=:start
 UNION ALL SELECT id,expected_max_cost,'MEDIA' FROM character_jobs
 WHERE tenant_id=:t AND started_at>=:start
), paid_attempts AS (
 SELECT DISTINCT skill_run_id FROM attempts WHERE expected_max_cost>0
), period_events AS (
 SELECT c.skill_run_id,c.provider,c.cost FROM cost_events c WHERE c.tenant_id=:t AND
 (c.created_at>=:start OR EXISTS(SELECT 1 FROM paid_attempts a WHERE a.skill_run_id=c.skill_run_id))
 UNION ALL SELECT id,provider,actual_cost FROM character_jobs WHERE tenant_id=:t AND started_at>=:start
), providers AS (
 SELECT provider,count(*) AS events,count(*) FILTER(WHERE cost IS NULL) AS unknown_events,
 coalesce(sum(cost),0) AS known_usd FROM period_events GROUP BY provider
)
SELECT
 (SELECT coalesce(sum(cost),0) FROM period_events) AS known_usd,
 (SELECT count(*) FROM period_events WHERE cost IS NULL) AS unknown_events,
 (SELECT count(*) FROM paid_attempts a WHERE NOT EXISTS
 (SELECT 1 FROM period_events c WHERE c.skill_run_id=a.skill_run_id)) AS unaccounted,
 (SELECT coalesce(sum(expected_max_cost),0) FROM attempts WHERE kind='MEDIA') AS media_reserved,
 (SELECT coalesce(sum(expected_max_cost),0) FROM attempts WHERE kind='TEXT') AS text_reserved,
 (SELECT coalesce(sum(expected_max_cost),0) FROM attempts) AS combined_reserved,
 (SELECT coalesce(jsonb_agg(jsonb_build_object('provider',provider,'events',events,
 'unknown_events',unknown_events,'known_usd',known_usd::text) ORDER BY provider),'[]'::jsonb)
 FROM providers) AS providers
"""
            ),
            {"t": tenant, "start": start},
        )
        .mappings()
        .one()
    )
    # Reservations include failed/uncertain attempts. Known spend must never
    # be presented as the full cost if a provider has not supplied a charge.
    # One statement supplies one MVCC snapshot. Include events linked to
    # current-period paid attempts even when transaction timestamps precede
    # the month boundary, so missing/unknown charges cannot disappear.
    unaccounted = snapshot["unaccounted"]
    unknown = snapshot["unknown_events"]
    known = money_text(snapshot["known_usd"])
    return {
        "schema_version": 1,
        "tenant_id": tenant,
        "period_start": start,
        "observed_at": now,
        "known_actual_usd": known,
        "total_actual_usd": None if unknown or unaccounted else known,
        "unknown_cost_events": unknown,
        "unaccounted_paid_attempts": unaccounted,
        "media_reserved_usd": money_text(snapshot["media_reserved"]),
        "text_reserved_usd": money_text(snapshot["text_reserved"]),
        "combined_reserved_usd": money_text(snapshot["combined_reserved"]),
        "providers": [
            {
                "provider": row["provider"],
                "events": row["events"],
                "unknown_events": row["unknown_events"],
                "known_actual_usd": money_text(Decimal(row["known_usd"])),
            }
            for row in snapshot["providers"]
        ],
        "notice": "UTC calendar-month operating telemetry; not a provider invoice, billing-period entitlement or aggregate spending authorization.",
    }
