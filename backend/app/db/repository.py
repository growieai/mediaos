import hashlib
import json
from contextlib import contextmanager
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import MetaData, create_engine, select, text
from sqlalchemy.engine import Connection

from app.config import get_settings


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str
        ).encode()
    ).hexdigest()


@lru_cache
def engine():
    return create_engine(
        get_settings().database_url.get_secret_value(),
        hide_parameters=True,
        pool_size=8,
        max_overflow=4,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 15},
    )


@lru_cache
def metadata():
    meta = MetaData()
    meta.reflect(
        engine(),
        only=[
            "tenants",
            "tenant_memberships",
            "influencers",
            "studio_categories",
            "studio_creations",
            "studio_identity_revisions",
            "influencer_versions",
            "missions",
            "character_config_versions",
            "workflow_runs",
            "source_snapshots",
            "research_packs",
            "research_pack_versions",
            "research_pack_sources",
            "facts",
            "research_pack_facts",
            "content_briefs",
            "brief_facts",
            "content_assets",
            "content_asset_versions",
            "content_claims",
            "skill_runs",
            "qa_reports",
            "approval_records",
            "audit_events",
            "cost_events",
            "source_definitions",
            "ingestion_runs",
            "raw_source_documents",
            "source_observations",
            "ingestion_attempts",
            "opportunities",
            "opportunity_versions",
            "source_links",
            "opportunity_facts",
            "verification_conflicts",
            "change_events",
            "duplicate_candidates",
            "audience_segments",
            "mission_editorial_policies",
            "relevance_scores",
            "editorial_decisions",
            "workflow_opportunities",
            "visual_config_versions",
            "render_runs",
            "visual_approval_records",
            "delivery_targets",
            "delivery_runs",
            "metric_subjects",
            "metric_snapshots",
            "learning_reports",
            "community_events",
            "community_reviews",
            "community_reply_claims",
            "community_decisions",
            "media_profiles",
            "voice_catalog_versions",
            "voice_catalog_entries",
            "voice_selection_events",
            "media_spend_policies",
            "media_runs",
            "media_jobs",
            "media_approval_records",
            "generated_visual_profiles",
            "generated_visual_runs",
            "generated_visual_jobs",
            "generated_visual_approvals",
            "generated_visual_compositions",
            "character_generation_policies",
            "character_runs",
            "character_jobs",
            "character_approvals",
            "character_events",
            "character_reconciliations",
            "character_replacements",
            "video_plans",
            "video_plan_steps",
            "video_plan_claims",
            "video_plan_approvals",
            "video_model_attempts",
            "conversion_destinations",
            "conversion_requests",
            "conversion_attestations",
            "conversion_revocations",
            "conversion_exports",
            "business_identities",
            "business_identity_reviews",
            "conversion_transports",
            "conversion_deliveries",
            "conversion_delivery_decisions",
            "conversion_delivery_attempts",
            "conversion_delivery_results",
            "text_ai_policies",
            "text_ai_attempts",
            "social_oauth_states",
            "social_connections",
            "social_revocations",
            "social_publish_runs",
            "social_publish_decisions",
            "social_publish_jobs",
            "social_insight_snapshots",
            "social_reconcile_requests",
            "social_learning_reports",
            "social_webhook_events",
            "social_comment_links",
            "social_reply_runs",
            "social_reply_decisions",
            "social_reply_jobs",
        ],
    )
    return meta


class Repository:
    def __init__(self, connection: Connection, tenant_id: UUID, token: str):
        self.connection = connection
        self.tenant_id = tenant_id
        self.principal_id = connection.execute(
            text("SELECT authenticate(:token,:tenant)"), {"token": token, "tenant": tenant_id}
        ).scalar_one()

    def table(self, name: str):
        return metadata().tables[name]

    def one(self, name: str, **filters):
        rows = self.all(name, **filters)
        if not rows:
            raise LookupError(f"{name} not found")
        return rows[0]

    def all(self, name: str, **filters):
        table = self.table(name)
        query = select(table)
        if "tenant_id" in table.c:
            query = query.where(table.c.tenant_id == self.tenant_id)
        for key, value in filters.items():
            query = query.where(table.c[key] == value)
        if "sequence" in table.c:
            query = query.order_by(table.c.sequence)
        elif "created_at" in table.c:
            query = query.order_by(table.c.created_at, table.c.id)
        return [dict(row) for row in self.connection.execute(query).mappings()]

    def insert(self, name: str, **values):
        table = self.table(name)
        return dict(
            self.connection.execute(
                table.insert().values(tenant_id=self.tenant_id, **values).returning(table)
            )
            .mappings()
            .one()
        )

    def update_skill(self, sid: UUID, **values):
        table = self.table("skill_runs")
        self.connection.execute(
            table.update()
            .where(table.c.tenant_id == self.tenant_id, table.c.id == sid)
            .values(**values)
        )

    def require(self, role: str):
        if not self.connection.execute(text("SELECT has_role(:role)"), {"role": role}).scalar_one():
            raise PermissionError(f"{role} permission required")

    def checkpoint(self, run_id: UUID, state: str, artifact_id: UUID | None = None):
        self.connection.execute(
            text("SELECT checkpoint(:rid,:state,:artifact)"),
            {"rid": run_id, "state": state, "artifact": artifact_id},
        )


@contextmanager
def transaction(tenant_id: UUID, token: str):
    with engine().begin() as connection:
        yield Repository(connection, tenant_id, token)
