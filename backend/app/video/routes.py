from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.billing import privacy
from app.db.repository import transaction
from app.video import service
from app.video.schemas import CustomerPlanRequest, PlanDecision, PrepareMedia

router = APIRouter(prefix="/v1")


@router.get("/workflow-runs/{workflow_id}/video-plans")
def plans(workflow_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.video_collection(service.collection(repo, workflow_id))


@router.post("/workflow-runs/{workflow_id}/video-plans")
async def create(
    workflow_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, CustomerPlanRequest)
    return privacy.video_plan(
        await run_in_threadpool(
            service.create_for_customer, ctx.tenant, ctx.token, workflow_id, data
        )
    )


@router.post("/video-plans/{plan_id}/execute")
def execute(plan_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.video_plan(service.execute(ctx.tenant, ctx.token, plan_id))


@router.post("/video-plans/{plan_id}/review")
async def review(plan_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, PlanDecision)
    return privacy.video_plan(
        await run_in_threadpool(service.review, ctx.tenant, ctx.token, plan_id, data)
    )


@router.post("/video-plans/{plan_id}/media-runs")
async def prepare(plan_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, PrepareMedia)
    return privacy.media_run(
        await run_in_threadpool(service.prepare, ctx.tenant, ctx.token, plan_id, data)
    )


@router.get("/video-plans/{plan_id}/estimates/{profile_id}")
def estimate(plan_id: UUID, profile_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.video_estimate(
            service.estimate(repo, plan_id=plan_id, profile_id=profile_id)
        )


@router.get("/media-runs/{media_id}/estimate")
def media_estimate(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.video_estimate(service.estimate(repo, media_id=media_id))
