from datetime import timedelta
from uuid import uuid4
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from app.database.models import (
    Organization,
    User,
    Membership,
    Order,
    OptimizationRun,
    ActionToken,
)
from app.database.base import utcnow
from app.domain.enums import Role
from app.auth.security import password_hash, token_value
from app.services.common import today, point
from app.worker import Worker
from test_api import depot, vehicle, add_order, order_payload


def plan(client, database, day=None):
    depot(client)
    v = vehicle(client)
    payload = order_payload()
    if day:
        payload["window_start"] = str(day) + "T09:00:00+03:00"
        payload["window_end"] = str(day) + "T17:00:00+03:00"
    response = client.post("/api/orders", json=payload, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    order = response.json()
    if day:
        state = client.get("/api/frontend-state?date=" + str(day)).json()
        request = {
            "base_plan_version": 0,
            "snapshot_id": "revision-" + str(state["revision"]),
            "solver_mode": "classical",
            "stability": {"reference_plan_version": 0, "max_changed_existing_assignments": 2},
            "compute_budget": {"wall_clock_seconds": 30, "max_logical_qubits": 16, "max_total_shots": 45056},
            "qaoa": {"p": 1},
            "date": str(day),
        }
        response = client.post("/api/planning-runs", json=request, headers={"Idempotency-Key": str(uuid4())})
    else:
        response = client.post(
            "/api/runs",
            json={"kind": "INITIAL_PLAN", "solver_mode": "PYVRP"},
            headers={"Idempotency-Key": str(uuid4())},
        )
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    pid = run["result_plan_version_id"]
    response = client.post("/api/plan-versions/" + pid + "/publish", json={"expected_active_version": 0})
    assert response.status_code == 200, response.text
    return response.json(), v, order


def test_real_replan_qaoa_and_published_immutability(client, database):
    day = today() + timedelta(days=1)
    base, v, first = plan(client, database, day)
    payload = order_payload("TWO")
    payload["window_start"] = str(day) + "T09:00:00+03:00"
    payload["window_end"] = str(day) + "T17:00:00+03:00"
    response = client.post("/api/orders", json=payload, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    event = client.get("/api/events").json()["items"][0]["id"]
    response = client.post(
        "/api/runs",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "kind": "REPLAN",
            "solver_mode": "QAOA",
            "base_plan_version_id": base["id"],
            "trigger_event_id": event,
            "change_budget": 2,
            "quantum_config": {
                "backend": "statevector",
                "p": 1,
                "warm_start": True,
                "maxiter": 8,
                "final_shots": 128,
            },
        },
    )
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    quantum = client.get("/api/runs/" + identity + "/quantum?include=qubo&counts_top=65536")
    assert quantum.status_code == 200, quantum.text
    assert sum(quantum.json()["counts"].values()) == 128
    assert run["result_plan_version_id"], run
    newer = client.post(
        "/api/plan-versions/" + run["result_plan_version_id"] + "/publish",
        json={"expected_active_version": base["version_no"]},
    )
    assert newer.status_code == 200, newer.text
    with pytest.raises(IntegrityError):
        with database.transaction() as db:
            db.execute(
                text("UPDATE routes SET distance_m=distance_m+1 WHERE plan_version_id=:id"),
                {"id": newer.json()["id"]},
            )


def test_stale_and_cancel_do_not_create_drafts(client, database):
    depot(client)
    vehicle(client)
    add_order(client)

    def queue():
        result = client.post(
            "/api/runs",
            json={"kind": "INITIAL_PLAN", "solver_mode": "PYVRP"},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert result.status_code == 202, result.text
        return result.json()["id"]

    cancelled = queue()
    assert client.post("/api/runs/" + cancelled + "/cancel", json={}).status_code == 200
    worker = Worker(database)
    assert worker.once() is None
    stale = queue()
    identity = worker.claim()
    assert identity == stale
    add_order(client, "CHANGED")
    worker.execute(identity)
    run = client.get("/api/runs/" + stale).json()
    assert run["status"] == "STALE" and run["result_plan_version_id"] is None, run


def test_tenant_scope_and_database_foreign_keys(client, database, account):
    with database.transaction() as db:
        org = Organization(name="Other business")
        db.add(org)
        db.flush()
        row = Order(
            org_id=org.id,
            external_id="OTHER",
            customer_name="Other",
            address_text="Other private address",
            location=point(41, 29),
            weight_g=1,
            volume_cm3=1,
            service_time_s=0,
            window_start=utcnow(),
            window_end=utcnow() + timedelta(hours=1),
        )
        db.add(row)
        db.flush()
        identity = row.id
    assert client.get("/api/orders/" + identity).status_code == 404
    assert client.patch("/api/orders/" + identity, json={"weight_g": 2}).status_code == 404
    assert client.get("/api/orders").json()["items"] == []
    with pytest.raises(IntegrityError):
        with database.transaction() as db:
            db.execute(
                text("UPDATE orders SET loaded_vehicle_id=:id WHERE id=:order"),
                {"id": str(uuid4()), "order": identity},
            )


def test_driver_scope_seconds_and_idempotent_delivery(client, database, account):
    base, v, order = plan(client, database)
    with database.transaction() as db:
        user = User(
            username="test-driver",
            email="driver@example.org",
            full_name="Test Driver",
            role=Role.DRIVER,
            is_active=True,
            email_verified=True,
            password_hash=password_hash("Driver-password-123456"),
        )
        db.add(user)
        db.flush()
        db.add(
            Membership(
                org_id=account["org_id"],
                user_id=user.id,
                role=Role.DRIVER,
                status="active",
                publish_permission=False,
            )
        )
        db.flush()
        db.execute(
            text("UPDATE vehicles SET driver_user_id=:user WHERE id=:vehicle"),
            {"user": user.id, "vehicle": v["id"]},
        )
    response = client.post(
        "/api/auth/login", json={"email": "driver@example.org", "password": "Driver-password-123456"}
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrfToken"]
    assert client.get("/api/orders").status_code == 403
    route = client.get("/api/driver/route")
    assert route.status_code == 200, route.text
    response = client.post(
        "/api/driver/delay", json={"delay_s": 61, "reason": "Traffic", "location": {"lat": 41, "lng": 29}}
    )
    assert response.status_code == 201, response.text
    assert response.json()["payload"]["delay_s"] == 61
    stop = next(s for s in route.json()["routes"][0]["stops"] if s["order_id"])
    response = client.post("/api/driver/stops/" + stop["id"] + "/delivered", json={})
    assert response.status_code == 200, response.text
    again = client.post("/api/driver/stops/" + stop["id"] + "/delivered", json={})
    assert again.status_code == 200 and response.json()["delivered_at"] == again.json()["delivered_at"]


def test_csv_dry_run_and_atomic_failure(client, database):
    csv = "external_id,customer_name,address_text,lat,lng,weight_g,volume_cm3,window_start,window_end\n"
    day = str(today())
    csv += "GOOD,Customer,Valid address,41,29,100,100," + day + "T09:00:00+03:00," + day + "T17:00:00+03:00\n"
    csv += "BAD,Customer,Valid address,41,29,-1,100," + day + "T09:00:00+03:00," + day + "T17:00:00+03:00\n"
    response = client.post("/api/orders/import?dry_run=true", files={"file": ("orders.csv", csv, "text/csv")})
    assert response.status_code == 200, response.text
    assert response.json()["valid_rows"] == 1 and len(response.json()["errors"]) == 1
    response = client.post(
        "/api/orders/import",
        files={"file": ("orders.csv", csv, "text/csv")},
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 422, response.text
    assert client.get("/api/orders").json()["total"] == 0


def test_registration_never_grants_requested_admin(client, database, settings):
    response = client.post(
        "/api/auth/register",
        json={
            "name": "New User",
            "email": "new@example.org",
            "password": "New-user-password-123456",
            "requested_role": "admin",
        },
    )
    assert response.status_code == 202, response.text
    with database.transaction() as db:
        user = db.scalar(select(User).where(User.email == "new@example.org"))
        assert not user.is_active
        assert not db.scalar(select(Membership).where(Membership.user_id == user.id))
        token = db.scalar(select(ActionToken).where(ActionToken.user_id == user.id))
        raw = token_value(token, settings)
    assert client.post("/api/auth/verify-email", json={"token": raw}).status_code == 200
    assert (
        client.post(
            "/api/auth/login", json={"email": "new@example.org", "password": "New-user-password-123456"}
        ).status_code
        == 401
    )
    assert (
        client.patch(
            "/api/users/" + client.get("/api/auth/me").json()["id"], json={"role": "DRIVER"}
        ).status_code
        == 409
    )


def test_concurrent_claim_and_lost_worker(client, database):
    depot(client)
    vehicle(client)
    add_order(client)
    ids = []
    for _ in range(2):
        response = client.post(
            "/api/runs",
            json={"kind": "INITIAL_PLAN", "solver_mode": "PYVRP"},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 202
        ids.append(response.json()["id"])
    a = Worker(database, "A")
    b = Worker(database, "B")
    assert a.claim() == ids[0] and b.claim() == ids[1]
    with database.transaction() as db:
        db.get(OptimizationRun, ids[0]).heartbeat_at = utcnow() - timedelta(seconds=61)
    assert b.claim() is None
    assert client.get("/api/runs/" + ids[0]).json()["error_code"] == "FAILED_WORKER_LOST"
