"""Read exact saved platform observations without fetching, estimating or publishing."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import text

from app.db.repository import Repository, canonical_hash
from app.models.schemas import StrictModel
from app.services.workflows import ConflictError, typed
from app.social.schemas import PlatformObservation

Count = Annotated[int, Field(ge=0, le=9007199254740991)]
MetricName = Literal["reach", "saved", "shares", "comments", "follows", "views", "likes"]
METRICS: tuple[MetricName, ...] = (
    "reach",
    "saved",
    "shares",
    "comments",
    "follows",
    "views",
    "likes",
)
Definition = Annotated[str, Field(min_length=1, max_length=2000)]


class ObservedMetrics(StrictModel):
    reach: Count | None = None
    saved: Count | None = None
    shares: Count | None = None
    comments: Count | None = None
    follows: Count | None = None
    views: Count | None = None
    likes: Count | None = None


class PublishedPostInsights(StrictModel):
    publish_run_id: UUID
    workflow_run_id: UUID
    influencer_id: UUID
    influencer_name: str
    title: str
    platform: Literal["INSTAGRAM"] = "INSTAGRAM"
    username: str
    post_id: str = Field(pattern=r"^[0-9]{1,64}$")
    published_at: datetime
    observation_status: Literal["OBSERVED", "NOT_OBSERVED"]
    snapshot_id: UUID | None
    captured_at: datetime | None
    provenance: Literal["PLATFORM"] | None
    metrics: ObservedMetrics
    definitions: dict[MetricName, Definition]

    @model_validator(mode="after")
    def exact_observation_status(self):
        observed = self.observation_status == "OBSERVED"
        if any(value is not None for value in self.metrics.model_dump().values()):
            if not observed:
                raise ValueError("Counters require a saved platform observation")
        if observed and (self.snapshot_id is None or self.captured_at is None):
            raise ValueError("Observed status requires exact snapshot and capture time")
        if not observed and (self.snapshot_id is not None or self.captured_at is not None):
            raise ValueError("Unobserved posts cannot claim a saved observation")
        if observed != (self.provenance == "PLATFORM"):
            raise ValueError("Platform provenance requires a saved observation")
        if self.published_at.tzinfo is None or (
            self.captured_at is not None and self.captured_at.tzinfo is None
        ):
            raise ValueError("Published and observed timestamps require timezones")
        for name, value in self.metrics.model_dump().items():
            if value is not None and name not in self.definitions:
                raise ValueError("Observed counters require their exact metric definition")
        return self


class PostInsights(StrictModel):
    schema_version: Literal[1] = 1
    posts: list[PublishedPostInsights] = Field(max_length=50)
    limit: Literal[50] = 50
    network_performed: Literal[False] = False
    notice: str = (
        "Saved Instagram observations for confirmed posts. Unknown metrics stay unknown. "
        "Opening this view makes no platform call and does not estimate reach or virality."
    )


def published_post(row: dict) -> PublishedPostInsights:
    """Only exact saved observation counters and definitions enter the response."""
    metrics: dict[str, int | None] = dict.fromkeys(METRICS)
    definitions: dict[MetricName, str] = {}
    snapshot_id = row["snapshot_id"]
    if snapshot_id is not None:
        try:
            payload = typed(PlatformObservation, row["snapshot_payload"])
            if (
                canonical_hash(row["snapshot_payload"]) != row["snapshot_hash"]
                or canonical_hash(payload.raw) != payload.raw_hash
                or payload.media_id != row["post_id"]
                or payload.api_version != row["api_version"]
                or payload.captured_at != row["captured_at"]
            ):
                raise ValueError("Saved observation lineage mismatch")
            for name in METRICS:
                definition = payload.definitions.get(name)
                # Missing definitions never turn an unsupported counter into a factual claim.
                if definition and definition.strip() and len(definition) <= 2000:
                    definitions[name] = definition
                    metrics[name] = payload.metrics.get(name)
            ObservedMetrics.model_validate(metrics)
        except (ValueError, TypeError):
            raise ConflictError("Saved platform observation failed integrity validation") from None
    return PublishedPostInsights(
        publish_run_id=row["publish_run_id"],
        workflow_run_id=row["workflow_run_id"],
        influencer_id=row["influencer_id"],
        influencer_name=row["influencer_name"],
        title=row["title"],
        username=row["username"],
        post_id=row["post_id"],
        published_at=row["published_at"],
        observation_status="OBSERVED" if snapshot_id else "NOT_OBSERVED",
        snapshot_id=snapshot_id,
        captured_at=row["captured_at"] if snapshot_id else None,
        provenance="PLATFORM" if snapshot_id else None,
        metrics=ObservedMetrics.model_validate(metrics),
        definitions=definitions,
    )


def post_insights(repo: Repository) -> PostInsights:
    records = repo.connection.execute(
        text(
            "SELECT p.id AS publish_run_id,p.workflow_run_id,w.influencer_id,"
            "i.name AS influencer_name,coalesce(s.title,'Published story') AS title,"
            "c.username,c.api_version,p.post_id,p.published_at,"
            "obs.id AS snapshot_id,obs.payload AS snapshot_payload,"
            "obs.content_hash AS snapshot_hash,obs.captured_at "
            "FROM (SELECT id,tenant_id,workflow_run_id,connection_id,post_id,published_at "
            "FROM social_publish_runs WHERE tenant_id=:tenant AND status='PUBLISHED' "
            "ORDER BY published_at DESC,id DESC LIMIT 50) p "
            "JOIN workflow_runs w ON w.tenant_id=p.tenant_id AND w.id=p.workflow_run_id "
            "JOIN influencers i ON i.tenant_id=w.tenant_id AND i.id=w.influencer_id "
            "JOIN social_connections c ON c.tenant_id=p.tenant_id AND c.id=p.connection_id "
            "LEFT JOIN source_snapshots s ON s.tenant_id=w.tenant_id AND s.id=w.source_snapshot_id "
            "LEFT JOIN LATERAL (SELECT id,payload,content_hash,captured_at "
            "FROM social_insight_snapshots WHERE tenant_id=p.tenant_id "
            "AND publish_run_id=p.id AND workflow_run_id=p.workflow_run_id "
            "ORDER BY captured_at DESC,created_at DESC,id DESC LIMIT 1) obs ON true "
            "ORDER BY p.published_at DESC,p.id DESC"
        ),
        {"tenant": repo.tenant_id},
    ).mappings()
    return PostInsights(posts=[published_post(dict(row)) for row in records])
