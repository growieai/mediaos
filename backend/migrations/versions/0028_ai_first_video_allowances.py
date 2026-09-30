"""Allowance-aware video planning and definite pre-submission recovery."""

from pathlib import Path

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0028_ai_first_video_allowances.sql").read_text(
                encoding="utf-8"
            )
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
