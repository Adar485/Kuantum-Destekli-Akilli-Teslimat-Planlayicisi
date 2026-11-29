"""Require the administrator-installed PostGIS extension."""

from alembic import op, context
import sqlalchemy as sa

revision = "0001_extensions"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    if context.is_offline_mode():
        op.execute("""DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname='postgis') THEN
            RAISE EXCEPTION 'Enable PostGIS as database administrator first';
          END IF;
        END $$""")
        return
    if not op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname='postgis')")
    ):
        raise RuntimeError("PostGIS is not enabled. As database administrator run CREATE EXTENSION postgis.")


def downgrade():
    # Shared extension objects belong to PostgreSQL administrators, not application migrations.
    pass
