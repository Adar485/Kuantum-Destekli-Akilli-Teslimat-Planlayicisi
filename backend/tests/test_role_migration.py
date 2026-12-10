"""Exercise legacy data conversion inside an outer transaction that is rolled back."""

from uuid import uuid4
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, DataError
import pytest


def test_role_migration_preserves_accounts_statuses_and_driver_sessions(database):
    cfg = Config("alembic.ini")
    org_id = str(uuid4())
    identities = {role: str(uuid4()) for role in ["PLANNER", "RESEARCHER", "DRIVER"]}
    with database.engine.connect() as conn:
        transaction = conn.begin()
        cfg.attributes["connection"] = conn
        try:
            command.downgrade(cfg, "0003_integrity_guards")
            conn.execute(
                text("INSERT INTO organizations (id, name) VALUES (:id, 'Migration test')"), {"id": org_id}
            )
            for role, identity in identities.items():
                conn.execute(
                    text("""
                    INSERT INTO users (id, username, full_name, password_hash, role, is_active, email_verified)
                    VALUES (:id, :username, 'Preserved User', 'test-only-hash', :role, :active, :active)
                """),
                    {"id": identity, "username": identity, "role": role, "active": role != "RESEARCHER"},
                )
                conn.execute(
                    text("""
                    INSERT INTO memberships (id, org_id, user_id, role, status, publish_permission)
                    VALUES (:id, :org, :user, :role, :status, false)
                """),
                    {
                        "id": str(uuid4()),
                        "org": org_id,
                        "user": identity,
                        "role": role,
                        "status": "invited" if role == "RESEARCHER" else "active",
                    },
                )
                conn.execute(
                    text("""
                    INSERT INTO auth_sessions (id, org_id, user_id, token_hash, csrf_hash, expires_at)
                    VALUES (:id, :org, :user, :hash, :hash, now() + interval '1 hour')
                """),
                    {"id": str(uuid4()), "org": org_id, "user": identity, "hash": uuid4().hex},
                )
            command.upgrade(cfg, "head")
            for old_role, identity in identities.items():
                user = conn.execute(
                    text("SELECT role, is_active, password_hash FROM users WHERE id=:id"), {"id": identity}
                ).one()
                assert user.role == ("DRIVER" if old_role == "DRIVER" else "ADMIN")
                assert user.is_active == (old_role != "RESEARCHER")
                assert user.password_hash == "test-only-hash"
                member = conn.execute(
                    text("SELECT role, status FROM memberships WHERE user_id=:id"), {"id": identity}
                ).one()
                assert member.role == user.role
                assert member.status == ("invited" if old_role == "RESEARCHER" else "active")
                revoked = conn.scalar(
                    text("SELECT revoked_at IS NOT NULL FROM auth_sessions WHERE user_id=:id"),
                    {"id": identity},
                )
                assert revoked == (old_role != "DRIVER")
            assert (
                conn.scalar(
                    text("SELECT count(*) FROM audit_logs WHERE org_id=:id AND action='ROLES_CONSOLIDATED'"),
                    {"id": org_id},
                )
                == 2
            )
            assert "publish_permission" not in {c["name"] for c in inspect(conn).get_columns("memberships")}
            for table in ["users", "memberships"]:
                with pytest.raises((IntegrityError, DataError)), conn.begin_nested():
                    conn.execute(
                        text(f"UPDATE {table} SET role='PLANNER' WHERE id=(SELECT id FROM {table} LIMIT 1)")
                    )
        finally:
            transaction.rollback()
