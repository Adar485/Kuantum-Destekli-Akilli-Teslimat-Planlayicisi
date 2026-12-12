"""Province selection and safe vehicle/job deletion without losing plan references."""

from alembic import op
import sqlalchemy as sa

revision = "0006_operations_updates"
down_revision = "0005_registration_requests"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("orders", sa.Column("city", sa.Text(), nullable=False, server_default=""))
    op.add_column("vehicles", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("optimization_runs", sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("optimization_runs", "hidden_at")
    op.drop_column("vehicles", "deleted_at")
    op.drop_column("orders", "city")
