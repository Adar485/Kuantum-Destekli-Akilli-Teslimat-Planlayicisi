"""Organization-scoped registration review and legacy signup backfill."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "0005_registration_requests"
down_revision = "0004_two_roles"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "registration_requests",
        sa.Column("id", UUID(as_uuid=False), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("org_id", UUID(as_uuid=False), nullable=False),
        sa.Column("user_id", UUID(as_uuid=False), nullable=False),
        sa.Column(
            "requested_role",
            sa.Enum("ADMIN", "DRIVER", name="role", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending_email"),
        sa.Column("resolved_role", sa.String(6)),
        sa.Column("reviewed_by", UUID(as_uuid=False)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("rejection_reason", sa.Text()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registration_requests")),
        sa.UniqueConstraint("org_id", "id", name=op.f("uq_registration_requests_org_id_id")),
        sa.UniqueConstraint("org_id", "user_id", name=op.f("uq_registration_requests_org_id_user_id")),
        sa.ForeignKeyConstraint(
            ["org_id"], ["organizations.id"], name=op.f("fk_registration_requests_org_id_organizations")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_registration_requests_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["users.id"], name=op.f("fk_registration_requests_reviewed_by_users")
        ),
        sa.ForeignKeyConstraint(
            ["org_id", "reviewed_by"],
            ["memberships.org_id", "memberships.user_id"],
            name=op.f("fk_registration_requests_org_id_memberships"),
        ),
        sa.CheckConstraint(
            "status IN ('pending_email','pending','approved','rejected')",
            name=op.f("ck_registration_requests_status"),
        ),
        sa.CheckConstraint(
            "resolved_role IS NULL OR resolved_role IN ('ADMIN','DRIVER')",
            name=op.f("ck_registration_requests_resolved_role"),
        ),
        sa.CheckConstraint(
            "(status IN ('pending_email','pending') AND reviewed_by IS NULL AND reviewed_at IS NULL AND resolved_role IS NULL AND rejection_reason IS NULL) OR "
            "(status='approved' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND resolved_role IS NOT NULL AND rejection_reason IS NULL) OR "
            "(status='rejected' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND resolved_role IS NULL)",
            name=op.f("ck_registration_requests_decision"),
        ),
    )
    op.create_index(
        "ix_registration_requests_queue", "registration_requests", ["org_id", "status", "created_at"]
    )
    op.create_index("ix_registration_requests_user", "registration_requests", ["user_id"])
    # Legacy signups had no organization. Route them only when there is exactly
    # one eligible business; never disclose them to every organization's admin.
    op.execute("""
        WITH eligible AS (
            SELECT DISTINCT o.id FROM organizations o
            JOIN memberships m ON m.org_id=o.id
            JOIN users manager ON manager.id=m.user_id
            WHERE m.role='ADMIN' AND m.status='active' AND manager.is_active
        ), sole AS (SELECT id FROM eligible WHERE (SELECT count(*) FROM eligible)=1)
        INSERT INTO registration_requests (id, created_at, org_id, user_id, requested_role, status)
        SELECT gen_random_uuid(), coalesce(u.created_at, now()), sole.id, u.id, u.role,
               CASE WHEN u.email_verified THEN 'pending' ELSE 'pending_email' END
        FROM users u CROSS JOIN sole
        WHERE NOT u.is_active AND u.email IS NOT NULL AND u.password_hash IS NOT NULL
          AND NOT EXISTS(SELECT 1 FROM memberships m WHERE m.user_id=u.id)
    """)


def downgrade():
    op.drop_table("registration_requests")
