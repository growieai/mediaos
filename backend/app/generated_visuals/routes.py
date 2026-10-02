from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.billing import privacy
from app.db.repository import transaction
from app.generated_visuals import service
from app.generated_visuals.schemas import ProfileInput, Review, RunInput

router = APIRouter(prefix="/v1")


@router.get("/media-runs/{media_id}/generated-visuals")
def collection(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.visual_collection(service.collection(repo, media_id))


@router.post("/influencers/{influencer_id}/generated-visual-profiles")
async def profile(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, ProfileInput)
    with transaction(ctx.tenant, ctx.token) as repo:
        privacy.require_platform_operator(repo)
    return await run_in_threadpool(
        service.create_profile, ctx.tenant, ctx.token, influencer_id, data
    )


@router.post("/media-runs/{media_id}/generated-visuals")
async def create(media_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, RunInput)
    return privacy.visual_run(
        await run_in_threadpool(service.create, ctx.tenant, ctx.token, media_id, data)
    )


@router.get("/generated-visual-runs/{run_id}")
def detail(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.visual_run(service.details(repo, run_id))


@router.post("/generated-visual-runs/{run_id}/execute")
def execute(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.visual_run(service.execute(ctx.tenant, ctx.token, run_id))


@router.post("/generated-visual-runs/{run_id}/resume-free")
def resume(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.visual_run(service.execute(ctx.tenant, ctx.token, run_id, free_only=True))


@router.post("/generated-visual-runs/{run_id}/review")
async def review(run_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, Review)
    return privacy.visual_run(
        await run_in_threadpool(service.review, ctx.tenant, ctx.token, run_id, data)
    )


@router.get("/generated-visual-runs/{run_id}/preview/{phase}/{block_id}/{digest}")
def preview(
    run_id: UUID,
    phase: Literal["IMAGE", "VIDEO"],
    block_id: Annotated[str, Path(pattern=r"^[a-z][a-z0-9_]{0,49}$")],
    digest: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    ctx: Annotated[Context, Depends(authenticated)],
):
    with transaction(ctx.tenant, ctx.token) as repo:
        data, mime = service.preview(repo, run_id, block_id, digest, phase)
    return Response(
        data,
        media_type=mime,
        headers={
            "Content-Disposition": "inline",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
