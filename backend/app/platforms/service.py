"""Load only caller-owned immutable artifacts before running destination checks."""

import io
from uuid import UUID

from PIL import Image
from sqlalchemy import text

from app.config import get_settings
from app.db.repository import transaction
from app.media.files import media_directory
from app.platforms.schemas import ValidateMediaInput
from app.platforms.validation import validate_images, validate_video
from app.rendering.schemas import RenderManifest
from app.rendering.service import render_directory, validate_files
from app.services.workflows import ConflictError, typed
from app.social import files
from app.social.schemas import PublishPlan


def validate_owned(tenant: UUID, token: str, request: ValidateMediaInput):
    with transaction(tenant, token) as repo:
        if request.media_run_id is not None:
            row = repo.one("media_runs", id=request.media_run_id)
            repo.connection.execute(
                text("SELECT check_media_access(:id,false)"), {"id": request.media_run_id}
            )
            if not isinstance(row["manifest"], dict) or not isinstance(
                row["manifest"].get("caption_text"), str
            ):
                raise ConflictError("Completed media is required for platform inspection")
            return validate_video(
                request.profile_id,
                row["manifest"]["caption_text"],
                media_directory(get_settings().media_storage_path, tenant, request.media_run_id),
                row["manifest"],
                expected_policy_hash=request.expected_policy_hash,
            )
        bounds = None
        if request.social_publish_run_id is not None:
            row = repo.one("social_publish_runs", id=request.social_publish_run_id)
            plan = typed(PublishPlan, row["plan"])
            images = [
                files.image_bytes(
                    get_settings().social_storage_path, tenant, row["id"], plan, s.index
                )
                for s in plan.slides
            ]
            caption = plan.caption
        else:
            row = repo.one("render_runs", id=request.render_run_id)
            if not isinstance(row["manifest"], dict):
                raise ConflictError("Completed render is required for platform inspection")
            manifest = typed(RenderManifest, row["manifest"])
            saved = validate_files(render_directory(tenant, row["id"]) / "files", manifest)
            images = list(saved.values())
            caption = manifest.caption.text
            bounds = [
                (s.index, t.bounds)
                for s in manifest.slides
                for t in s.text_coverage
                if t.bounds is not None
            ]
            if request.profile_id == "instagram.carousel":
                # Preview the same JPEG conversion as the publication-plan builder.
                # The result explicitly grants no publication authority or saved plan.
                images = [jpeg_preview(raw) for raw in images]
        return validate_images(
            request.profile_id,
            caption,
            images,
            expected_policy_hash=request.expected_policy_hash,
            text_bounds=bounds,
        )


def jpeg_preview(raw: bytes) -> bytes:
    with Image.open(io.BytesIO(raw)) as source:
        target = io.BytesIO()
        source.convert("RGB").save(target, format="JPEG", quality=95, subsampling=0)
        return target.getvalue()
