"""Bounded official-story orchestration; every retry reuses its persisted free cycle."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.billing.allowances import video_allowance
from app.billing.purposes import workflow_output_purposes
from app.billing.schemas import BillingSummary
from app.db.repository import Repository, engine, transaction
from app.models.schemas import ProductionIntent, RunResponse
from app.organization.schemas import (
    ResearchCycleDetail,
    StoryBlocker,
    StoryGenerationRequest,
    StoryGenerationResult,
    StoryResearchRequest,
)
from app.organization.service import (
    ResearchRunner,
    create_cycle,
    create_proposal_workflow,
    cycle_detail,
    profile,
)
from app.services.workflows import ConflictError, SkillFailed, typed

INPUT_BLOCKERS: dict[str, tuple[str, Any]] = {
    "SOURCE_COVERAGE": (
        "Automatic official research is not available for this category. Add a trusted source or choose a category with configured coverage.",
        "ADD_SOURCE",
    ),
    "GEOGRAPHY": (
        "Official sources do not cover the selected geography. Use a supported geography or add a trusted source.",
        "ADD_SOURCE",
    ),
    "MISSION_POLICY": (
        "This creator needs an administrator-approved research policy before official discovery can run.",
        "CONFIGURE_RESEARCH",
    ),
    "AUDIENCE": (
        "This creator needs a reviewed audience segment for the configured source geography.",
        "CONFIGURE_RESEARCH",
    ),
    "INGESTION_IDENTITY": (
        "Official research needs the workspace's configured source identity. Ask an administrator to enable it.",
        "CONTACT_ADMIN",
    ),
    "NO_MATCH": (
        "This bounded search found no qualified story. Start a new search with another topic or add a trusted source.",
        "START_NEW_SEARCH",
    ),
    "PROFILE_CHANGED": (
        "Creator preferences changed after this search was saved. Start a new search using the current preferences.",
        "START_NEW_SEARCH",
    ),
}


def blocker(code: str, message: str, action: Any, retry_at=None) -> StoryBlocker:
    return StoryBlocker(code=code, message=message, action=action, retry_at=retry_at)


def carousel_blocker(repo: Repository, creator_id: UUID) -> StoryBlocker | None:
    # Read-only readiness; create_run still performs the authoritative atomic reservation.
    summary = BillingSummary.model_validate_json(
        json.dumps(repo.connection.execute(text("SELECT billing_summary()")).scalar_one())
    )
    if summary.status != "ENROLLED":
        return None
    slot = next((item for item in summary.influencers if item.influencer_id == creator_id), None)
    if slot is None or not slot.active:
        return blocker(
            "CREATOR_INACTIVE",
            "This creator has no active content allowance. Review its plan before starting a story.",
            "CHECK_PLAN",
        )
    if slot.carousel_limit is not None and slot.carousel_used >= slot.carousel_limit:
        return blocker(
            "CAROUSEL_LIMIT_REACHED",
            "This creator's carousel allowance is used. Review its plan or wait for the allowance to reset.",
            "CHECK_PLAN",
            slot.resets_at,
        )
    return None


def output_blocker(repo: Repository, cycle: dict) -> StoryBlocker | None:
    """Use the immutable explicit request, never a later influencer preference."""
    request = cycle["request"]
    if (
        request.get("preferred_output_format") == "VIDEO"
        and request.get("creation_mode") in {"AUTO", "CEO"}
        and request.get("execution_mode") == "DETERMINISTIC"
        and "expected_profile_version" in request
    ):
        allowance = video_allowance(repo, UUID(str(cycle["influencer_id"])))
        if allowance["can_plan"]:
            return None
        finding = next(iter(allowance["blockers"]), None)
        return blocker(
            finding["code"] if finding else "VIDEO_ALLOWANCE_UNAVAILABLE",
            finding["message"]
            if finding
            else "Review this creator's video allowance before research.",
            "CHECK_PLAN",
        )
    return carousel_blocker(repo, UUID(str(cycle["influencer_id"])))


def result(detail, *, status, selected=None, workflow=None, blockers=()) -> StoryGenerationResult:
    return StoryGenerationResult(
        status=status,
        intent=typed(ProductionIntent, detail["cycle"]["intent"])
        if detail["cycle"].get("intent")
        else None,
        cycle=ResearchCycleDetail.model_validate(detail),
        selected_proposal_id=selected,
        workflow=RunResponse.model_validate_json(
            json.dumps(
                {
                    **{key: workflow[key] for key in RunResponse.model_fields if key in workflow},
                    "production_intent": detail["cycle"].get("intent"),
                },
                default=str,
            )
        )
        if workflow
        else None,
        blockers=list(blockers),
    )


def research_result(detail) -> StoryGenerationResult | None:
    cycle = detail["cycle"]
    if cycle["state"] == "FAILED":
        return result(
            detail,
            status="FAILED",
            blockers=[
                blocker(
                    "RESEARCH_FAILED",
                    "Official research could not complete within its bounded attempts. Start a new search or ask an administrator to inspect the saved research audit.",
                    "START_NEW_SEARCH",
                )
            ],
        )
    if cycle["state"] == "RETRY_WAIT" and cycle["retry_at"] > datetime.now(UTC):
        return result(
            detail,
            status="RETRY_WAIT",
            blockers=[
                blocker(
                    "SOURCE_RETRY_WAIT",
                    "The official source is temporarily unavailable. Resume this same story after the saved retry time.",
                    "RETRY",
                    cycle["retry_at"],
                )
            ],
        )
    return None


def current_proposal(repo: Repository, proposal, cycle) -> bool:
    if proposal["status"] != "VERIFIED" or proposal["payload"]["next_action"] != "CREATE_DRAFT":
        return False
    if proposal["expires_at"] is None or proposal["expires_at"] <= datetime.now(UTC):
        return False
    version = repo.one("opportunity_versions", id=proposal["opportunity_version_id"])
    opportunity = repo.one("opportunities", id=version["opportunity_id"])
    decision = repo.one("editorial_decisions", id=proposal["editorial_decision_id"])
    score = repo.one("relevance_scores", id=decision["relevance_score_id"])
    policies = repo.all("mission_editorial_policies", mission_id=cycle["mission_id"])
    current = bool(
        opportunity["current_version_id"] == version["id"]
        and version["closing_date"] is not None
        and version["closing_date"] >= datetime.now(UTC).date()
        and decision["decision"] == "CREATE_CONTENT"
        and policies
        and score["policy_id"] == max(policies, key=lambda item: item["version"])["id"]
    )
    if not current or repo.all("verification_conflicts", opportunity_id=opportunity["id"]):
        return False
    if version["opening_date"] and version["opening_date"] > version["closing_date"]:
        return False
    hashes = version["payload"]["source_hashes"]
    if not hashes:
        return False
    policy = max(policies, key=lambda item: item["version"])
    sources = {}
    for source_id, checksum in hashes.items():
        found = repo.all("source_snapshots", id=UUID(source_id))
        if not found:
            return False
        source = found[0]
        if (
            source["is_fixture"]
            or source["verification_status"] != "VERIFIED"
            or source["checksum"] != checksum
        ):
            return False
        observations = repo.all("source_observations", raw_document_id=source["raw_document_id"])
        fresh_at = max(
            (row["fetched_at"] for row in observations if not row["is_fixture"]),
            default=source["captured_at"],
        )
        if fresh_at + timedelta(hours=policy["payload"]["freshness_hours"]) <= datetime.now(UTC):
            return False
        sources[source["id"]] = source
    facts = [
        row
        for row in repo.all("opportunity_facts", opportunity_id=opportunity["id"])
        if row["source_snapshot_id"] in sources
    ]
    return bool(facts) and all(
        fact["verification_status"] == "VERIFIED"
        and sources[fact["source_snapshot_id"]]["raw_content"][
            fact["span_start"] : fact["span_end"]
        ]
        == fact["statement"]
        for fact in facts
    )


def choose_proposal(repo: Repository, detail):
    # A committed binding wins over all later ranking/currentness changes on retries.
    linked = [item for item in detail["proposals"] if item["workflow_run_id"]]
    if linked:
        return linked[0]
    if profile(repo, detail["cycle"]["influencer_id"])["id"] != detail["cycle"]["profile_id"]:
        return None
    eligible = [
        item for item in detail["proposals"] if current_proposal(repo, item, detail["cycle"])
    ]
    return min(
        eligible,
        key=lambda item: (-(item["payload"]["score"] or 0), item["proposal_key"], str(item["id"])),
        default=None,
    )


def missing_proposal(detail, *, changed_profile=False) -> StoryGenerationResult:
    reasons = (
        {"PROFILE_CHANGED"}
        if changed_profile
        else {
            code
            for item in detail["proposals"]
            if item["status"] == "NEEDS_INPUT"
            for code in item["payload"]["reasons"]
            if code in INPUT_BLOCKERS
        }
    )
    blockers = [blocker(code, *INPUT_BLOCKERS[code]) for code in sorted(reasons)]
    if not blockers:
        blocked = any(item["status"] == "BLOCKED" for item in detail["proposals"])
        stale = any(item["status"] == "VERIFIED" for item in detail["proposals"])
        blockers = [
            blocker(
                "EVIDENCE_VALIDATION_BLOCKED"
                if blocked
                else "EVIDENCE_CHANGED"
                if stale
                else "NO_MATCH",
                "The saved sources did not pass evidence validation. Add a trusted source; recorded practice fixtures cannot become publishable evidence."
                if blocked
                else "The saved story's evidence or policy is no longer current. Start a new search."
                if stale
                else INPUT_BLOCKERS["NO_MATCH"][0],
                "ADD_SOURCE" if blocked else "START_NEW_SEARCH",
            )
        ]
    return result(detail, status="NEEDS_INPUT", blockers=blockers)


def workflow_result(detail, selected, workflow) -> StoryGenerationResult:
    state = workflow["state"]
    if state == "AWAITING_APPROVAL":
        return result(detail, status="READY_FOR_REVIEW", selected=selected, workflow=workflow)
    code, message, action, status = {
        "BLOCKED": (
            "CONTENT_BLOCKED",
            "The draft needs its saved evidence or QA findings resolved before approval.",
            "REVIEW_CONTENT",
            "NEEDS_INPUT",
        ),
        "REVISION_REQUIRED": (
            "CONTENT_REVISION_REQUIRED",
            "Revise the saved draft and run QA before requesting approval.",
            "REVIEW_CONTENT",
            "NEEDS_INPUT",
        ),
        "APPROVED": (
            "CONTENT_ALREADY_APPROVED",
            "This exact story was already approved. Open the existing story to continue.",
            "REVIEW_CONTENT",
            "NEEDS_INPUT",
        ),
        "FAILED": (
            "DRAFT_FAILED",
            "Draft preparation failed. Open the saved workflow and inspect its recorded failure before retrying.",
            "REVIEW_CONTENT",
            "FAILED",
        ),
    }.get(
        state,
        (
            "DRAFT_PENDING",
            "The saved draft is still being prepared. Resume this same story to continue.",
            "RETRY",
            "RETRY_WAIT",
        ),
    )
    return result(
        detail,
        status=status,
        selected=selected,
        workflow=workflow,
        blockers=[blocker(code, message, action)],
    )


def generate_story(
    tenant: UUID,
    token: str,
    request: StoryGenerationRequest,
    correlation_id: UUID,
    *,
    research_factory: Callable[[], ResearchRunner] | None = None,
) -> StoryGenerationResult:
    tenant = UUID(str(tenant))
    detail = create_cycle(
        tenant,
        token,
        StoryResearchRequest(
            influencer_id=request.creator_id,
            idempotency_key=request.idempotency_key,
            topic=request.topic,
            creation_mode=request.creation_mode,
            preferred_output_format=request.preferred_output_format,
            expected_profile_version=request.expected_profile_version,
        ),
        correlation_id,
    )
    cycle_id = detail["cycle"]["id"]
    key = f"organization-story:{tenant}:{cycle_id}"
    with engine().connect() as lock:
        with lock.begin():
            Repository(lock, tenant, token).require("OPERATOR")
            acquired = lock.execute(
                text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), {"key": key}
            ).scalar_one()
        if not acquired:
            return result(
                detail,
                status="RETRY_WAIT",
                blockers=[
                    blocker(
                        "STORY_RUNNING",
                        "This story is already being prepared. Resume the same request to retrieve its saved result.",
                        "RETRY",
                    )
                ],
            )
        try:
            return _generate_story(tenant, token, cycle_id, correlation_id, research_factory)
        finally:
            with lock.begin():
                lock.execute(
                    text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), {"key": key}
                )


def _generate_story(tenant, token, cycle_id, correlation_id, research_factory):
    with transaction(tenant, token) as repo:
        detail = cycle_detail(repo, cycle_id)
        existing = any(item["workflow_run_id"] for item in detail["proposals"])
        if not existing:
            limit = output_blocker(repo, detail["cycle"])
            if limit:
                return result(detail, status="NEEDS_INPUT", blockers=[limit])
    held = research_result(detail)
    if held and not existing:
        return held
    if not existing:
        try:
            runner = research_factory() if research_factory else ResearchRunner(tenant, token)
            detail = runner.execute(cycle_id)
        except Exception as exc:
            # The research runner persists bounded failures. Never expose transport bodies.
            with transaction(tenant, token) as repo:
                detail = cycle_detail(repo, cycle_id)
            held = research_result(detail)
            if held:
                return held
            if isinstance(exc, ConflictError):
                return result(
                    detail,
                    status="RETRY_WAIT",
                    blockers=[
                        blocker(
                            "RESEARCH_RUNNING",
                            "Research is already running. Resume this same story to retrieve its checkpoint.",
                            "RETRY",
                        )
                    ],
                )
            raise
        held = research_result(detail)
        if held:
            return held
    with transaction(tenant, token) as repo:
        selected = choose_proposal(repo, detail)
        changed = (
            profile(repo, detail["cycle"]["influencer_id"])["id"] != detail["cycle"]["profile_id"]
        )
    if selected is None:
        return missing_proposal(detail, changed_profile=changed)
    try:
        workflow = create_proposal_workflow(tenant, token, selected["id"], correlation_id)
    except (ConflictError, SkillFailed, DBAPIError) as exc:
        if isinstance(exc, DBAPIError) and getattr(exc.orig, "sqlstate", "") not in {
            "23505",
            "23514",
        }:
            raise
        with transaction(tenant, token) as repo:
            detail = cycle_detail(repo, cycle_id)
            pinned = next((item for item in detail["proposals"] if item["workflow_run_id"]), None)
            if pinned:
                workflow = repo.one("workflow_runs", id=pinned["workflow_run_id"])
                workflow["output_purpose"] = workflow_output_purposes(repo, [workflow["id"]]).get(
                    workflow["id"]
                )
                if workflow["state"] == "SOURCE_CAPTURED":
                    limit = output_blocker(repo, detail["cycle"])
                    if limit:
                        return result(
                            detail,
                            status="NEEDS_INPUT",
                            selected=pinned["id"],
                            workflow=workflow,
                            blockers=[limit],
                        )
                return workflow_result(detail, pinned["id"], workflow)
            limit = output_blocker(repo, detail["cycle"])
        return result(
            detail,
            status="NEEDS_INPUT",
            blockers=[
                limit
                or blocker(
                    "DRAFT_NOT_CURRENT",
                    "The selected story could not pass the current source, profile, or workflow guard. Start a new search before drafting.",
                    "START_NEW_SEARCH",
                )
            ],
        )
    with transaction(tenant, token) as repo:
        workflow["output_purpose"] = workflow_output_purposes(repo, [workflow["id"]]).get(
            workflow["id"]
        )
        return workflow_result(cycle_detail(repo, cycle_id), selected["id"], workflow)
