"""Private owned character candidates, paid reservation and exact human identity review."""

from pathlib import Path

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0037_character_references.sql").read_text(encoding="utf-8")
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
