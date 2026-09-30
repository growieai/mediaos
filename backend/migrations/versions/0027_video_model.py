"""Opt-in video model attempts sharing the existing text-model spend policy."""

from pathlib import Path

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute((Path(__file__).parent / "0027_video_model.sql").read_text(encoding="utf-8"))


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
