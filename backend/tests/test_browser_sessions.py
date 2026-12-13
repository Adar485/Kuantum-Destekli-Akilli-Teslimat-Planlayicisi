from datetime import timedelta
from sqlalchemy import select
from app.database.models import AuthSession
from app.auth import security
from app.database.base import utcnow


def test_browser_cookies_have_no_expiry_and_session_can_be_revoked(client, database):
    response = client.post("/api/auth/login", json={"email": "admin@example.org", "password": "Test-password-123456"})
    assert response.status_code == 200
    assert response.json()["expiresAt"] is None
    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert all("max-age" not in cookie.lower() and "expires=" not in cookie.lower() for cookie in cookies)
    client.headers["X-CSRF-Token"] = response.json()["csrfToken"]
    with database.transaction() as db:
        assert all(s.expires_at is None for s in db.scalars(select(AuthSession)))
    assert client.get("/api/auth/session").status_code == 200
    assert client.post("/api/auth/refresh", json={}).status_code == 200
    assert client.get("/api/auth/session").json()["expiresAt"] is None
    raw = client.cookies.get("qsdp_session")
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.set("qsdp_session", raw, path="/api")
    assert client.get("/api/auth/session").status_code == 401


def test_browser_csrf_remains_valid_after_a_day(settings, monkeypatch):
    from itsdangerous import TimestampSigner
    monkeypatch.setattr(TimestampSigner, "get_timestamp", lambda self: 1000)
    token = security.csrf(settings)
    monkeypatch.setattr(TimestampSigner, "get_timestamp", lambda self: 1000 + 86400 * 3)
    assert security.valid_csrf(token, settings)


def test_legacy_expired_sessions_are_still_rejected(client, database):
    with database.transaction() as db:
        for session in db.scalars(select(AuthSession)):
            session.expires_at = utcnow() - timedelta(seconds=1)
    assert client.get("/api/auth/session").status_code == 401
