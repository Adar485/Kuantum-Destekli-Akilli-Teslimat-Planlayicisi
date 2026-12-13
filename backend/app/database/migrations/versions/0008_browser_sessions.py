"""Allow browser-lifetime sessions without a fixed expiry."""
from alembic import op
import sqlalchemy as sa

revision = "0008_browser_sessions"
down_revision = "0007_initial_quantum"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("auth_sessions", "expires_at", existing_type=sa.DateTime(timezone=True), nullable=True)


def downgrade():
    op.execute("UPDATE auth_sessions SET expires_at = CURRENT_TIMESTAMP, revoked_at = CURRENT_TIMESTAMP WHERE expires_at IS NULL")
    op.alter_column("auth_sessions", "expires_at", existing_type=sa.DateTime(timezone=True), nullable=False)
