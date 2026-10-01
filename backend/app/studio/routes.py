from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response

from app.api.routes import Context, authenticated, body_as
from app.db.repository import transaction
from app.studio.insights import PostInsights, post_insights
from app.studio.onboarding import onboarding_drafts
from app.studio.schemas import (
    CategoryCatalog,
    CreateInfluencer,
    InfluencerCatalog,
    InfluencerSetup,
    OnboardingDraftRequest,
    OnboardingDrafts,
    SourceDraft,
    SourceDraftRequest,
    StudioInfluencer,
    StudioOverview,
    UpdateInfluencerIdentity,
)
from app.studio.service import (
    categories,
    create_influencer,
    influencer,
    influencers,
    overview,
    portrait,
    update_identity,
)
from app.studio.setup import influencer_setup
from app.studio.source_drafts import source_draft

router = APIRouter(prefix="/v1/studio", tags=["studio"])


@router.get("/post-insights", response_model=PostInsights)
def get_post_insights(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return post_insights(repo)


@router.post("/source-drafts", response_model=SourceDraft)
async def suggest_source_draft(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, SourceDraftRequest)
    with transaction(ctx.tenant, ctx.token) as repo:
        return source_draft(repo, data)


@router.post("/onboarding-drafts", response_model=OnboardingDrafts)
async def suggest_onboarding(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, OnboardingDraftRequest)
    with transaction(ctx.tenant, ctx.token) as repo:
        return onboarding_drafts(repo, data)


@router.get("/overview", response_model=StudioOverview)
def get_overview(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return overview(repo)


@router.get("/categories", response_model=CategoryCatalog)
def list_categories(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return categories(repo)


@router.get("/influencers", response_model=InfluencerCatalog)
def list_influencers(ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return influencers(repo)


@router.get("/influencers/{influencer_id}", response_model=StudioInfluencer)
def get_influencer(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return influencer(repo, influencer_id)


@router.get("/influencers/{influencer_id}/setup", response_model=InfluencerSetup)
def get_setup(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return influencer_setup(repo, influencer_id)


@router.post("/influencers", response_model=StudioInfluencer)
async def submit_influencer(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, CreateInfluencer)
    return create_influencer(ctx.tenant, ctx.token, data, request.state.correlation_id)


@router.get("/influencers/{influencer_id}/portrait")
def get_portrait(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return Response(
            content=portrait(repo, influencer_id),
            media_type="image/png",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )


@router.post("/influencers/{influencer_id}/identity", response_model=StudioInfluencer)
async def revise_identity(
    influencer_id: UUID,
    request: Request,
    ctx: Annotated[Context, Depends(authenticated)],
):
    data = await body_as(request, UpdateInfluencerIdentity)
    return update_identity(ctx.tenant, ctx.token, influencer_id, data, request.state.correlation_id)
