"""Explicit fictional-character presentation and compatible curated voices."""

from pathlib import Path

from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0036_character_presentation.sql").read_text(encoding="utf-8")
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
