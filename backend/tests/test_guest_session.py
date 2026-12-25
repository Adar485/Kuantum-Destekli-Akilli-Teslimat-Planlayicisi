from fastapi.testclient import TestClient
from sqlalchemy import select
from app.database.models import AuthSession


def guest_client(database, settings):
    from app.main import create_app

    return TestClient(create_app(settings.model_copy(update={"guest_user_email": "admin@example.org"}), database))


def test_guest_login_is_disabled_by_default(database, settings, account):
    from app.main import create_app

    with TestClient(create_app(settings, database)) as client:
        response = client.post("/api/auth/guest")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "GUEST_LOGIN_DISABLED"


def test_guest_session_reads_but_cannot_write(database, settings, account):
    with guest_client(database, settings) as client:
        response = client.post("/api/auth/guest")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["user"]["guest"] is True
        assert body["user"]["name"] == "Misafir" and body["user"]["email"] == ""
        assert body["expiresAt"] is not None
        client.headers["X-CSRF-Token"] = body["csrfToken"]

        session = client.get("/api/auth/session")
        assert session.status_code == 200 and session.json()["user"]["guest"] is True
        assert client.get("/api/auth/me").json()["email"] is None

        for method, path, payload in (
            ("post", "/api/auth/refresh", {}),
            ("patch", "/api/auth/profile", {"name": "Değişti"}),
            ("post", "/api/runs", {}),
            ("post", "/api/orders", {}),
        ):
            denied = getattr(client, method)(path, json=payload)
            assert denied.status_code == 403, (path, denied.text)
            assert denied.json()["error"]["code"] == "GUEST_READ_ONLY"

        users = client.get("/api/users")
        assert users.status_code == 403 and users.json()["error"]["code"] == "GUEST_FORBIDDEN"

        assert client.post("/api/auth/logout").status_code == 204
    with database.transaction() as db:
        assert all(s.revoked_at is not None for s in db.scalars(select(AuthSession)) if s.expires_at)


def test_normal_login_is_not_read_only(client):
    session = client.get("/api/auth/session").json()
    assert session["user"]["guest"] is False
    assert client.patch("/api/auth/profile", json={"name": "Test Admin"}).status_code == 200
