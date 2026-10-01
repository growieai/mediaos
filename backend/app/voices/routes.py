from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.db.repository import transaction
from app.voices import service
from app.voices.policy import SavedSelection, VoiceOptions, VoiceSelection

router = APIRouter(prefix="/v1/influencers")


@router.get("/{influencer_id}/voice-options", response_model=VoiceOptions)
def options(influencer_id: UUID, ctx: Annotated[Context, Depends(authenticated)]):
    with transaction(ctx.tenant, ctx.token) as repo:
        return service.options(repo, influencer_id)


@router.post("/{influencer_id}/voice-selection", response_model=SavedSelection)
async def select(
    influencer_id: UUID, request: Request, ctx: Annotated[Context, Depends(authenticated)]
):
    data = await body_as(request, VoiceSelection)
    return await run_in_threadpool(service.select, ctx.tenant, ctx.token, influencer_id, data)


@router.get("/{influencer_id}/voice-options/{voice_key}/preview")
def preview(
    influencer_id: UUID,
    voice_key: Annotated[str, Path(pattern=r"^[0-9a-f]{64}$")],
    catalog_version_id: UUID,
    character_config_version_id: UUID,
    ctx: Annotated[Context, Depends(authenticated)],
    visual_config_version_id: UUID | None = None,
):
    content = service.preview(
        ctx.tenant,
        ctx.token,
        influencer_id,
        voice_key,
        catalog_version_id,
        character_config_version_id,
        visual_config_version_id,
    )
    return Response(
        content,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": 'inline; filename="voice-sample.mp3"',
            "X-Content-Type-Options": "nosniff",
        },
    )
