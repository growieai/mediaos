"""Reviewed story cutaways share the existing media spend and approval boundaries."""

from pathlib import Path

from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0034_generated_visuals.sql").read_text(encoding="utf-8")
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
