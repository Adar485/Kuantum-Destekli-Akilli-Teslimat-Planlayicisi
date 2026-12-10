from uuid import uuid4
from alembic import command
from alembic.config import Config
from sqlalchemy import text
import pytest


@pytest.mark.parametrize("organization_count", [1, 2])
def test_legacy_signups_are_backfilled_only_when_target_organization_is_unambiguous(
    database, organization_count
):
    cfg = Config("alembic.ini")
    with database.engine.connect() as conn:
        transaction = conn.begin()
        cfg.attributes["connection"] = conn
        try:
            command.downgrade(cfg, "0004_two_roles")
            orgs = []
            for _ in range(organization_count):
                org, manager = str(uuid4()), str(uuid4())
                orgs.append(org)
                conn.execute(
                    text("INSERT INTO organizations (id,name) VALUES (:id,'Test business')"), {"id": org}
                )
                conn.execute(
                    text("""INSERT INTO users (id,username,full_name,role,is_active,email_verified)
                    VALUES (:id,:username,'Manager','ADMIN',true,true)"""),
                    {"id": manager, "username": manager},
                )
                conn.execute(
                    text("""INSERT INTO memberships (id,org_id,user_id,role,status)
                    VALUES (:id,:org,:user,'ADMIN','active')"""),
                    {"id": str(uuid4()), "org": org, "user": manager},
                )
            applicants = {verified: str(uuid4()) for verified in [False, True]}
            for verified, identity in applicants.items():
                conn.execute(
                    text("""INSERT INTO users (id,username,email,full_name,password_hash,role,is_active,email_verified)
                    VALUES (:id,:username,:email,'Applicant','preserved-hash','DRIVER',false,:verified)"""),
                    {"id": identity, "username": identity, "email": identity + "@example.org", "verified": verified},
                )
            command.upgrade(cfg, "head")
            rows = conn.execute(
                text("SELECT user_id::text,org_id::text,status FROM registration_requests")
            ).all()
            if organization_count == 1:
                assert {(r.user_id, r.org_id, r.status) for r in rows} == {
                    (identity, orgs[0], "pending" if verified else "pending_email")
                    for verified, identity in applicants.items()
                }
            else:
                assert not rows
            for identity in applicants.values():
                user = conn.execute(
                    text("SELECT is_active,password_hash FROM users WHERE id=:id"), {"id": identity}
                ).one()
                assert not user.is_active and user.password_hash == "preserved-hash"
                assert not conn.scalar(
                    text("SELECT count(*) FROM memberships WHERE user_id=:id"), {"id": identity}
                )
        finally:
            transaction.rollback()
