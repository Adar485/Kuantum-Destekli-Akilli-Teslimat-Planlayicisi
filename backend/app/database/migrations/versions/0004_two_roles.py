"""Consolidate planning and research into ADMIN without deleting accounts or operations."""

from alembic import op
import sqlalchemy as sa

revision = "0004_two_roles"
down_revision = "0003_integrity_guards"
branch_labels = None
depends_on = None


def upgrade():
    # Invalidate credentials issued under a role whose authority is changing.
    op.execute("""
        UPDATE auth_sessions SET revoked_at = now()
        WHERE revoked_at IS NULL AND user_id IN (
            SELECT id FROM users WHERE role IN ('PLANNER', 'RESEARCHER')
            UNION
            SELECT user_id FROM memberships WHERE role IN ('PLANNER', 'RESEARCHER')
        )
    """)
    op.execute("""
        INSERT INTO audit_logs
            (id, created_at, org_id, user_id, action, entity_type, entity_id, details)
        SELECT gen_random_uuid(), now(), org_id, NULL, 'ROLES_CONSOLIDATED', 'memberships', id,
            jsonb_build_object('previous_role', role, 'role', 'ADMIN', 'source', '0004_two_roles')
        FROM memberships WHERE role IN ('PLANNER', 'RESEARCHER')
    """)
    # Existing constraints allow ADMIN, so data can be converted before narrowing them.
    for table in ("users", "memberships"):
        op.execute(sa.text(f"UPDATE {table} SET role = 'ADMIN' WHERE role IN ('PLANNER', 'RESEARCHER')"))
        op.drop_constraint(op.f(f"ck_{table}_role"), table, type_="check")
        op.alter_column(
            table, "role", existing_type=sa.String(10), type_=sa.String(6), existing_nullable=False
        )
        op.create_check_constraint(op.f(f"ck_{table}_role"), table, "role IN ('ADMIN', 'DRIVER')")
    op.drop_column("memberships", "publish_permission")


def downgrade():
    # Restore the previous schema. Merged accounts stay ADMIN: their original roles
    # cannot be reconstructed reliably after subsequent account edits.
    op.add_column(
        "memberships",
        sa.Column("publish_permission", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE memberships SET publish_permission = (role = 'ADMIN')")
    op.alter_column("memberships", "publish_permission", server_default=None)
    for table in ("users", "memberships"):
        op.drop_constraint(op.f(f"ck_{table}_role"), table, type_="check")
        op.alter_column(
            table, "role", existing_type=sa.String(6), type_=sa.String(10), existing_nullable=False
        )
        op.create_check_constraint(
            op.f(f"ck_{table}_role"), table, "role IN ('ADMIN', 'PLANNER', 'DRIVER', 'RESEARCHER')"
        )
