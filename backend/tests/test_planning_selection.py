from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.database.models import Event, OptimizationRun, Order, Organization, RouteStop, Vehicle
from app.domain.enums import OrderStatus
from app.services.common import point, today
from app.worker import Worker
from test_api import add_order, depot, order_payload, vehicle


def create_vehicle(client, code):
    response = client.post(
        "/api/vehicles",
        json={"code": code, "name": code, "capacity_weight_g": 100000, "capacity_volume_cm3": 1000000},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_order(client, external, day):
    payload = order_payload(external)
    payload.update(window_start=f"{day}T09:00:00+03:00", window_end=f"{day}T17:00:00+03:00")
    response = client.post("/api/orders", json=payload, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def queue_frontend(client, day, vehicle_ids, order_ids, mode="classical"):
    state = client.get("/api/frontend-state", params={"date": str(day)}).json()
    version = state["plan"]["version"]
    response = client.post(
        "/api/planning-runs",
        json={
            "base_plan_version": version,
            "snapshot_id": f"revision-{state['revision']}",
            "solver_mode": mode,
            "stability": {"reference_plan_version": version, "max_changed_existing_assignments": 0},
            "compute_budget": {"wall_clock_seconds": 30, "max_logical_qubits": 16, "max_total_shots": 45056},
            "qaoa": {},
            "date": str(day),
            "vehicle_ids": vehicle_ids,
            "order_ids": order_ids,
        },
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def draft(client, database, run_id):
    assert Worker(database).once() == run_id
    run = client.get(f"/api/runs/{run_id}").json()
    assert run["status"] == "COMPLETED" and run["result_plan_version_id"], run
    return run["result_plan_version_id"]


def publish(client, plan_id, base_version):
    response = client.post(
        f"/api/plan-versions/{plan_id}/publish", json={"expected_active_version": base_version}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("mode", ["classical", "qaoa_statevector"])
def test_selected_initial_plan_scopes_solver_and_publication(client, database, mode):
    depot(client)
    first = vehicle(client)["id"]
    second = create_vehicle(client, "TEST-02")
    create_vehicle(client, "TEST-03")
    day = today() + timedelta(days=1)
    selected = create_order(client, "SELECTED", day)
    excluded = create_order(client, "EXCLUDED", day)
    with database.transaction() as db:
        db.get(Order, excluded).location_verified = False

    run_id = queue_frontend(client, day, [first, second], [selected], mode=mode)
    published = publish(client, draft(client, database, run_id), 0)

    assert len(published["routes"]) == 1
    assert published["routes"][0]["vehicle_id"] in {first, second}
    plan = client.get("/api/frontend-state", params={"date": str(day)}).json()["plan"]
    route = plan["routes"][0]
    assert route["vehicleColorIndex"] == sorted([first, second]).index(route["vehicleId"])
    assert {s["order_id"] for r in published["routes"] for s in r["stops"] if s["order_id"]} == {selected}
    with database.transaction() as db:
        snapshot = db.get(OptimizationRun, run_id).snapshot
        assert set(snapshot["selected_vehicle_ids"]) == {first, second}
        assert {v["id"] for v in snapshot["vehicles"]} == {first, second}
        assert [o["id"] for o in snapshot["orders"]] == [selected]
        assert db.get(Order, selected).status == OrderStatus.PLANNED
        assert db.get(Order, excluded).status == OrderStatus.PENDING
        omitted_event = db.scalar(select(Event).where(Event.payload["order_id"].astext == excluded))
        assert omitted_event.handled_run_id is None


def test_selected_replan_preserves_committed_stops_and_omitted_events(client, database):
    depot(client)
    first = vehicle(client)["id"]
    second = create_vehicle(client, "TEST-02")
    day = today() + timedelta(days=1)
    existing = create_order(client, "EXISTING", day)
    initial_run = queue_frontend(client, day, [first], [existing])
    base = publish(client, draft(client, database, initial_run), 0)
    selected = create_order(client, "SELECTED", day)
    excluded = create_order(client, "EXCLUDED", day)
    with database.transaction() as db:
        order = db.get(Order, existing)
        order.status = OrderStatus.DELIVERED
        order.loaded_vehicle_id = first
        stop = db.scalar(select(RouteStop).where(RouteStop.order_id == existing))
        stop.delivered_at = stop.departure_at
        stop.is_locked = True

    run_id = queue_frontend(client, day, [second], [selected])
    replacement = publish(client, draft(client, database, run_id), base["version_no"])

    with database.transaction() as db:
        run = db.get(OptimizationRun, run_id)
        assert set(run.snapshot["selected_vehicle_ids"]) == {first, second}
        assert {o["id"] for o in run.snapshot["orders"]} == {existing, selected}
        omitted_event = db.scalar(select(Event).where(Event.payload["order_id"].astext == excluded))
        assert omitted_event.base_plan_version_id == base["id"]
        assert omitted_event.handled_run_id is None
        assert omitted_event.id != run.trigger_event_id
        assert db.get(Order, excluded).status == OrderStatus.PENDING
    route = next(r for r in replacement["routes"] if r["vehicle_id"] == first)
    stop = next(s for s in route["stops"] if s["order_id"] == existing)
    assert stop["is_locked"] and stop["delivered_at"]


def test_canonical_selection_rejects_foreign_inactive_and_wrong_date_rows(client, database):
    depot(client)
    own_vehicle = vehicle(client)["id"]
    inactive = create_vehicle(client, "TEST-02")
    assert client.patch(f"/api/vehicles/{inactive}", json={"is_active": False}).status_code == 200
    own_order = add_order(client).json()["id"]
    future_order = create_order(client, "FUTURE", today() + timedelta(days=1))
    with database.transaction() as db:
        other = Organization(name="Other organization")
        db.add(other)
        db.flush()
        foreign_vehicle = Vehicle(
            org_id=other.id,
            code="FOREIGN",
            name="Foreign vehicle",
            capacity_weight_g=100000,
            capacity_volume_cm3=1000000,
        )
        order = db.get(Order, own_order)
        foreign_order = Order(
            org_id=other.id,
            external_id="987654321000",
            customer_name="Other customer",
            address_text="Other delivery address",
            location=point(41.003, 29.003),
            weight_g=1000,
            volume_cm3=1000,
            window_start=order.window_start,
            window_end=order.window_end,
            location_verified=True,
        )
        db.add_all([foreign_vehicle, foreign_order])
        db.flush()

    for fleet, orders, code in [
        ([inactive], [own_order], "VEHICLE_SELECTION_INVALID"),
        ([foreign_vehicle.id], [own_order], "VEHICLE_SELECTION_INVALID"),
        ([own_vehicle], [foreign_order.id], "ORDER_SELECTION_INVALID"),
        ([own_vehicle], [future_order], "ORDER_SELECTION_INVALID"),
        ([], [own_order], "PLANNING_DATA_REQUIRED"),
        ([own_vehicle], [], "PLANNING_DATA_REQUIRED"),
    ]:
        response = client.post(
            "/api/runs",
            json={"kind": "INITIAL_PLAN", "solver_mode": "PYVRP", "vehicle_ids": fleet, "order_ids": orders},
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert response.status_code == 422, response.text
        assert response.json()["error"]["code"] == code
    with database.transaction() as db:
        assert db.scalars(select(OptimizationRun)).all() == []


def test_replan_can_exclude_unlocked_orders_and_their_vehicle(client, database):
    depot(client)
    first = vehicle(client)["id"]
    second = create_vehicle(client, "TEST-02")
    day = today() + timedelta(days=1)
    one = create_order(client, "ONE", day)
    two = create_order(client, "TWO", day)
    initial = queue_frontend(client, day, [first], [one, two])
    base = publish(client, draft(client, database, initial), 0)
    run = queue_frontend(client, day, [second], [one])
    result = publish(client, draft(client, database, run), base["version_no"])
    assert {r["vehicle_id"] for r in result["routes"]} == {second}
    assert {s["order_id"] for r in result["routes"] for s in r["stops"] if s["order_id"]} == {one}
    with database.transaction() as db:
        assert db.get(Order, two).status == OrderStatus.PENDING
