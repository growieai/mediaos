"""Read immutable accounting purpose; a UI preference is never entitlement authority."""

from uuid import UUID

from sqlalchemy import text

from app.db.repository import Repository


def workflow_output_purposes(repo: Repository, workflow_ids: list[UUID]) -> dict[UUID, str]:
    if not workflow_ids:
        return {}
    rows = repo.connection.execute(
        text(
            "SELECT workflow_run_id,purpose FROM workflow_output_purposes "
            "WHERE tenant_id=:tenant AND workflow_run_id=ANY(:ids)"
        ),
        {"tenant": repo.tenant_id, "ids": workflow_ids},
    ).mappings()
    return {row["workflow_run_id"]: row["purpose"] for row in rows}
