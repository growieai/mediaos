from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as, run_response
from app.billing import privacy
from app.db.repository import transaction
from app.models.schemas import RunResponse
from app.organization.schemas import (
    AdoptResearchPolicy,
    AgentRegistry,
    ConfigureResearchDefault,
    ResearchRequest,
    SaveProfile,
    StoryGenerationRequest,
    StoryGenerationResult,
)
from app.organization.service import (
    ResearchRunner,
    adopt_policy,
    configure_research_default,
    create_cycle,
    create_proposal_workflow,
    cycle_detail,
    dashboard,
    profile,
    registry,
    save_profile,
)
from app.organization.stories import generate_story

router = APIRouter(prefix="/v1/organization")


@router.post("/research-defaults")
async def configure_default(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, ConfigureResearchDefault)
    with transaction(ctx.tenant, ctx.token) as repo:
        return configure_research_default(repo, data)


@router.post("/story-generations", response_model=StoryGenerationResult)
async def generate(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, StoryGenerationRequest)
    result = await run_in_threadpool(
        generate_story, ctx.tenant, ctx.token, data, request.state.correlation_id
    )
    return privacy.story_generation(result)


@router.get("/registry", response_model=AgentRegistry)
def skills(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return registry(repo)


@router.get("/dashboard")
def overview(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.dashboard(dashboard(repo))


@router.get("/influencers/{influencer_id}/profile")
def preferences(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return profile(repo, influencer_id)


@router.put("/influencers/{influencer_id}/profile")
async def update_preferences(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, SaveProfile)
    with transaction(ctx.tenant, ctx.token) as repo:
        return save_profile(repo, influencer_id, data)


@router.post("/research-cycles")
async def create(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, ResearchRequest)
    return privacy.research_cycle(
        create_cycle(ctx.tenant, ctx.token, data, request.state.correlation_id)
    )


@router.post("/influencers/{influencer_id}/research-policy")
async def enable_research_policy(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, AdoptResearchPolicy)
    with transaction(ctx.tenant, ctx.token) as repo:
        return adopt_policy(repo, influencer_id, data)


@router.get("/research-cycles/{cycle_id}")
def detail(cycle_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return privacy.research_cycle(cycle_detail(repo, cycle_id))


@router.post("/research-cycles/{cycle_id}/execute")
def execute(cycle_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    return privacy.research_cycle(ResearchRunner(ctx.tenant, ctx.token).execute(cycle_id))


@router.post("/proposals/{proposal_id}/workflow", response_model=RunResponse)
def draft(proposal_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    return run_response(
        create_proposal_workflow(ctx.tenant, ctx.token, proposal_id, request.state.correlation_id)
    )
