"""Reviewed video authorship, evidence lineage and protected script approval."""

from pathlib import Path

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute((Path(__file__).parent / "0026_video_plans.sql").read_text(encoding="utf-8"))


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
