from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.characters import service
from app.characters.schemas import (
    CharacterCollection,
    CharacterInput,
    CharacterReview,
    CharacterRunView,
    GenerationPolicy,
)
from app.db.repository import transaction

router = APIRouter(prefix="/v1/studio", tags=["character identity"])


@router.get("/influencers/{influencer_id}/character-runs", response_model=CharacterCollection)
def collection(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return service.collection(repo, influencer_id)


@router.post("/influencers/{influencer_id}/character-runs", response_model=CharacterRunView)
async def create(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, CharacterInput)
    return await run_in_threadpool(
        service.create, ctx.tenant, ctx.token, influencer_id, data, request.state.correlation_id
    )


@router.get("/character-runs/{run_id}", response_model=CharacterRunView)
def detail(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return service.detail(repo, run_id)


@router.post("/character-runs/{run_id}/execute", response_model=CharacterRunView)
def execute(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return service.execute(ctx.tenant, ctx.token, run_id)


@router.post("/character-runs/{run_id}/resume-free", response_model=CharacterRunView)
def resume(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return service.execute(ctx.tenant, ctx.token, run_id, free_only=True)


@router.get("/character-runs/{run_id}/portrait")
def portrait(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        content = service.portrait(repo, run_id)
    return Response(content, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})


@router.post("/character-runs/{run_id}/review", response_model=CharacterRunView)
async def review(run_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, CharacterReview)
    return await run_in_threadpool(service.review, ctx.tenant, ctx.token, run_id, data)


@router.get("/character-generation-policy")
def policies(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        repo.require("ADMIN")
        return repo.all("character_generation_policies")


@router.post("/character-generation-policy")
async def policy(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, GenerationPolicy)
    return await run_in_threadpool(service.set_policy, ctx.tenant, ctx.token, data)
