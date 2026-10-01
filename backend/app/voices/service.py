"""Small, versioned voice shortlists; choosing and listening never synthesize audio."""

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from sqlalchemy import text

from app.config import get_settings
from app.db.repository import Repository, transaction
from app.media import files
from app.media.service import _portrait
from app.models.schemas import CharacterConfig, CharacterPresentation
from app.rendering.service import visual_config
from app.services.workflows import ConflictError, typed
from app.studio.service import influencer
from app.voices.policy import SavedSelection, VoiceOption, VoiceOptions, VoiceSelection, voice_key
from app.voices.recommendations import recommend
from app.voices.schemas import CatalogResult, Gender, VoiceMetadata, VoicePreference, VoiceShortlist

log = logging.getLogger("mediaos")
_PRESENTATION_GENDER: dict[CharacterPresentation, Gender] = {
    "MASCULINE": "male",
    "FEMININE": "female",
    "NEUTRAL": "neutral",
}
REASONS = {
    "NATIVE_LANGUAGE_LABEL_MATCH": "Provider’s primary language label matches your requested language.",
    "NATIVE_LOCALE_LABEL_MATCH": "Provider’s primary region label matches your requested language and region.",
    "VERIFIED_LANGUAGE_MATCH": "Provider lists this language as verified for the selected speech model.",
    "LANGUAGE_LABEL_MATCH": "Listed for your influencer’s language.",
    "LOCALE_MATCH": "Matches the target language and region.",
    "ACCENT_MATCH": "Matches the saved accent preference.",
    "GENDER_PREFERENCE_MATCH": "Matches the saved voice preference.",
    "STYLE_LABEL_MATCH": "Matches the saved speaking style.",
    "STANDARD_RATE_FILTER": "Included in the reviewed standard voice collection.",
    "EXISTING_ACCOUNT_VOICE": "Already available in the platform voice account.",
    "NOTICE_PERIOD_REPORTED": "Provider reports advance notice before removal.",
}
WARNINGS = {
    "PREVIEW_LANGUAGE_UNKNOWN": "This preview’s language is not verified; listen before selecting.",
    "GENERATION_ACCESS_UNKNOWN": "Final availability is checked when generation is requested.",
    "NOTICE_PERIOD_UNKNOWN": "Removal notice has not been confirmed.",
    "LIVE_MODERATION_UNKNOWN": "Provider moderation availability has not been confirmed.",
}


def _catalog(repo: Repository):
    catalogs = repo.all("voice_catalog_versions")
    row = max(catalogs, key=lambda c: c["version"]) if catalogs else None
    now = datetime.now(UTC)
    if not row or not row["observed_at"] <= now < row["expires_at"]:
        return None, []
    entries = repo.all("voice_catalog_entries", catalog_version_id=row["id"], enabled=True)
    valid = []
    for entry in entries:
        metadata = typed(VoiceMetadata, entry["metadata"])
        if metadata.disable_at_unix is not None and metadata.disable_at_unix <= now.timestamp():
            continue
        checked = datetime.fromisoformat(
            entry["profile"]["price_checked_at"].replace("Z", "+00:00")
        )
        if 0 <= (now - checked).total_seconds() <= 30 * 86400:
            valid.append(entry)
    return row, valid


def _preference(
    language_tag: str,
    country: str | None,
    tone: str,
    voice: str,
    metadata: list[VoiceMetadata],
    presentation: CharacterPresentation | None = None,
) -> VoicePreference:
    language = language_tag.split("-")[0].lower()
    region = country or next(
        (
            part.upper()
            for part in language_tag.split("-")[1:]
            if re.fullmatch(r"[A-Za-z]{2}", part)
        ),
        None,
    )
    # Match explicit saved words against provider style labels. Arbitrary prose
    # tokens must not consume the eight available style preferences.
    words = set(re.findall(r"[^\W_]+", (tone + " " + voice).casefold()))
    styles = sorted(
        {
            style.casefold()
            for item in metadata
            for style in item.styles
            if (tokens := set(re.findall(r"[^\W_]+", style.casefold()))) and tokens <= words
        },
    )[:8]
    return VoicePreference(
        language=language,
        locale=f"{language}-{region}" if region else None,
        styles=styles,
        gender=_PRESENTATION_GENDER[presentation] if presentation else None,
    )


def _shortlist(repo: Repository, influencer_id: UUID):
    creator = influencer(repo, influencer_id)
    config = repo.one("character_config_versions", id=creator.character_config_version_id)
    character = typed(CharacterConfig, config["payload"])
    catalog, entries = _catalog(repo)
    voices = [typed(VoiceMetadata, e["metadata"]) for e in entries]
    # A region can improve a verified locale match; it never determines gender,
    # ethnicity, personality or eligibility. Explicit voice preferences are data.
    preference = _preference(
        creator.language,
        creator.target_country,
        character.tone,
        character.voice,
        voices,
        character.character_presentation,
    )
    candidates = []
    observed = catalog["observed_at"].astimezone(UTC) if catalog else datetime.now(UTC)
    # The selected preview must match each entry's reviewed speech model, not a
    # global model default that disagrees with its actual generation profile.
    for model in sorted({entry["profile"]["tts_model"] for entry in entries}):
        ids = {
            entry["metadata"]["voice_id"]
            for entry in entries
            if entry["profile"]["tts_model"] == model
        }
        group = recommend(
            CatalogResult(
                voices=[v for v in voices if v.voice_id in ids],
                complete=False,
                observed_at=observed,
            ),
            VoicePreference.model_validate({**preference.model_dump(), "model_id": model}),
        )
        candidates.extend(group.candidates)
    candidates.sort(key=lambda c: (-c.score, c.voice.name.casefold(), c.voice.voice_id))
    result = VoiceShortlist(
        candidates=candidates[:3],
        recommended_voice_id=candidates[0].voice.voice_id if candidates else None,
        complete=False,
        warnings=["CATALOG_INCOMPLETE"],
    )
    return creator, catalog, entries, result


def _visual_id(repo: Repository, creator) -> UUID | None:
    if creator.visual_config_version_id is None:
        return None
    visual = repo.one("visual_config_versions", id=creator.visual_config_version_id)
    return visual["id"] if visual["reference_sha256"] and visual["reference_path"] else None


def options(repo: Repository, influencer_id: UUID) -> VoiceOptions:
    creator, catalog, entries, shortlist = _shortlist(repo, influencer_id)
    character = typed(
        CharacterConfig,
        repo.one("character_config_versions", id=creator.character_config_version_id)["payload"],
    )
    choices = []
    for candidate in shortlist.candidates:
        choices.append(
            VoiceOption(
                voice_key=voice_key(candidate.voice),
                label=candidate.voice.name,
                description=candidate.voice.description
                or "Listen to a sample of this speaking voice.",
                language=creator.language,
                accent=candidate.voice.accent,
                preview_available=True,
                recommended=candidate.voice.voice_id == shortlist.recommended_voice_id,
                reasons=[REASONS[r] for r in candidate.reasons if r in REASONS],
                quality_notes=[WARNINGS[w] for w in candidate.warnings if w in WARNINGS]
                + (
                    [
                        "Character presentation is not set; this is a language/style suggestion, not a confirmed identity match."
                    ]
                    if character.character_presentation is None
                    else []
                ),
            )
        )
    profiles = repo.all("media_profiles", influencer_id=influencer_id)
    latest = max(profiles, key=lambda p: p["version"]) if profiles else None
    selection = None
    if (
        latest
        and catalog
        and latest["voice_catalog_version_id"] == catalog["id"]
        and latest["character_config_version_id"] == creator.character_config_version_id
        and latest["visual_config_version_id"] == creator.visual_config_version_id
    ):
        entry = next((e for e in entries if e["voice_key"] == latest["voice_catalog_key"]), None)
        if entry and any(c.voice_key == entry["voice_key"] for c in choices):
            selection = SavedSelection(
                voice_key=entry["voice_key"], label=entry["label"], profile_id=latest["id"]
            )
    return VoiceOptions(
        influencer_id=creator.id,
        character_config_version_id=creator.character_config_version_id,
        visual_config_version_id=_visual_id(repo, creator),
        catalog_version_id=catalog["id"] if catalog else None,
        available=bool(choices),
        notice=(
            "Recommendations use reviewed voice metadata and the saved character presentation. Listen here; your first generated narration still needs review."
            if choices and character.character_presentation is not None
            else "Character presentation is not set. These voices match language and style only; listen and review the identity before choosing."
            if choices
            else "No reviewed voice matches this language and saved character presentation. You do not need a provider account or voice ID. The platform needs to refresh compatible voices; no incompatible voice is substituted."
        ),
        recommended_voice_key=choices[0].voice_key if choices else None,
        selection=selection,
        options=choices,
    )


def select(tenant: UUID, token: str, influencer_id: UUID, data: VoiceSelection):
    with transaction(tenant, token) as repo:
        repo.require("OPERATOR")
        current = options(repo, influencer_id)
        if (
            data.character_config_version_id != current.character_config_version_id
            or data.visual_config_version_id != current.visual_config_version_id
            or data.catalog_version_id != current.catalog_version_id
        ):
            raise ConflictError("The character or voice collection changed. Refresh the choices.")
        chosen = next((c for c in current.options if c.voice_key == data.voice_key), None)
        if chosen is None:
            raise LookupError("Voice option not found")
        visual = repo.one("visual_config_versions", id=data.visual_config_version_id)
        _, reference = visual_config(visual)
        _portrait(reference, visual["reference_sha256"])
        profile_id = repo.connection.execute(
            text("SELECT select_curated_voice(:i,:v,:cfg,:c,:key)"),
            {
                "i": influencer_id,
                "v": data.visual_config_version_id,
                "cfg": data.character_config_version_id,
                "c": data.catalog_version_id,
                "key": data.voice_key,
            },
        ).scalar_one()
        log.info(
            "voice_selected",
            extra={
                "tenant_id": str(tenant),
                "profile_id": str(profile_id),
                "provider": "deterministic",
                "cost": "0",
            },
        )
        return SavedSelection(voice_key=data.voice_key, label=chosen.label, profile_id=profile_id)


def _preview_url(
    repo: Repository,
    influencer_id: UUID,
    key: str,
    catalog: UUID,
    character: UUID,
    visual: UUID | None,
) -> str:
    creator, current, _, shortlist = _shortlist(repo, influencer_id)
    if (
        not current
        or current["id"] != catalog
        or creator.character_config_version_id != character
        or _visual_id(repo, creator) != visual
    ):
        raise ConflictError("The character or voice collection changed. Refresh the choices.")
    candidate = next((c for c in shortlist.candidates if voice_key(c.voice) == key), None)
    if not candidate:
        raise LookupError("Voice preview not found")
    parsed = urlsplit(candidate.preview_url)
    # One official bucket, not arbitrary Google storage or a customer URL. No
    # authentication header, redirects, signed queries or private DNS addresses.
    if (
        parsed.hostname != "storage.googleapis.com"
        or not parsed.path.startswith("/eleven-public-prod/")
        or not parsed.path.endswith(".mp3")
        or parsed.query
        or parsed.fragment
        or any(p in {".", ".."} for p in parsed.path.split("/"))
    ):
        raise ConflictError("This voice sample needs platform review before playback.")
    return candidate.preview_url


def preview(
    tenant: UUID,
    token: str,
    influencer_id: UUID,
    key: str,
    catalog: UUID,
    character: UUID,
    visual: UUID | None,
) -> bytes:
    with transaction(tenant, token) as repo:
        url = _preview_url(repo, influencer_id, key, catalog, character, visual)
        # A cache miss is serialized across workers. Cache keys include tenant,
        # exact catalogue and exact chosen language/model preview URL. No TTS.
        url_hash = hashlib.sha256(url.encode()).hexdigest()
        repo.connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:k,0))"),
            {"k": f"voice-preview:{tenant}:{catalog}:{key}:{url_hash}"},
        )
        directory = files.media_directory(
            get_settings().media_storage_path / "voice-previews", tenant, catalog
        )
        cache_key = hashlib.sha256(f"{key}:{url_hash}".encode()).hexdigest()
        path = files._check(directory / f"{cache_key}.mp3")
        receipt = files._check(path.with_suffix(".json"))
        content = _cached(path, receipt, url_hash)
        if content is None:
            content = files._download(
                url, None, allowed_hosts=("storage.googleapis.com",), max_bytes=4_000_000
            )
            temporary = files._check(directory / f"{uuid4()}.mp3")
            try:
                temporary.write_bytes(content)
                duration, _ = files._probe(temporary, "speech")
                if duration > 120:
                    raise ConflictError("Voice sample exceeds the preview limit")
                files._decode_speech(temporary)
                temporary.replace(path)
                value = {
                    "schema_version": 1,
                    "url_hash": url_hash,
                    "sha256": hashlib.sha256(content).hexdigest(),
                }
                temporary_receipt = files._check(directory / f"{uuid4()}.json")
                temporary_receipt.write_text(json.dumps(value), encoding="utf-8")
                temporary_receipt.replace(receipt)
            finally:
                temporary.unlink(missing_ok=True)
        # Revalidate after I/O as a refresh/change may have arrived meanwhile.
        _preview_url(repo, influencer_id, key, catalog, character, visual)
        return content


def _cached(path: Path, receipt: Path, url_hash: str) -> bytes | None:
    try:
        if path.stat().st_size > 4_000_000 or receipt.stat().st_size > 1000:
            return None
        value = json.loads(receipt.read_text(encoding="utf-8"))
        content = path.read_bytes()
        if (
            value
            == {
                "schema_version": 1,
                "url_hash": url_hash,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            and content
        ):
            return content
    except (OSError, ValueError, TypeError):
        pass
    return None


def label_profiles(repo: Repository, rows: list[dict]) -> list[dict]:
    entries = {
        (e["catalog_version_id"], e["voice_key"]): e["label"]
        for e in repo.all("voice_catalog_entries")
    }
    for row in rows:
        row["display_name"] = entries.get(
            (row.get("voice_catalog_version_id"), row.get("voice_catalog_key")),
            "Saved speaking voice",
        )
    return rows
