"""Read-only setup status reflects saved identity, voice and research prerequisites.

This endpoint grants no approval, provider spending or publishing permission.
"""

from uuid import UUID

from app.config import get_settings
from app.db.repository import Repository
from app.media.files import MediaFileError
from app.media.schemas import MediaProfile
from app.models.schemas import CharacterConfig
from app.services.workflows import ConflictError, typed
from app.studio.schemas import (
    CharacterSetup,
    InfluencerSetup,
    ResearchSetup,
    SetupDependencies,
    VoiceSetup,
)
from app.studio.service import influencer, portrait

_ANGLES = frozenset(
    {"FRONT", "LEFT_PROFILE", "RIGHT_PROFILE", "BACK", "THREE_QUARTER_LEFT", "THREE_QUARTER_RIGHT"}
)


def explicit_angles(metadata: dict) -> list[str]:
    """Unknown legacy contact sheets never imply validated multi-angle coverage."""
    values = metadata.get("angle_coverage")
    if (
        not isinstance(values, list)
        or any(not isinstance(value, str) or value not in _ANGLES for value in values)
        or len(values) != len(set(values))
    ):
        return []
    return list(values)


def influencer_setup(repo: Repository, influencer_id: UUID) -> InfluencerSetup:
    # Local import avoids the organization service's creator-catalog dependency cycle.
    from app.organization.service import profile
    from app.voices.service import options

    creator = influencer(repo, influencer_id)
    config = repo.one("character_config_versions", id=creator.character_config_version_id)
    character = CharacterConfig.model_validate(config["payload"])
    visual = (
        repo.one("visual_config_versions", id=creator.visual_config_version_id)
        if creator.visual_config_version_id
        else None
    )
    has_reference = False
    if visual and visual["reference_path"]:
        try:
            portrait(repo, influencer_id)
            has_reference = True
        except (ConflictError, LookupError, OSError, MediaFileError):
            # A missing or changed file is a prerequisite failure, never a usable identity.
            pass
    registrations = repo.all("studio_creations", influencer_id=influencer_id)
    direction = character.character_direction or (
        registrations[0]["payload"].get("character_direction") if registrations else None
    )
    profiles = repo.all("media_profiles", influencer_id=influencer_id)
    latest_voice = max(profiles, key=lambda row: row["version"]) if profiles else None
    voice_payload = typed(MediaProfile, latest_voice["payload"]) if latest_voice else None
    current_voice = bool(
        latest_voice
        and has_reference
        and latest_voice["visual_config_version_id"] == creator.visual_config_version_id
    )
    editorial = profile(repo, influencer_id)
    preferences = editorial["profile"]
    geography = preferences["geography"]
    country = (
        geography[0]
        if len(geography) == 1
        else creator.target_country or editorial["research_default"]["country"]
    )
    has_coverage = any(
        item["enabled"]
        and item["category_id"] in preferences["category_ids"]
        and (not geography or item["country"] in geography)
        for item in editorial["coverage"]
    )
    ready = editorial["research_default"]["ready"] or bool(
        editorial["mission_policy_ready"] and preferences["audience_segment_ids"] and has_coverage
    )
    research_notice = (
        "Reviewed source and audience configuration is available. Each topic still needs evidence and QA."
        if ready
        else "Automatic research needs reviewed sources and audience configuration for this category and target country."
    )
    if creator.target_country and country and country != creator.target_country:
        research_notice += (
            f" The revised editorial research country ({country}) differs from the original "
            f"creator target ({creator.target_country})."
        )
    settings = get_settings()
    from app.characters.service import customer_dependencies as character_dependencies

    appearance = character_dependencies(repo)
    return InfluencerSetup(
        influencer_id=creator.id,
        configuration_version_id=creator.character_config_version_id,
        target_country=creator.target_country,
        language=creator.language,
        character=CharacterSetup(
            status="REFERENCE_READY" if has_reference else "REFERENCE_REQUIRED",
            visual_config_version_id=creator.visual_config_version_id,
            reference_sha256=visual["reference_sha256"] if visual else None,
            has_reference=has_reference,
            angle_coverage=(
                explicit_angles(visual["reference_metadata"]) if has_reference and visual else []
            ),
            persona=character.persona,
            visual_policy=character.visual_policy,
            direction=direction,
            character_presentation=character.character_presentation,
        ),
        voice=VoiceSetup(
            status="CONFIGURED" if current_voice else "NOT_CONFIGURED",
            current=current_voice,
            profile_id=latest_voice["id"] if latest_voice else None,
            voice_id=voice_payload.voice_id if voice_payload else None,
            model=voice_payload.tts_model if voice_payload else None,
        ),
        research=ResearchSetup(
            status="READY" if ready else "CONFIGURATION_REQUIRED",
            country=country,
            notice=research_notice,
        ),
        dependencies=SetupDependencies(
            character_generation_available=appearance.generation_available,
            character_import_available=appearance.import_available,
            voice_selection_available=options(repo, influencer_id).available,
            live_media_enabled=settings.media_live_enabled,
            elevenlabs_configured=bool(
                settings.elevenlabs_api_key and settings.elevenlabs_api_key.get_secret_value()
            ),
            heygen_configured=bool(
                settings.heygen_api_key and settings.heygen_api_key.get_secret_value()
            ),
        ),
    )
