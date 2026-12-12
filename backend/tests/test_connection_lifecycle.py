"""Regression: slow map providers and stream consumers must not occupy DB slots."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
import pytest
from fastapi import Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, update
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from app.database.session import Database
from app.database.models import AuthSession, OptimizationRun
from app.database.base import utcnow
from app.domain.enums import RunKind, SolverMode, RunStatus

PNG = b"\x89PNG\r\n\x1a\n" + b"test-image"


@pytest.mark.parametrize(
    "path",
    [
        "/locations/tiles/1/1/1.png",
        "/locations/search?q=Elazığ",
        "/locations/reverse?lat=38.67&lng=39.17",
    ],
)
def test_provider_runs_after_auth_connection_is_returned(client, database, monkeypatch, path):
    called = []

    def image(*args):
        assert database.engine.pool.checkedout() == 0
        called.append(True)
        return PNG

    def lookup(*args):
        assert database.engine.pool.checkedout() == 0
        called.append(True)
        return []

    monkeypatch.setattr(client.app.state.map_tiles, "image", image)
    monkeypatch.setattr(client.app.state.geocoder, "lookup", lookup)
    assert client.get("/api/v1" + path).status_code == 200
    assert called


def test_twelve_slow_tiles_do_not_block_login_session_with_single_db_slot(client, database, settings):
    from app.main import create_app

    engine = create_engine(
        database.engine.url, pool_size=1, max_overflow=0, pool_timeout=1, pool_pre_ping=True
    )
    app = create_app(settings, Database(engine))
    arrived, release, lock = Event(), Event(), Lock()
    count = 0

    def image(*args):
        nonlocal count
        with lock:
            count += 1
            if count == 12:
                arrived.set()
        assert release.wait(10), "Timed out waiting for the test to release the provider."
        return PNG

    app.state.map_tiles.image = image
    with TestClient(app, raise_server_exceptions=False) as assets:
        assets.cookies.update(client.cookies)
        with ThreadPoolExecutor(max_workers=12) as executor:
            pending = [executor.submit(assets.get, f"/api/v1/locations/tiles/4/{i}/0.png") for i in range(12)]
            try:
                assert arrived.wait(7), "Tile requests are retaining database connections."
                assert engine.pool.checkedout() == 0
                assert assets.get("/api/v1/auth/session").status_code == 200
            finally:
                release.set()
            assert all(task.result(timeout=5).status_code == 200 for task in pending)


def test_map_session_is_revalidated_after_revocation(client, database, account, monkeypatch):
    monkeypatch.setattr(client.app.state.map_tiles, "image", lambda *args: PNG)
    path = "/api/v1/locations/tiles/1/1/1.png"
    assert client.get(path).status_code == 200
    with database.transaction() as db:
        db.execute(
            update(AuthSession).where(AuthSession.user_id == account["user_id"]).values(revoked_at=utcnow())
        )
    assert client.get(path).status_code == 401


def test_busy_database_has_a_safe_typed_response(client, monkeypatch):
    def busy(*args):
        raise PoolTimeoutError("Internal connection details must not be returned.")

    monkeypatch.setattr(client.app.state.map_tiles, "image", busy)
    response = client.get("/api/v1/locations/tiles/1/1/1.png")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_BUSY"
    assert "Internal connection" not in response.text


def test_paused_sse_consumer_does_not_retain_a_database_slot(client, database, account):
    from app.api.runs import stream
    from app.auth.dependencies import get_read_identity

    with database.transaction() as db:
        row = OptimizationRun(
            org_id=account["org_id"],
            created_by=account["user_id"],
            kind=RunKind.INITIAL_PLAN,
            solver_mode=SolverMode.PYVRP,
            status=RunStatus.CANCELLED,
        )
        db.add(row)
        db.flush()
        identity = row.id

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": f"/api/v1/planning-runs/{identity}/events",
            "headers": [(b"cookie", ("qsdp_session=" + client.cookies.get("qsdp_session")).encode())],
            "app": client.app,
        },
        receive=receive,
    )
    with database.session_factory() as db:
        principal = get_read_identity(request)
        response = stream(identity, request, principal, db)

        async def consume_once():
            try:
                event = await response.body_iterator.__anext__()
                assert "data: " in event
                assert database.engine.pool.checkedout() == 0
            finally:
                await response.body_iterator.aclose()

        asyncio.run(consume_once())
