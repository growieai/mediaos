import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from typing import Any
from uuid import UUID

from sqlalchemy import MetaData, select, text

from app.ai.policy import TextAIPolicy
from app.config import get_settings
from app.db.repository import Repository, canonical_hash, engine, transaction
from app.intelligence.editorial import evaluate, start_opportunity_workflow
from app.intelligence.http import SourceUnavailable
from app.intelligence.ingestion import (
    IngestionRunner,
    NormalizationConflict,
    create_ingestion,
    service_token,
)
from app.intelligence.schemas import (
    Audience,
    DiscoveryRequest,
    EditorialDecision,
    OpportunityWorkflowRequest,
    RelevanceScore,
)
from app.models.schemas import StrictModel
from app.organization.schemas import (
    AdoptResearchPolicy,
    AgentRegistry,
    AgentSkill,
    ConfigureResearchDefault,
    DiscoveryOutcome,
    EditorialOutcome,
    EditorialProfile,
    ProductionIntent,
    ProposalPayload,
    ResearchRequest,
    SaveProfile,
    SupervisorOutcome,
    ValidatorOutcome,
)
from app.services.workflows import ConflictError, Runner, typed
from app.studio.service import influencer

TABLES = (
    "organization_skills",
    "organization_source_coverage",
    "organization_profiles",
    "organization_cycles",
    "organization_attempts",
    "organization_attempt_results",
    "organization_ingestions",
    "organization_proposals",
    "organization_proposal_workflows",
    "organization_audit",
    "organization_policy_adoptions",
    "organization_research_defaults",
)
log = logging.getLogger("mediaos")
OUTCOMES: dict[str, type[StrictModel]] = {
    "supervisor.plan": SupervisorOutcome,
    "research.discover": DiscoveryOutcome,
    "editor.select": EditorialOutcome,
    "validator.evidence": ValidatorOutcome,
}


def skill_output(skill: str, payload: dict[str, Any]) -> dict[str, Any]:
    return (
        OUTCOMES[skill]
        .model_validate_json(json.dumps(payload, default=str))
        .model_dump(mode="json")
    )


def editorial_rank(evaluation: dict[str, Any]) -> tuple[bool, float, str, str]:
    """Eligibility precedes ranking; the database still validates exact evidence."""
    score: RelevanceScore = typed(RelevanceScore, evaluation["score"]["payload"])
    decision: EditorialDecision = typed(EditorialDecision, evaluation["decision"]["payload"])
    qualified = (
        decision.decision == "CREATE_CONTENT" and score.eligibility == "POTENTIALLY_ELIGIBLE"
    )
    return (
        not qualified,
        -score.final_score,
        str(evaluation["audience_segment"]["id"]),
        str(evaluation["score"]["opportunity_version_id"]),
    )


def discovery_query(
    topic: str, preferences: EditorialProfile, country: str, audiences: list[dict[str, Any]]
) -> str:
    """Use reviewed audience text only when the user saved no search direction."""
    if topic:
        return topic
    if preferences.topics:
        return " ".join(preferences.topics)[:150]
    candidates = []
    for row in audiences:
        if row["id"] not in preferences.audience_segment_ids:
            continue
        audience: Audience = typed(Audience, row["payload"])
        if audience.country != country:
            continue
        keyword = next(
            (
                word
                for word in audience.keywords
                if 1 <= len(word) <= 150
                and word == word.strip()
                and not any(ord(char) < 32 or ord(char) == 127 for char in word)
            ),
            None,
        )
        if keyword:
            candidates.append((bool(audience.nace_prefixes), str(row["id"]), keyword))
    return min(candidates)[2] if candidates else ""


def discovery_request(
    repo: Repository,
    cycle: dict[str, Any],
    preferences: EditorialProfile,
    source: dict[str, Any],
    audiences: list[dict[str, Any]],
) -> DiscoveryRequest:
    day = cycle["created_at"].astimezone(UTC).date()
    request = DiscoveryRequest(
        source_definition_id=UUID(str(source["source_definition_id"])),
        idempotency_key=f"organization:{cycle['id']}:{source['source_definition_id']}",
        since=day - timedelta(days=cycle["request"]["lookback_days"]),
        until=day,
        query=discovery_query(cycle["request"]["topic"], preferences, source["country"], audiences),
        max_pages=1,
        page_size=5,
    )
    previous = repo.all("ingestion_runs", idempotency_key=request.idempotency_key)
    if not previous:
        return request
    saved = previous[0]
    original: DiscoveryRequest = typed(DiscoveryRequest, saved["request"])
    allowed_queries = {request.query}
    if not cycle["request"]["topic"] and not preferences.topics:
        # Old interrupted cycles may already have captured the original blank search.
        allowed_queries.add("")
    if (
        saved["source_definition_id"] != request.source_definition_id
        or saved["mode"] != request.mode
        or original.model_dump(exclude={"query"}) != request.model_dump(exclude={"query"})
        or original.query not in allowed_queries
        or saved["input_hash"]
        != canonical_hash(original.model_dump(mode="json", exclude={"idempotency_key"}))
    ):
        raise ConflictError("Saved ingestion does not match this research cycle")
    return original


@lru_cache
def organization_metadata():
    meta = MetaData()
    meta.reflect(engine(), only=TABLES)
    return meta


def rows(repo: Repository, table: str, **filters) -> list[dict[str, Any]]:
    entity = organization_metadata().tables[table]
    query = select(entity)
    if "tenant_id" in entity.c:
        query = query.where(entity.c.tenant_id == repo.tenant_id)
    for key, value in filters.items():
        query = query.where(entity.c[key] == value)
    if "created_at" in entity.c:
        query = query.order_by(entity.c.created_at, entity.c.id)
    elif "started_at" in entity.c:
        query = query.order_by(entity.c.started_at, entity.c.id)
    return [dict(row) for row in repo.connection.execute(query).mappings()]


def one(repo: Repository, table: str, **filters) -> dict[str, Any]:
    found = rows(repo, table, **filters)
    if not found:
        raise LookupError("Organization record not found")
    return found[0]


def registry(repo: Repository) -> AgentRegistry:
    return AgentRegistry(
        skills=[AgentSkill.model_validate(row) for row in rows(repo, "organization_skills")]
    )


def profile(repo: Repository, influencer_id: UUID) -> dict[str, Any]:
    creator = influencer(repo, influencer_id)
    saved = rows(repo, "organization_profiles", influencer_id=influencer_id)
    latest = max(saved, key=lambda row: row["version"]) if saved else None
    audiences = repo.all("audience_segments")
    policies = repo.all("mission_editorial_policies", mission_id=creator.mission_id)
    templates = []
    for mission in repo.all("missions"):
        candidates = repo.all("mission_editorial_policies", mission_id=mission["id"])
        if candidates and mission["id"] != creator.mission_id:
            latest_policy = max(candidates, key=lambda item: item["version"])
            templates.append(
                {
                    "mission_id": mission["id"],
                    "policy_id": latest_policy["id"],
                    "name": mission["name"],
                }
            )
    # Existing seeded editorial missions already carry source/audience policy. New categories
    # never imply support for an unrelated source connector or geography.
    default_category = creator.category_id or ("business" if policies else "lifestyle")
    payload = (
        typed(EditorialProfile, latest["payload"])
        if latest
        else EditorialProfile(
            category_ids=[default_category],
            audience_segment_ids=[row["id"] for row in audiences] if policies else [],
            geography=(
                [creator.target_country]
                if creator.target_country
                else sorted({row["payload"]["country"] for row in audiences})
                if policies
                else []
            ),
        )
    )
    definitions = repo.all("source_definitions")
    coverage = [
        {
            "category_id": item["category_id"],
            "source_definition_id": source["id"],
            "source": source["source_key"],
            "country": source["country"],
            "enabled": source["enabled"] and source["access_policy"] == "PUBLIC_API",
        }
        for item in rows(repo, "organization_source_coverage")
        for source in definitions
        if source["connector"] == item["connector"] and source["country"] == item["country"]
    ]
    coverage.sort(key=lambda item: (item["category_id"], item["country"], item["source"]))
    default_id = repo.connection.execute(
        text("SELECT organization_research_default(:iid)"), {"iid": influencer_id}
    ).scalar_one()
    reviewed_default = (
        one(repo, "organization_research_defaults", id=default_id) if default_id else None
    )
    return {
        "schema_version": 1,
        "id": latest["id"] if latest else None,
        "version": latest["version"] if latest else 0,
        "influencer_id": influencer_id,
        "mission_id": creator.mission_id,
        "profile": payload.model_dump(mode="json", exclude_none=True),
        "intent": _profile_intent(latest),
        "coverage": coverage,
        "audiences": audiences,
        "mission_policy_ready": bool(policies),
        "policy_templates": templates,
        "research_default": {
            "ready": reviewed_default is not None,
            "binding_id": default_id,
            "country": reviewed_default["country"] if reviewed_default else None,
            "reason": None
            if reviewed_default
            else "No unique current compatible administrator-approved default is available.",
        },
    }


def _profile_intent(preferences: dict[str, Any] | None, request=None) -> dict[str, Any] | None:
    if preferences is None:
        return None
    request = request or {}
    mode = request.get("creation_mode", preferences["payload"].get("creation_mode"))
    output_format = request.get(
        "preferred_output_format", preferences["payload"].get("preferred_output_format")
    )
    if mode is None and output_format is None:
        return None
    return ProductionIntent(
        creation_mode=mode,
        preferred_output_format=output_format,
        profile_id=preferences["id"],
        profile_version=preferences["version"],
    ).model_dump(mode="json")


def save_profile(repo: Repository, influencer_id: UUID, request: SaveProfile) -> dict[str, Any]:
    creator = influencer(repo, influencer_id)
    repo.connection.execute(
        text("SELECT organization_profile(:iid,:mid,:version,CAST(:payload AS jsonb))"),
        {
            "iid": influencer_id,
            "mid": creator.mission_id,
            "version": request.expected_version,
            "payload": request.profile.model_dump_json(exclude_none=True),
        },
    )
    return profile(repo, influencer_id)


def configure_research_default(repo: Repository, request: ConfigureResearchDefault):
    repo.require("ADMIN")
    default_id = repo.connection.execute(
        text(
            "SELECT organization_configure_default(:cat,:country,:mid,:pid,CAST(:audiences AS jsonb),:version,:enabled)"
        ),
        {
            "cat": request.category_id,
            "country": request.country,
            "mid": request.template_mission_id,
            "pid": request.template_policy_id,
            "audiences": json.dumps([str(value) for value in request.audience_segment_ids]),
            "version": request.expected_version,
            "enabled": request.enabled,
        },
    ).scalar_one()
    return one(repo, "organization_research_defaults", id=default_id)


def adopt_policy(repo: Repository, influencer_id: UUID, request: AdoptResearchPolicy):
    repo.require("ADMIN")
    current = profile(repo, influencer_id)
    if current["version"] != request.expected_profile_version:
        raise ConflictError("Editorial preferences changed; reload before enabling research")
    if current["id"] is None:
        current = save_profile(
            repo,
            influencer_id,
            SaveProfile(expected_version=0, profile=typed(EditorialProfile, current["profile"])),
        )
    repo.connection.execute(
        text("SELECT organization_adopt_policy(:iid,:mid,:policy,:version)"),
        {
            "iid": influencer_id,
            "mid": request.template_mission_id,
            "policy": request.template_policy_id,
            "version": current["version"],
        },
    )
    return profile(repo, influencer_id)


def cycle_request_payload(request: ResearchRequest) -> dict[str, Any]:
    payload = request.model_dump(mode="json", exclude={"idempotency_key"}, exclude_none=True)
    if request.creation_mode is not None:
        # Creation intent never grants model spending or alternate proposal selection.
        payload.setdefault("execution_mode", "DETERMINISTIC")
    return payload


def create_cycle(tenant, token, request: ResearchRequest, correlation_id):
    with transaction(tenant, token) as repo:
        repo.require("OPERATOR")
        # Serialize first profile creation and cycle replay before reading defaults.
        repo.connection.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": f"organization-profile:{tenant}:{request.influencer_id}"},
        )
        current = profile(repo, request.influencer_id)
        existing = rows(repo, "organization_cycles", idempotency_key=request.idempotency_key)
        if not existing and request.creation_mode is not None:
            if current["version"] != request.expected_profile_version:
                raise ConflictError("Editorial preferences changed; reload before creating content")
            if (
                current["profile"].get("creation_mode") != request.creation_mode
                or current["profile"].get("preferred_output_format")
                != request.preferred_output_format
            ):
                raise ConflictError(
                    "Save this creation mode and output choice before creating content"
                )
        if not existing and current["research_default"]["ready"]:
            repo.connection.execute(
                text("SELECT organization_apply_default(:iid,:binding)"),
                {
                    "iid": request.influencer_id,
                    "binding": current["research_default"]["binding_id"],
                },
            )
            current = profile(repo, request.influencer_id)
        if current["id"] is None:
            current = save_profile(
                repo,
                request.influencer_id,
                SaveProfile(
                    expected_version=0, profile=typed(EditorialProfile, current["profile"])
                ),
            )
        cycle_id = repo.connection.execute(
            text(
                "SELECT organization_create_cycle(:pid,:key,CAST(:payload AS jsonb),:correlation)"
            ),
            {
                "pid": current["id"],
                "key": request.idempotency_key,
                "payload": json.dumps(cycle_request_payload(request)),
                "correlation": correlation_id,
            },
        ).scalar_one()
        return cycle_detail(repo, cycle_id)


def workflow_intents(repo: Repository, workflow_ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
    """Resolve the immutable cycle behind a workflow, never its influencer's latest choice."""
    if not workflow_ids:
        return {}
    found = repo.connection.execute(
        text(
            "SELECT binding.workflow_run_id, cycle.profile_id, preferences.version AS profile_version, "
            "COALESCE(cycle.request->>'creation_mode', preferences.payload->>'creation_mode') AS creation_mode, "
            "COALESCE(cycle.request->>'preferred_output_format', preferences.payload->>'preferred_output_format') AS preferred_output_format "
            "FROM organization_proposal_workflows binding "
            "JOIN organization_proposals proposal ON proposal.tenant_id=binding.tenant_id "
            "AND proposal.id=binding.proposal_id "
            "JOIN organization_cycles cycle ON cycle.tenant_id=proposal.tenant_id "
            "AND cycle.id=proposal.cycle_id "
            "JOIN organization_profiles preferences ON preferences.tenant_id=cycle.tenant_id "
            "AND preferences.id=cycle.profile_id "
            "WHERE binding.tenant_id=:tenant AND binding.workflow_run_id=ANY(:ids)"
        ),
        {"tenant": repo.tenant_id, "ids": workflow_ids},
    ).mappings()
    return {
        row["workflow_run_id"]: ProductionIntent(
            profile_id=row["profile_id"],
            profile_version=row["profile_version"],
            creation_mode=row["creation_mode"],
            preferred_output_format=row["preferred_output_format"],
        ).model_dump(mode="json")
        for row in found
        if row["creation_mode"] is not None and row["preferred_output_format"] is not None
    }


def cycle_detail(repo: Repository, cycle_id: UUID):
    cycle = one(repo, "organization_cycles", id=cycle_id)
    cycle["intent"] = _profile_intent(
        one(repo, "organization_profiles", id=cycle["profile_id"]), cycle["request"]
    )
    proposals = rows(repo, "organization_proposals", cycle_id=cycle_id)
    for proposal in proposals:
        proposal["payload"] = typed(ProposalPayload, proposal["payload"]).model_dump(mode="json")
        linked = rows(repo, "organization_proposal_workflows", proposal_id=proposal["id"])
        proposal["workflow_run_id"] = linked[0]["workflow_run_id"] if linked else None
    attempts = rows(repo, "organization_attempts", cycle_id=cycle_id)
    for attempt in attempts:
        results = rows(repo, "organization_attempt_results", attempt_id=attempt["id"])
        attempt["result"] = results[0] if results else None
    links = rows(repo, "organization_ingestions", cycle_id=cycle_id)
    return {
        "schema_version": 1,
        "cycle": cycle,
        "proposals": proposals,
        "attempts": attempts,
        "ingestions": [repo.one("ingestion_runs", id=row["ingestion_id"]) for row in links],
        "audit": rows(repo, "organization_audit", cycle_id=cycle_id),
    }


def measured_usage(costs: list[dict[str, Any]]) -> dict[str, Any]:
    """A missing provider receipt is unknown, never a zero-cost successful outcome."""
    known_tokens = all(
        row["input_tokens"] is not None and row["output_tokens"] is not None for row in costs
    )
    known_cost = all(row["cost"] is not None for row in costs)
    return {
        "model_tokens": sum(row["input_tokens"] + row["output_tokens"] for row in costs)
        if known_tokens
        else None,
        "model_cost": float(sum(row["cost"] for row in costs)) if known_cost else None,
        "usage_scope": "RESEARCH_AND_LINKED_WORKFLOW_COST_EVENTS",
        "usage_currency": "USD",
    }


def dashboard(repo: Repository):
    cycles = rows(repo, "organization_cycles")
    proposals = rows(repo, "organization_proposals")
    attempts = rows(repo, "organization_attempts")
    outcomes = rows(repo, "organization_attempt_results")
    complete = [row for row in cycles if row["state"] == "COMPLETED"]
    durations = [
        (row["ended_at"] - row["started_at"]).total_seconds() * 1000
        for row in complete
        if row["started_at"] and row["ended_at"]
    ]
    assessed = [row for row in proposals if row["status"] != "NEEDS_INPUT"]
    verified = sum(row["status"] == "VERIFIED" for row in assessed)
    evidence_passes = sum(row["payload"]["verification"] == "VERIFIED" for row in assessed)
    ingestions = [
        repo.one("ingestion_runs", id=row["ingestion_id"])
        for row in rows(repo, "organization_ingestions")
    ]
    links = rows(repo, "organization_proposal_workflows")
    workflows = [repo.one("workflow_runs", id=row["workflow_run_id"]) for row in links]
    costs = [
        event
        for workflow in workflows
        for event in repo.all("cost_events", workflow_run_id=workflow["id"])
    ]
    usage = measured_usage(costs)
    settings = get_settings()
    policies = repo.all("text_ai_policies")
    policy = (
        typed(TextAIPolicy, max(policies, key=lambda item: item["version"])["payload"])
        if policies
        else None
    )
    daily_attempts = [
        item
        for item in repo.all("text_ai_attempts")
        if item["started_at"].astimezone(UTC).date() == datetime.now(UTC).date()
    ]
    held_budget = sum(Decimal(str(item["expected_max_cost"])) for item in daily_attempts)
    writing_ready = bool(
        not settings.ai_mock_mode
        and settings.openai_api_key
        and policy
        and policy.enabled
        and policy.expires_at > datetime.now(UTC)
        and held_budget < Decimal(policy.per_day_usd)
        and len(daily_attempts) < policy.max_calls_per_day
    )
    revoked = {item["connection_id"] for item in repo.all("social_revocations")}
    connected = any(item["id"] not in revoked for item in repo.all("social_connections"))
    try:
        service_token(repo.tenant_id)
        ingestion_ready = True
    except PermissionError:
        ingestion_ready = False
    return {
        "schema_version": 1,
        "registry": registry(repo).model_dump(mode="json"),
        "cycles": sorted(cycles, key=lambda row: row["created_at"], reverse=True)[:30],
        "metrics": {
            "completed_cycles": len(complete),
            "cycle_latency_ms": sum(durations) / len(durations) if durations else None,
            "needs_input_cycles": sum(row["state"] == "NEEDS_INPUT" for row in cycles),
            "proposals": len(proposals),
            "verified_proposals": verified,
            "blocked_proposals": sum(row["status"] == "BLOCKED" for row in proposals),
            "evidence_pass_rate": evidence_passes / len(assessed) if assessed else None,
            "documents_fetched": sum(
                row["counters"].get("documents_fetched", 0) for row in ingestions
            ),
            "ingestion_failures": sum(row["status"] == "FAILED" for row in ingestions),
            "ingestion_retries": sum(row["counters"].get("retries", 0) for row in ingestions),
            "skill_attempts": len(attempts),
            "skill_failures": sum(row["status"] == "FAILED" for row in outcomes),
            "drafts_created": len(workflows),
            "awaiting_approval": sum(row["state"] == "AWAITING_APPROVAL" for row in workflows),
            "model_tokens": usage["model_tokens"],
            "model_cost": usage["model_cost"],
            "render_pass_rate": None,
            "verified_posts": None,
            "unknown_outcomes": None,
            "verified_observations": None,
            "engagement_rate": None,
        },
        "dependencies": [
            {
                "id": "official_research",
                "ready": ingestion_ready,
                "action": "Configure the tenant's trusted source identity",
            },
            {
                "id": "grounded_writing",
                "ready": writing_ready,
                "action": "Real drafting requires configured credentials, a current enabled policy and remaining reserved daily budget; exact reservations are rechecked before execution",
            },
            {
                "id": "social_connection",
                "ready": settings.social_connect_enabled,
                "action": "Connect an authorized social account after platform app approval",
            },
            {
                "id": "social_posting",
                "ready": settings.social_publish_enabled and connected,
                "action": "Review exact content and authorize each post",
            },
        ],
        "usage_scope": usage["usage_scope"],
        "usage_currency": usage["usage_currency"],
        "notice": "Operational counts cover saved research cycles and linked workflow cost events. Unmeasured platform outcomes and unresolved costs remain unknown. No viral score is inferred.",
    }


class ResearchRunner:
    def __init__(self, tenant: UUID, token: str, ingestion_factory: Callable | None = None):
        self.tenant, self.token = UUID(str(tenant)), token
        self.ingestion_factory = ingestion_factory or (lambda: IngestionRunner(self.tenant))
        self.check_identity = ingestion_factory is None

    def _transition(self, cycle_id, state, error=None):
        with transaction(self.tenant, self.token) as repo:
            repo.connection.execute(
                text("SELECT organization_transition(:id,:state,:error)"),
                {"id": cycle_id, "state": state, "error": error},
            )

    def _step(self, cycle_id, key, skill, inputs, action):
        with transaction(self.tenant, self.token) as repo:
            attempts = rows(repo, "organization_attempts", cycle_id=cycle_id, step_key=key)
            latest = max(attempts, key=lambda row: row["attempt"]) if attempts else None
            exhausted = bool(
                latest
                and latest["attempt"] >= 3
                and not rows(repo, "organization_attempt_results", attempt_id=latest["id"])
            )
            if exhausted:
                assert latest is not None
                repo.connection.execute(
                    text(
                        "SELECT organization_finish_attempt(:aid,'FAILED','{}'::jsonb,'INTERRUPTION_LIMIT',false)"
                    ),
                    {"aid": latest["id"]},
                )
        if exhausted:
            self._transition(cycle_id, "FAILED", "INTERRUPTION_LIMIT")
            raise ConflictError("Research interruption limit reached; start a new search")
        with transaction(self.tenant, self.token) as repo:
            aid = repo.connection.execute(
                text("SELECT organization_attempt(:id,:step,:skill,:digest)"),
                {"id": cycle_id, "step": key, "skill": skill, "digest": canonical_hash(inputs)},
            ).scalar_one()
            saved = rows(repo, "organization_attempt_results", attempt_id=aid)
            if saved and saved[0]["status"] == "SUCCEEDED":
                return skill_output(skill, saved[0]["output"])
        try:
            output = skill_output(skill, action())
        except Exception as exc:
            retryable = isinstance(exc, (SourceUnavailable, ConflictError)) and not isinstance(
                exc, NormalizationConflict
            )
            with transaction(self.tenant, self.token) as repo:
                repo.connection.execute(
                    text(
                        "SELECT organization_finish_attempt(:aid,'FAILED','{}'::jsonb,:category,:retry)"
                    ),
                    {"aid": aid, "category": type(exc).__name__, "retry": retryable},
                )
                result = one(repo, "organization_attempt_results", attempt_id=aid)
            self._transition(
                cycle_id, "RETRY_WAIT" if result["retryable"] else "FAILED", type(exc).__name__
            )
            log.warning(
                "organization_step_failed",
                extra={
                    "tenant_id": str(self.tenant),
                    "organization_cycle_id": str(cycle_id),
                    "skill_run_id": str(aid),
                    "error_category": type(exc).__name__,
                },
            )
            raise
        with transaction(self.tenant, self.token) as repo:
            repo.connection.execute(
                text("SELECT organization_finish_attempt(:aid,'SUCCEEDED',CAST(:output AS jsonb))"),
                {"aid": aid, "output": json.dumps(output, default=str)},
            )
        return output

    def _need(self, cycle_id, category, reason):
        with transaction(self.tenant, self.token) as repo:
            repo.connection.execute(
                text("SELECT organization_need_input(:id,:cat,:reason)"),
                {"id": cycle_id, "cat": category, "reason": reason},
            )

    def execute(self, cycle_id: UUID):
        with engine().connect() as lock:
            with lock.begin():
                repo = Repository(lock, self.tenant, self.token)
                repo.require("OPERATOR")
                cycle = one(repo, "organization_cycles", id=cycle_id)
                key = f"organization-cycle:{self.tenant}:{cycle_id}"
                acquired = lock.execute(
                    text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), {"key": key}
                ).scalar_one()
            if not acquired:
                raise ConflictError("Research is already running")
            try:
                if cycle["state"] in ("COMPLETED", "NEEDS_INPUT", "FAILED"):
                    with transaction(self.tenant, self.token) as repo:
                        return cycle_detail(repo, cycle_id)
                self._transition(cycle_id, "RUNNING")
                return self._execute(cycle_id)
            finally:
                with lock.begin():
                    lock.execute(
                        text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), {"key": key}
                    )

    def _execute(self, cycle_id):
        with transaction(self.tenant, self.token) as repo:
            cycle = one(repo, "organization_cycles", id=cycle_id)
            saved = one(repo, "organization_profiles", id=cycle["profile_id"])
            preferences = typed(EditorialProfile, saved["payload"])
            current = profile(repo, cycle["influencer_id"])
            available = current["coverage"]
        if current["id"] != saved["id"]:
            for category in preferences.category_ids:
                self._need(cycle_id, category, "PROFILE_CHANGED")
            self._transition(cycle_id, "NEEDS_INPUT")
            with transaction(self.tenant, self.token) as repo:
                return cycle_detail(repo, cycle_id)

        def plan():
            selected: list[dict[str, Any]]
            if current["id"] != saved["id"]:
                reasons = [(cat, "PROFILE_CHANGED") for cat in preferences.category_ids]
                selected = []
            else:
                selected, reasons = [], []
                for category in preferences.category_ids:
                    covered = [
                        item
                        for item in available
                        if item["category_id"] == category and item["enabled"]
                    ]
                    eligible = [
                        item
                        for item in covered
                        if not preferences.geography or item["country"] in preferences.geography
                    ]
                    reason = (
                        "SOURCE_COVERAGE"
                        if not covered
                        else "GEOGRAPHY"
                        if not eligible
                        else "MISSION_POLICY"
                        if not current["mission_policy_ready"]
                        else "AUDIENCE"
                        if not preferences.audience_segment_ids
                        else None
                    )
                    if reason:
                        reasons.append((category, reason))
                    else:
                        selected.extend(eligible)
                if selected and self.check_identity:
                    try:
                        service_token(self.tenant)
                    except PermissionError:
                        reasons.extend(
                            (cat, "INGESTION_IDENTITY")
                            for cat in preferences.category_ids
                            if any(item["category_id"] == cat for item in selected)
                        )
                        selected = []
            for category, reason in reasons:
                self._need(cycle_id, category, reason)
            return {"schema_version": 1, "sources": selected, "input_requests": len(reasons)}

        planned = self._step(
            cycle_id, "plan", "supervisor.plan", {"profile": str(saved["id"])}, plan
        )
        # Source IDs are rechecked against persisted coverage in organization_link_ingestion;
        # cached supervisor output carries no authority to contact arbitrary URLs.
        for source in planned["sources"][:2]:
            sid = UUID(str(source["source_definition_id"]))

            def discover(sid=sid, source=source):
                with transaction(self.tenant, self.token) as repo:
                    request = discovery_request(
                        repo, cycle, preferences, source, current["audiences"]
                    )
                ingestion = create_ingestion(
                    self.tenant, self.token, request, cycle["correlation_id"]
                )
                with transaction(self.tenant, self.token) as repo:
                    repo.connection.execute(
                        text("SELECT organization_link_ingestion(:cid,:iid)"),
                        {"cid": cycle_id, "iid": ingestion["id"]},
                    )
                result = self.ingestion_factory().execute(ingestion["id"])
                return {
                    "schema_version": 1,
                    "ingestion_id": str(result["id"]),
                    "status": result["status"],
                }

            try:
                self._step(
                    cycle_id,
                    f"source:{sid}",
                    "research.discover",
                    {"source": str(sid), "request": cycle["request"], "profile": str(saved["id"])},
                    discover,
                )
            except PermissionError:
                # No secrets or raw transport messages are exposed. This is a configuration
                # failure, not a prompt inviting an LLM to fabricate an alternative source.
                with transaction(self.tenant, self.token) as repo:
                    return cycle_detail(repo, cycle_id)
            except (SourceUnavailable, ConflictError):
                with transaction(self.tenant, self.token) as repo:
                    return cycle_detail(repo, cycle_id)

        def select_stories():
            with transaction(self.tenant, self.token) as repo:
                candidates = (
                    repo.connection.execute(
                        text(
                            "SELECT DISTINCT o.id FROM organization_ingestions i JOIN source_observations ob "
                            "ON ob.tenant_id=i.tenant_id AND ob.ingestion_run_id=i.ingestion_id "
                            "JOIN source_snapshots s ON s.tenant_id=ob.tenant_id AND s.raw_document_id=ob.raw_document_id "
                            "JOIN source_links l ON l.tenant_id=s.tenant_id AND l.source_snapshot_id=s.id "
                            "JOIN opportunities o ON o.tenant_id=l.tenant_id AND o.id=l.opportunity_id "
                            "WHERE i.tenant_id=:tenant AND i.cycle_id=:cid ORDER BY o.id LIMIT 20"
                        ),
                        {"tenant": self.tenant, "cid": cycle_id},
                    )
                    .scalars()
                    .all()
                )
                decisions = []
                for oid in candidates:
                    opportunity = repo.one("opportunities", id=oid)
                    existing = rows(
                        repo,
                        "organization_proposals",
                        cycle_id=cycle_id,
                        opportunity_version_id=opportunity["current_version_id"],
                    )
                    if existing:
                        continue
                    evaluated = evaluate(repo, opportunity, cycle["mission_id"])
                    eligible = [
                        item
                        for item in evaluated
                        if item["audience_segment"]["id"] in preferences.audience_segment_ids
                    ]
                    if eligible:
                        decisions.append(min(eligible, key=editorial_rank))
                return {
                    "schema_version": 1,
                    "decisions": [
                        {
                            "decision_id": str(item["decision"]["id"]),
                            "score": item["score"]["payload"]["final_score"],
                        }
                        for item in sorted(decisions, key=editorial_rank)[
                            : cycle["request"]["max_stories"]
                        ]
                    ],
                }

        selected = self._step(
            cycle_id, "select", "editor.select", {"profile": str(saved["id"])}, select_stories
        )

        def validate():
            with transaction(self.tenant, self.token) as repo:
                for decision in selected["decisions"]:
                    # Coverage is relationally checked by SQL against each supporting source.
                    for category in preferences.category_ids:
                        if any(item["category_id"] == category for item in planned["sources"]):
                            repo.connection.execute(
                                text("SELECT organization_propose(:cid,:eid,:cat)"),
                                {
                                    "cid": cycle_id,
                                    "eid": UUID(decision["decision_id"]),
                                    "cat": category,
                                },
                            )
                            break
                return {
                    "schema_version": 1,
                    "proposal_count": len(rows(repo, "organization_proposals", cycle_id=cycle_id)),
                }

        self._step(
            cycle_id, "validate", "validator.evidence", {"profile": str(saved["id"])}, validate
        )
        with transaction(self.tenant, self.token) as repo:
            proposals = rows(repo, "organization_proposals", cycle_id=cycle_id)
        if not proposals:
            self._need(cycle_id, preferences.category_ids[0], "NO_MATCH")
            outcome = "NEEDS_INPUT"
        else:
            outcome = (
                "NEEDS_INPUT"
                if all(row["status"] == "NEEDS_INPUT" for row in proposals)
                else "COMPLETED"
            )
        self._transition(cycle_id, outcome)
        with transaction(self.tenant, self.token) as repo:
            return cycle_detail(repo, cycle_id)


def create_proposal_workflow(tenant, token, proposal_id, correlation_id):
    with engine().connect() as lock:
        with lock.begin():
            repo = Repository(lock, tenant, token)
            repo.require("OPERATOR")
            proposal = one(repo, "organization_proposals", id=proposal_id)
            cycle = one(repo, "organization_cycles", id=proposal["cycle_id"])
            # This connection serializes execution of the exact proposal. The
            # creation/binding transaction uses another connection and owns the
            # profile lock there; sharing that key would self-deadlock A -> B.
            key = f"organization-proposal-workflow:{tenant}:{proposal_id}"
            acquired = lock.execute(
                text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), {"key": key}
            ).scalar_one()
        if not acquired:
            raise ConflictError("This selected story is already being prepared; retry")
        try:
            with transaction(tenant, token) as repo:
                existing = rows(repo, "organization_proposal_workflows", proposal_id=proposal_id)
                if existing:
                    return Runner(tenant, token).execute(existing[0]["workflow_run_id"])
                current = profile(repo, cycle["influencer_id"])
                if current["id"] != cycle["profile_id"]:
                    raise ConflictError("Influencer preferences changed; find fresh stories")
                if proposal["status"] != "VERIFIED" or proposal["expires_at"] <= datetime.now(UTC):
                    raise ConflictError("This story needs fresh verified evidence before drafting")
                version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])
                opportunity = repo.one("opportunities", id=version["opportunity_id"])
                if opportunity["current_version_id"] != version["id"]:
                    raise ConflictError("Opportunity changed; find fresh stories")

            def bind_proposal(repo, run):
                repo.connection.execute(
                    text("SELECT organization_bind_workflow(:pid,:rid)"),
                    {"pid": proposal_id, "rid": run["id"]},
                )

            run = start_opportunity_workflow(
                tenant,
                token,
                opportunity["id"],
                OpportunityWorkflowRequest(
                    influencer_id=cycle["influencer_id"],
                    mission_id=cycle["mission_id"],
                    audience_segment_id=proposal["audience_segment_id"],
                    idempotency_key=f"organization-proposal:{proposal_id}",
                ),
                correlation_id,
                expected_version_id=proposal["opportunity_version_id"],
                expected_decision_id=proposal["editorial_decision_id"],
                execute=False,
                after_create=bind_proposal,
            )
            return Runner(tenant, token).execute(run["id"])
        finally:
            with lock.begin():
                lock.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), {"key": key}
                )
