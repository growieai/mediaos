"""Separate customer offers from private provider reservations and operational access."""

from pathlib import Path

from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade():
    with op.get_bind().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            (Path(__file__).parent / "0038_customer_price_boundary.sql").read_text(encoding="utf-8")
        )


def downgrade():
    raise RuntimeError("Restore a coordinated backup; destructive downgrade disabled")
