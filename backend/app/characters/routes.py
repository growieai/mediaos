from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.billing.privacy import require_platform_operator
from app.characters import service
from app.characters.schemas import (
    CharacterReconciliation,
    CharacterReplacementInput,
    CharacterReview,
    CustomerCharacterCollection,
    CustomerCharacterInput,
    CustomerCharacterRun,
    GenerationPolicy,
)
from app.db.repository import transaction

router = APIRouter(prefix="/v1/studio", tags=["character identity"])


@router.get(
    "/influencers/{influencer_id}/character-runs", response_model=CustomerCharacterCollection
)
def collection(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return service.customer_collection(repo, influencer_id)


@router.post("/influencers/{influencer_id}/character-runs", response_model=CustomerCharacterRun)
async def create(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, CustomerCharacterInput)
    return await run_in_threadpool(
        service.customer_create,
        ctx.tenant,
        ctx.token,
        influencer_id,
        data,
        request.state.correlation_id,
    )


@router.get("/character-runs/{run_id}", response_model=CustomerCharacterRun)
def detail(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return service.customer_run(service.detail(repo, run_id))


@router.post("/character-runs/{run_id}/execute", response_model=CustomerCharacterRun)
def execute(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return service.customer_run(service.execute(ctx.tenant, ctx.token, run_id))


@router.post("/character-runs/{run_id}/resume-free", response_model=CustomerCharacterRun)
def resume(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return service.customer_run(service.execute(ctx.tenant, ctx.token, run_id, free_only=True))


@router.post("/character-runs/{run_id}/reconcile", response_model=CustomerCharacterRun)
async def reconcile(
    run_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, CharacterReconciliation)
    return await run_in_threadpool(
        service.reconcile, ctx.tenant, ctx.token, run_id, data, request.state.correlation_id
    )


@router.post("/character-runs/{run_id}/replacement", response_model=CustomerCharacterRun)
async def replacement(
    run_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, CharacterReplacementInput)
    return await run_in_threadpool(
        service.replacement, ctx.tenant, ctx.token, run_id, data, request.state.correlation_id
    )


@router.get("/character-runs/{run_id}/portrait")
def portrait(run_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        content = service.portrait(repo, run_id)
    return Response(content, media_type="image/png", headers={"X-Content-Type-Options": "nosniff"})


@router.post("/character-runs/{run_id}/review", response_model=CustomerCharacterRun)
async def review(run_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, CharacterReview)
    result = await run_in_threadpool(service.review, ctx.tenant, ctx.token, run_id, data)
    return service.customer_run(result)


@router.get("/character-generation-policy")
def policies(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        require_platform_operator(repo)
        return repo.all("character_generation_policies")


@router.post("/character-generation-policy")
async def policy(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        require_platform_operator(repo)
    data = await body_as(request, GenerationPolicy)
    return await run_in_threadpool(service.set_policy, ctx.tenant, ctx.token, data)
