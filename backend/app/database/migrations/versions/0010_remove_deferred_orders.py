"""Remove the deferred-order concept: legacy DEFERRED orders become PENDING."""

from alembic import op

revision = "0010_remove_deferred_orders"
down_revision = "0009_disable_email_verification"
branch_labels = None
depends_on = None


def upgrade():
    # The DEFERRED enum value stays in the database type (no enum surgery) but is never written again.
    op.execute("UPDATE orders SET status = 'PENDING' WHERE status = 'DEFERRED'")


def downgrade():
    pass
