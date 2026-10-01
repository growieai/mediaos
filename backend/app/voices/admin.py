"""Maintenance-only publication of reviewed provider metadata and exact prices."""

import argparse
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, make_url

from app.config import REPO_ROOT
from app.db.repository import canonical_hash
from app.voices.policy import CatalogImport, voice_key
from app.voices.recommendations import language_code


def publish(conn: Connection, tenant: UUID, data: CatalogImport) -> UUID:
    """Not available to runtime/customer ADMIN. Never accept browser price data."""
    if not conn.execute(
        text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname=session_user")
    ).scalar_one():
        raise PermissionError("Migration/maintenance identity required")
    now = datetime.now(UTC)
    if not now - timedelta(days=7) <= data.observed_at <= now or data.expires_at <= now:
        raise ValueError("Fresh observed catalogue required")
    for entry in data.voices:
        if language_code(entry.metadata.language) is None:
            raise ValueError("A recognized primary language label or code is required")
        if not now - timedelta(days=30) <= entry.profile.price_checked_at <= now:
            raise ValueError("Current reviewed provider prices required")
    conn.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
        {"key": "voice-catalog:" + str(tenant)},
    )
    digest = canonical_hash(data.model_dump(mode="json"))
    previous = (
        conn.execute(
            text(
                "SELECT id,content_hash FROM voice_catalog_versions WHERE tenant_id=:t ORDER BY version DESC LIMIT 1"
            ),
            {"t": tenant},
        )
        .mappings()
        .one_or_none()
    )
    if previous and previous["content_hash"] == digest:
        return previous["id"]
    catalog_id = uuid4()
    conn.execute(
        text(
            "INSERT INTO voice_catalog_versions(id,tenant_id,version,schema_version,observed_at,expires_at,source_reference,content_hash,maintenance_reason) SELECT :id,:t,coalesce(max(version),0)+1,1,:observed,:expiry,:source,:hash,:reason FROM voice_catalog_versions WHERE tenant_id=:t"
        ),
        {
            "id": catalog_id,
            "t": tenant,
            "observed": data.observed_at,
            "expiry": data.expires_at,
            "source": data.source_reference,
            "hash": digest,
            "reason": data.maintenance_reason,
        },
    )
    for entry in data.voices:
        assert entry.metadata.language
        conn.execute(
            text(
                "INSERT INTO voice_catalog_entries(tenant_id,catalog_version_id,voice_key,language,label,metadata,profile,enabled) VALUES(:t,:c,:k,:lang,:label,CAST(:meta AS jsonb),CAST(:profile AS jsonb),:enabled)"
            ),
            {
                "t": tenant,
                "c": catalog_id,
                "k": voice_key(entry.metadata),
                "lang": language_code(entry.metadata.language),
                "label": entry.metadata.name,
                "meta": entry.metadata.model_dump_json(),
                "profile": entry.profile.model_dump_json(),
                "enabled": entry.enabled,
            },
        )
    return catalog_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    parser.add_argument("--reviewed-catalog", type=Path, required=True)
    args = parser.parse_args()
    if args.reviewed_catalog.stat().st_size > 2_000_000:
        raise ValueError("Catalogue file too large")
    data = CatalogImport.model_validate_json(args.reviewed_catalog.read_bytes())
    load_dotenv(REPO_ROOT / ".env")
    url = os.environ["MIGRATION_DATABASE_URL"]
    if make_url(url).username == "mediaos_runtime":
        raise PermissionError("Maintenance role required")
    db = create_engine(url, hide_parameters=True)
    try:
        with db.begin() as conn:
            result = publish(conn, args.tenant, data)
        print(
            json.dumps(
                {
                    "catalog_version_id": str(result),
                    "voices": len(data.voices),
                    "paid_generation_performed": False,
                }
            )
        )
    finally:
        db.dispose()


if __name__ == "__main__":
    main()
