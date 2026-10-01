"""Exact v3 geometry, immutable upgrades and existing approval gates in PostgreSQL."""

import copy
import json
from uuid import UUID, uuid4

import pytest
from conftest import create, headers, request_data
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_visual_workflow import (
    approve_content,
    approve_visual,
    export,
    render,
    start_only,
)

from app.config import REPO_ROOT, get_settings
from app.db.repository import canonical_hash, transaction
from app.rendering import seed as visual_seed
from app.rendering.seed import seed_visual_config
from app.rendering.studio_template import studio_regions


@pytest.fixture
def studio_context(database, identities, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "asset_storage_path", tmp_path / "private-renders")
    identity = identities[0]
    return identity


def three_slide_run(client, identity):
    statements = [
        "The office opens at 09:00 on weekdays.",
        "The office closes at 18:00 on weekdays.",
        "The office is closed on Sundays.",
    ]
    raw = "\n".join(statements)
    evidence = []
    start = 0
    for statement in statements:
        evidence.append({"start": start, "end": start + len(statement), "statement": statement})
        start += len(statement) + 1
    return create(
        client, identity, payload=request_data(identity, raw_content=raw, evidence=evidence)
    )


@pytest.mark.parametrize("margin", [64, 72, 96])
def test_v3_cover_detail_and_closing_geometry_is_database_validated(
    client, database, studio_context, monkeypatch, margin
):
    identity = studio_context
    builder = visual_seed.default_visual_config

    def custom(name, disclosure):
        config = builder(name, disclosure)
        config.margin = margin
        return config

    monkeypatch.setattr(visual_seed, "default_visual_config", custom)
    config_id = seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "Studio test",
        "This is an AI creator.",
    )
    run = three_slide_run(client, identity)
    result = render(client, identity, run, config_id)
    assert result["status"] == "PASS", result
    config = custom("Studio test", "This is an AI creator.")
    assert len(result["manifest"]["slides"]) == 3
    for slide in result["manifest"]["slides"]:
        assert [tuple(field["bounds"]) for field in slide["text_coverage"]] == studio_regions(
            config, slide["index"], 3
        )
    assert export(client, identity, result).status_code == 409
    wrong_tenant = {**identity, "tenant_id": str(uuid4())}
    assert (
        client.get(f"/v1/renders/{result['id']}", headers=headers(wrong_tenant)).status_code == 401
    )


@pytest.mark.parametrize("slide_index", [0, 1, 2])
@pytest.mark.parametrize("field_index", range(5))
def test_v3_manifest_cannot_move_any_field_under_art_or_portrait(
    client, database, studio_context, slide_index, field_index
):
    identity = studio_context
    config_id = seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "Studio test",
        "This is an AI creator.",
    )
    run = three_slide_run(client, identity)
    passing = render(client, identity, run, config_id)
    assert passing["status"] == "PASS"
    pending = start_only(identity, run, config_id)
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        repo.connection.execute(text("SELECT claim_render(:id)"), {"id": pending})
    manifest = copy.deepcopy(passing["manifest"])
    manifest["slides"][slide_index]["text_coverage"][field_index]["bounds"][0] += 1
    with pytest.raises(DBAPIError) as rejected:
        with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
            repo.connection.execute(
                text("SELECT complete_render(:id,CAST(:manifest AS jsonb),:hash)"),
                {"id": pending, "manifest": json.dumps(manifest), "hash": canonical_hash(manifest)},
            )
    assert getattr(rejected.value.orig, "sqlstate", None) == "23514"


def test_migration_appends_preserves_owned_portrait_and_invalidates_old_visual_approval(
    client, database, studio_context, monkeypatch
):
    identity = studio_context
    builder = visual_seed.default_visual_config

    def legacy(name, disclosure):
        config = builder(name, disclosure)
        config.template_version = "social-editorial-v2"
        return config

    monkeypatch.setattr(visual_seed, "default_visual_config", legacy)
    config_id = seed_visual_config(
        database,
        identity["tenant_id"],
        identity["influencer_id"],
        "Studio test",
        "This is an AI creator.",
        reference_path="characters/sofia/references/v1/portrait.png",
        reference_metadata={"environment": "TEST", "purpose": "owned-reference-preservation"},
    )
    run = three_slide_run(client, identity)
    old_render = render(client, identity, run, config_id)
    approve_content(client, identity, run)
    approve_visual(client, identity, old_render)
    assert export(client, identity, old_render).status_code == 200
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        before = dict(repo.one("visual_config_versions", id=config_id))
    migration = (REPO_ROOT / "backend/migrations/versions/0033_studio_visuals.sql").read_text(
        encoding="utf8"
    )
    with database.begin() as connection:
        with connection.connection.driver_connection.cursor() as cursor:
            cursor.execute(migration)
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        assert dict(repo.one("visual_config_versions", id=config_id)) == before
        newest = max(
            repo.all("visual_config_versions", influencer_id=UUID(identity["influencer_id"])),
            key=lambda r: r["version"],
        )
        assert newest["version"] == before["version"] + 1
        assert newest["payload"] == before["payload"] | {"template_version": "social-studio-v3"}
        for field in ("reference_path", "reference_sha256", "reference_metadata", "font_hashes"):
            assert newest[field] == before[field]
        assert (
            repo.one("render_runs", id=UUID(old_render["id"]))["manifest"] == old_render["manifest"]
        )
        assert len(repo.all("visual_approval_records", render_run_id=UUID(old_render["id"]))) == 1
    assert export(client, identity, old_render).status_code == 409
    fresh = render(client, identity, run, newest["id"])
    assert fresh["status"] == "PASS"
    assert export(client, identity, fresh).status_code == 409
    approve_visual(client, identity, fresh)
    assert export(client, identity, fresh).status_code == 200
    with database.begin() as connection:
        with connection.connection.driver_connection.cursor() as cursor:
            cursor.execute(migration)
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        latest = max(
            repo.all("visual_config_versions", influencer_id=UUID(identity["influencer_id"])),
            key=lambda r: r["version"],
        )
        assert latest["id"] == newest["id"], "Rerunning upgrade must not add another revision"


def test_v3_creator_preserves_spanish_voice_and_disclosure(client, identities, monkeypatch):
    monkeypatch.setattr(get_settings(), "enable_external_creators", True)
    identity = identities[0]
    response = client.post(
        "/v1/studio/influencers",
        headers=headers(identity),
        json={
            "idempotency_key": str(uuid4()),
            "name": "Luz",
            "category_id": "food",
            "language": "es",
            "tone": "BOLD",
            "audience": ["Lectores"],
            "objective": "Explicar ideas con fuentes.",
        },
    )
    assert response.status_code == 200, response.text
    item = response.json()
    with transaction(UUID(identity["tenant_id"]), identity["tokens"]["OPERATOR"]) as repo:
        config = repo.one("character_config_versions", id=UUID(item["character_config_version_id"]))
        assert config["payload"]["cta"] == "Consulta la fuente y guarda esta publicación."
        assert config["payload"]["tone"] == "Enérgico y conciso"
        assert config["payload"]["disclosure"] == "Creador virtual generado con IA."
        visual = repo.one("visual_config_versions", id=UUID(item["visual_config_version_id"]))
        assert visual["payload"]["template_version"] == "social-studio-v3"
