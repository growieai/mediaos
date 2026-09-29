from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.api.routes import Context, authenticated, body_as
from app.platforms import service
from app.platforms.profiles import policy_hash, profiles
from app.platforms.schemas import PlatformValidation, ProfileCatalog, ValidateMediaInput

router = APIRouter(prefix="/v1/platforms")


@router.get("/profiles", response_model=ProfileCatalog)
def list_profiles(ctx: Annotated[Context, Depends(authenticated)]):
    return {
        "schema_version": 1,
        "profiles": [{**p.model_dump(), "policy_hash": policy_hash(p)} for p in profiles()],
        "publication_authorized": False,
    }


@router.post("/validate", response_model=PlatformValidation)
async def validate(request: Request, ctx: Annotated[Context, Depends(authenticated)]):
    data = await body_as(request, ValidateMediaInput)
    try:
        return await run_in_threadpool(service.validate_owned, ctx.tenant, ctx.token, data)
    except (ValueError, OSError):
        raise HTTPException(
            409, "Persisted media is incomplete or failed integrity validation"
        ) from None
