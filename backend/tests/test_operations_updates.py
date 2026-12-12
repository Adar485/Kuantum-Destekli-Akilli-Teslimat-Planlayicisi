from uuid import uuid4
import pytest
from sqlalchemy import select
from app.database.models import Order, Vehicle, OptimizationRun, AuthSession, ActionToken
from app.domain.enums import OrderStatus, RunKind, SolverMode, RunStatus
from app.auth.security import verify_password
from app.database.base import utcnow
from test_api import add_order, order_payload, vehicle


@pytest.mark.parametrize(
    "number", ["12345678901", "1234567890123", "12345678901A", "１２３４５６７８９０１２"]
)
def test_exact_twelve_ascii_digits_required(client, number):
    body = order_payload()
    body["external_id"] = number
    assert client.post("/api/orders", json=body, headers={"Idempotency-Key": str(uuid4())}).status_code == 422


def test_province_and_district_are_saved_and_validated(client, database):
    body = order_payload("000123456789")
    body.update(city="Elazığ", district="Merkez")
    response = client.post("/api/orders", json=body, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    assert response.json()["city"] == "Elazığ" and response.json()["district"] == "Merkez"
    rows = client.get("/api/frontend-state").json()["orders"]
    assert rows[0]["city"] == "Elazığ" and rows[0]["externalId"] == "000123456789"
    body.update(external_id="000123456788", district="Kadıköy")
    assert client.post("/api/orders", json=body, headers={"Idempotency-Key": str(uuid4())}).status_code == 422


def test_cancel_removes_order_from_list_and_retains_integrity(client, database):
    order = add_order(client).json()
    assert client.delete("/api/orders/" + order["id"]).status_code == 200
    assert client.get("/api/orders").json()["total"] == 0
    assert client.delete("/api/orders/" + order["id"]).status_code == 200
    with database.transaction() as db:
        assert db.get(Order, order["id"]).status == OrderStatus.CANCELLED
    assert client.delete("/api/orders/" + str(uuid4())).status_code == 404


def test_loaded_order_cannot_be_deleted(client, database):
    order = add_order(client).json()
    with database.transaction() as db:
        db.get(Order, order["id"]).status = OrderStatus.LOADED
    assert client.delete("/api/orders/" + order["id"]).status_code == 409


def test_vehicle_delete_removes_from_fleet_and_cannot_be_reactivated(client, database):
    item = vehicle(client)
    assert client.delete("/api/vehicles/" + item["id"]).status_code == 200
    assert client.get("/api/vehicles").json()["total"] == 0
    assert client.patch("/api/vehicles/" + item["id"], json={"is_active": True}).status_code == 404
    with database.transaction() as db:
        stored = db.get(Vehicle, item["id"])
        assert stored.deleted_at and not stored.is_active and not stored.driver_user_id


def test_vehicle_in_published_plan_is_protected(client, database):
    from test_workflows import plan

    plan(client, database)
    items = client.get("/api/vehicles").json()["items"]
    assert client.delete("/api/vehicles/" + items[0]["id"]).status_code == 409


def test_vehicle_delete_rejects_unpublished_drafts_without_breaking_history(client, database, account):
    from app.database.models import PlanVersion, Route
    from app.domain.enums import PlanStatus
    from app.services.common import today

    item = vehicle(client)
    with database.transaction() as db:
        draft = PlanVersion(
            org_id=account["org_id"],
            created_by=account["user_id"],
            plan_date=today(),
            status=PlanStatus.DRAFT,
        )
        db.add(draft)
        db.flush()
        identity = draft.id
        db.add(
            Route(
                org_id=account["org_id"],
                plan_version_id=draft.id,
                vehicle_id=item["id"],
                wave_no=1,
                start_at=utcnow(),
                end_at=utcnow(),
            )
        )
    assert client.delete("/api/vehicles/" + item["id"]).status_code == 200
    with database.transaction() as db:
        assert db.get(PlanVersion, identity).status == PlanStatus.REJECTED
        assert db.scalar(select(Route.id).where(Route.plan_version_id == identity))


def test_job_delete_hides_terminal_jobs_but_preserves_results(client, database, account):
    with database.transaction() as db:
        row = OptimizationRun(
            org_id=account["org_id"],
            created_by=account["user_id"],
            kind=RunKind.INITIAL_PLAN,
            solver_mode=SolverMode.PYVRP,
            status=RunStatus.QUEUED,
        )
        db.add(row)
        db.flush()
        identity = row.id
    assert client.delete("/api/runs/" + identity).status_code == 409
    with database.transaction() as db:
        db.get(OptimizationRun, identity).status = RunStatus.CANCELLED
    assert client.delete("/api/runs/" + identity).status_code == 200
    assert client.get("/api/runs").json()["total"] == 0
    assert client.get("/api/runs/" + identity).status_code == 404
    assert client.get("/api/frontend-state").json()["runs"] == []
    with database.transaction() as db:
        assert db.get(OptimizationRun, identity).hidden_at


def test_password_change_keeps_current_session_revokes_others_and_tokens(client, database, account):
    with database.transaction() as db:
        other = AuthSession(
            user_id=account["user_id"],
            org_id=account["org_id"],
            token_hash="other-session",
            csrf_hash="other-csrf",
            expires_at=utcnow(),
        )
        db.add(other)
        db.flush()
        other_id = other.id
    client.post("/api/auth/forgot-password", json={"email": "admin@example.org"})
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "wrong", "new_password": "New-password-123456"},
        ).status_code
        == 400
    )
    response = client.post(
        "/api/auth/change-password",
        json={"current_password": "Test-password-123456", "new_password": "New-password-123456"},
    )
    assert response.status_code == 200, response.text
    assert client.get("/api/auth/me").status_code == 200
    with database.transaction() as db:
        from app.database.models import User

        assert verify_password(db.get(User, account["user_id"]).password_hash, "New-password-123456")
        assert db.get(AuthSession, other_id).revoked_at
        assert all(t.used_at for t in db.scalars(select(ActionToken)))
    assert (
        client.post(
            "/api/auth/login", json={"email": "admin@example.org", "password": "Test-password-123456"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login", json={"email": "admin@example.org", "password": "New-password-123456"}
        ).status_code
        == 200
    )


def test_password_change_is_rate_limited(client):
    for _ in range(5):
        assert (
            client.post(
                "/api/auth/change-password",
                json={"current_password": "wrong", "new_password": "New-password-123456"},
            ).status_code
            == 400
        )
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "wrong", "new_password": "New-password-123456"},
        ).status_code
        == 429
    )
