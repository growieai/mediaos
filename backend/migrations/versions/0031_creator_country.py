"""Explicit creator country and character direction retain immutable creation lineage."""

from pathlib import Path

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0031_creator_country.sql").read_text(encoding="utf-8")
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
