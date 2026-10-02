from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.billing import privacy
from app.db.repository import transaction
from app.media import service
from app.media.schemas import MediaDecision, MediaInput, ProfileInput, SpendPolicy
from app.voices.service import label_profiles

router = APIRouter(prefix="/v1")


@router.get("/media-dependencies")
def dependencies(ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.media_dependencies(service.dependencies())


@router.get("/influencers/{influencer_id}/media-profiles")
def profiles(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        repo.one("influencers", id=influencer_id)
        return privacy.profiles(
            label_profiles(repo, repo.all("media_profiles", influencer_id=influencer_id))
        )


@router.post("/influencers/{influencer_id}/media-profiles")
async def create_profile(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, ProfileInput)
    with transaction(ctx.tenant, ctx.token) as repo:
        privacy.require_platform_operator(repo)
    return await run_in_threadpool(
        service.create_profile, ctx.tenant, ctx.token, influencer_id, data
    )


@router.get("/media-spend-policy")
def policies(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        privacy.require_platform_operator(repo)
        return repo.all("media_spend_policies")


@router.post("/media-spend-policy")
async def set_policy(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, SpendPolicy)
    with transaction(ctx.tenant, ctx.token) as repo:
        privacy.require_platform_operator(repo)
    return await run_in_threadpool(service.spend_policy, ctx.tenant, ctx.token, data)


@router.get("/workflow-runs/{workflow_id}/media-runs")
def workflow_media(workflow_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.media_collection(service.workflow_media(repo, workflow_id))


@router.post("/workflow-runs/{workflow_id}/media-runs")
async def create(
    workflow_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, MediaInput)
    return privacy.media_run(
        await run_in_threadpool(service.create, ctx.tenant, ctx.token, workflow_id, data)
    )


@router.get("/media-runs/{media_id}")
def detail(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.media_run(service.details(repo, media_id))


@router.post("/media-runs/{media_id}/execute")
def execute(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.media_run(service.execute(ctx.tenant, ctx.token, media_id))


@router.post("/media-runs/{media_id}/audition")
def audition(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.media_run(service.execute(ctx.tenant, ctx.token, media_id, speech_only=True))


@router.post("/media-runs/{media_id}/resume-free")
def resume_free(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.media_run(service.execute(ctx.tenant, ctx.token, media_id, free_only=True))


@router.post("/media-runs/{media_id}/check-layout")
def check_layout(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.media_run(service.execute(ctx.tenant, ctx.token, media_id, preflight_only=True))


@router.get("/media-runs/{media_id}/audio/{audio_hash}")
def audio(
    media_id: UUID,
    audio_hash: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    ctx: Annotated[Context, Depends(authenticated)],
):
    with transaction(ctx.tenant, ctx.token) as repo:
        content = service.audio(repo, media_id, audio_hash)
    return Response(
        content,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": 'inline; filename="voice-preview.mp3"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/media-runs/{media_id}/review")
async def review(media_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, MediaDecision)
    return privacy.media_run(
        await run_in_threadpool(service.review, ctx.tenant, ctx.token, media_id, data)
    )


@router.get("/media-runs/{media_id}/video")
def video(media_id: UUID, ctx: Annotated[Context, Depends(authenticated)], export: bool = False):
    with transaction(ctx.tenant, ctx.token) as repo:
        content = service.video(repo, media_id, export)
    return Response(
        content,
        media_type="video/mp4",
        headers={
            "Content-Disposition": f'{"attachment" if export else "inline"}; filename="video.mp4"',
            "X-Content-Type-Options": "nosniff",
        },
    )
