"""Bounded queue drain, manually invoked; no scheduler or provider enablement."""

import argparse
import json
from uuid import UUID

from sqlalchemy import text

from app.config import get_settings
from app.db.repository import transaction
from app.organization.service import ResearchRunner


def drain(tenant: UUID, token: str, limit: int = 5) -> dict[str, int]:
    if not 1 <= limit <= 10:
        raise ValueError("Worker batch must be between one and ten cycles")
    with transaction(tenant, token) as repo:
        repo.require("OPERATOR")
        ids = (
            repo.connection.execute(
                text(
                    "SELECT id FROM organization_cycles WHERE tenant_id=:tenant "
                    "AND state IN ('QUEUED','RUNNING','RETRY_WAIT') "
                    "AND (retry_at IS NULL OR retry_at<=clock_timestamp()) "
                    "ORDER BY created_at,id LIMIT :limit"
                ),
                {"tenant": tenant, "limit": limit},
            )
            .scalars()
            .all()
        )
    outcomes: dict[str, int] = {}
    for cycle_id in ids:
        try:
            state = ResearchRunner(tenant, token).execute(cycle_id)["cycle"]["state"]
        except Exception:
            # Detailed sanitized failure and committed attempts remain in the audit/API.
            state = "FAILED_OR_BUSY"
        outcomes[state] = outcomes.get(state, 0) + 1
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    parser.add_argument("--limit", type=int, default=5)
    args = parser.parse_args()
    configured = getattr(get_settings(), "organization_tokens", None)
    identities = json.loads(configured.get_secret_value()) if configured else {}
    token = identities.get(str(args.tenant))
    if not isinstance(token, str) or not token:
        raise SystemExit("No server-side organization identity configured for this tenant")
    print(json.dumps(drain(args.tenant, token, args.limit)))


if __name__ == "__main__":
    main()
