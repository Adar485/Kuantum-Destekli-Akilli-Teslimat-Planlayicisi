from uuid import uuid4
from sqlalchemy import select
from app.database.models import Order, ActionToken
from app.auth.security import token_value
from app.services.common import today


def depot(client):
    response = client.put(
        "/api/depot",
        json={
            "name": "Test Depot",
            "address_text": "Test depot address",
            "location": {"lat": 41.0, "lng": 29.0},
        },
    )
    assert response.status_code == 200, response.text


def vehicle(client):
    response = client.post(
        "/api/vehicles",
        json={
            "code": "TEST-01",
            "name": "Test vehicle",
            "capacity_weight_g": 100000,
            "capacity_volume_cm3": 1000000,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def order_payload(external="ONE"):
    day = str(today())
    return {
        "external_id": external if external.isdigit() and len(external) == 12 else str(int.from_bytes(external.encode(), "big") % 10**12).zfill(12),
        "customer_name": "Test customer",
        "address_text": "Test delivery address",
        "location": {"lat": 41.002, "lng": 29.002},
        "weight_g": 1000,
        "volume_cm3": 1000,
        "service_time_s": 60,
        "window_start": day + "T09:00:00+03:00",
        "window_end": day + "T17:00:00+03:00",
    }


def add_order(client, external="ONE", key=None):
    response = client.post(
        "/api/orders", json=order_payload(external), headers={"Idempotency-Key": key or str(uuid4())}
    )
    assert response.status_code == 201, response.text
    return response


def test_health_and_csrf(client):
    assert client.get("/api/health").status_code == 200
    assert client.put("/api/depot", json={}, headers={"X-CSRF-Token": "invalid"}).status_code == 403
    assert (
        client.post("/api/auth/login", json={"email": "admin@example.org", "password": "wrong"}).status_code
        == 401
    )


def test_order_idempotency_units_and_unknown_fields(client, database):
    key = str(uuid4())
    first = add_order(client, key=key)
    again = add_order(client, key=key)
    assert first.json()["id"] == again.json()["id"]
    response = client.post("/api/orders", json=order_payload("OTHER"), headers={"Idempotency-Key": key})
    assert response.status_code == 422, response.text
    response = client.post(
        "/api/orders", json=order_payload() | {"unexpected": True}, headers={"Idempotency-Key": str(uuid4())}
    )
    assert response.status_code == 422
    with database.transaction() as db:
        assert len(db.scalars(select(Order)).all()) == 1
    assert first.json()["weight_g"] == 1000


def test_initial_worker_publish(client, database):
    from app.worker import Worker

    depot(client)
    vehicle(client)
    add_order(client)
    response = client.post(
        "/api/runs",
        json={"kind": "INITIAL_PLAN", "solver_mode": "PYVRP"},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    assert Worker(database).once() == identity
    result = client.get("/api/runs/" + identity)
    assert result.json()["status"] == "COMPLETED", result.text
    assert result.json()["result_plan_version_id"], result.text
    plan = result.json()["result_plan_version_id"]
    response = client.post("/api/plan-versions/" + plan + "/publish", json={"expected_active_version": 0})
    assert response.status_code == 200, response.text
    assert client.get("/api/plans/active").json()["id"] == plan


def test_reset_single_use_and_logout(client, database, settings):
    assert client.post("/api/auth/forgot-password", json={"email": "admin@example.org"}).status_code == 202
    with database.transaction() as db:
        token = db.scalar(select(ActionToken).where(ActionToken.purpose == "reset"))
        raw = token_value(token, settings)
    response = client.post(
        "/api/auth/reset-password", json={"token": raw, "new_password": "Different-password-123456"}
    )
    assert response.status_code == 200, response.text
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.post(
            "/api/auth/reset-password", json={"token": raw, "new_password": "Different-password-123456"}
        ).status_code
        == 400
    )


def test_frontend_snapshot_and_user_contract(client):
    state = client.get("/api/frontend-state")
    assert state.status_code == 200, state.text
    assert state.json()["orders"] == []
    users = client.get("/api/users").json()
    assert users["items"][0]["role"] == "ADMIN"
