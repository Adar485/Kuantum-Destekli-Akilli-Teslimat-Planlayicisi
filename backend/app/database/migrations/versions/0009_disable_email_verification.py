"""Make email verification optional for account registration."""

from alembic import op
import sqlalchemy as sa

revision = "0009_disable_email_verification"
down_revision = "0008_browser_sessions"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE users SET email_verified = TRUE WHERE email IS NOT NULL")
    op.execute("UPDATE registration_requests SET status = 'pending' WHERE status = 'pending_email'")
    op.alter_column("users", "email_verified", server_default=sa.text("true"))
    op.alter_column("registration_requests", "status", server_default=sa.text("'pending'"))


def downgrade():
    op.alter_column("registration_requests", "status", server_default=sa.text("'pending_email'"))
    op.alter_column("users", "email_verified", server_default=sa.text("false"))
