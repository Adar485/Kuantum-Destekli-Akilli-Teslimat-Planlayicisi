import os

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_SECRET", "testing-only-key-000000000000000000000000000000000000")
import pytest
from sqlalchemy import text
from fastapi.testclient import TestClient
from app.config import Settings
from app.database.session import Database, make_engine
from app.database.models import Organization, User, Membership, SystemSettings
from app.database.base import Base
from app.auth.security import password_hash
from app.domain.enums import Role


@pytest.fixture
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to an isolated PostgreSQL/PostGIS database.")
    engine = make_engine(url)
    with engine.connect() as conn:
        name = conn.scalar(text("SELECT current_database()"))
        if not name.endswith("_test"):
            raise RuntimeError("Destructive test cleanup requires database name ending in _test.")
    db = Database(engine)
    with db.transaction() as session:
        tables = ", ".join('"' + t.name + '"' for t in Base.metadata.sorted_tables)
        session.execute(text("TRUNCATE " + tables + " RESTART IDENTITY CASCADE"))
    yield db
    engine.dispose()


@pytest.fixture
def settings(database):
    return Settings(
        app_env="test",
        auto_migrate=False,
        database_url=str(database.engine.url.render_as_string(hide_password=False)),
        migration_database_url=str(database.engine.url.render_as_string(hide_password=False)),
        app_secret="testing-only-key-000000000000000000000000000000000000",
        cors_origins=["http://testserver"],
        frontend_url="http://testserver",
        smtp_host=None,
        smtp_user=None,
        smtp_password=None,
        smtp_from=None,
    )


@pytest.fixture
def account(database):
    with database.transaction() as db:
        org = Organization(name="Test organization")
        db.add(org)
        db.flush()
        user = User(
            username="test-admin",
            email="admin@example.org",
            full_name="Test Admin",
            password_hash=password_hash("Test-password-123456"),
            is_active=True,
            email_verified=True,
            role=Role.ADMIN,
        )
        db.add(user)
        db.flush()
        db.add(
            Membership(
                org_id=org.id, user_id=user.id, role=Role.ADMIN, status="active"
            )
        )
        db.add(SystemSettings(org_id=org.id, osrm_enabled=False))
        return {"org_id": org.id, "user_id": user.id}


@pytest.fixture
def client(database, settings, account):
    from app.main import create_app

    with TestClient(create_app(settings, database)) as client:
        response = client.post(
            "/api/auth/login", json={"email": "admin@example.org", "password": "Test-password-123456"}
        )
        assert response.status_code == 200, response.text
        client.headers["X-CSRF-Token"] = response.json()["csrfToken"]
        yield client
