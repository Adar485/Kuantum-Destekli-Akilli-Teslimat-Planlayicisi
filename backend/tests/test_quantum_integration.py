from uuid import uuid4
from sqlalchemy import select, func
from app.database.models import Vehicle, PlanVersion
from app.services.common import today
from app.worker import Worker
from test_api import depot, vehicle, order_payload


def queue(client, mode="statevector"):
    response = client.post(
        "/api/runs",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "kind": "INITIAL_PLAN",
            "solver_mode": "QAOA",
            "quantum_config": {"backend": mode, "p": 1, "maxiter": 8, "shots": 128, "final_shots": 512},
        },
    )
    assert response.status_code == 202, response.text
    return response.json()["id"]


def prepare(client, database, count, narrow=False):
    depot(client)
    v = vehicle(client)
    with database.transaction() as db:
        row = db.get(Vehicle, v["id"])
        row.capacity_weight_g = 1000
        row.fixed_cost = 5
    orders = []
    for i in range(count):
        payload = order_payload(f"PARTITION-{i}")
        if narrow:
            payload["window_end"] = str(today()) + "T09:00:01+03:00"
        response = client.post("/api/orders", json=payload, headers={"Idempotency-Key": str(uuid4())})
        assert response.status_code == 201, response.text
        orders.append(response.json()["id"])
    return orders


def test_noisy_multiwave_real_worker_has_one_budget_and_fixed_cost(client, database, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("A classical route solver must not run in initial quantum planning")

    monkeypatch.setattr("app.worker.pyvrp_assign", forbidden)
    monkeypatch.setattr("app.worker.generate_pool", forbidden)
    orders = prepare(client, database, 3)
    identity = queue(client, "noisy")
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    assert run["result_plan_version_id"]
    metrics = run["metrics"]
    assert metrics["wave_count"] == 3
    assert metrics["completed_partitions"] == 3
    parts = metrics["quantum_partitions"]
    assert metrics["total_shots"] == sum(p["total_shots"] for p in parts) <= 45056
    assert all(p["quantum"]["backend"] == "noisy" for p in parts)
    response = client.post(
        "/api/plan-versions/" + run["result_plan_version_id"] + "/publish",
        json={"expected_active_version": 0},
    )
    assert response.status_code == 200, response.text
    plan = response.json()
    assert len(plan["routes"]) == 3
    delivered = [s["order_id"] for route in plan["routes"] for s in route["stops"] if s["order_id"]]
    assert sorted(delivered) == sorted(orders)
    assert abs(float(plan["total_cost"]) - (5 + sum(r["distance_m"] for r in plan["routes"]) / 1000)) <= 0.01
    quantum = client.get("/api/runs/" + identity + "/quantum").json()
    assert quantum["execution_scope"] == "LAST_PARTITION"
    assert quantum["representative_status"] == "SELECTED"
    assert quantum["total_shots_all_partitions"] == metrics["total_shots"]


def test_later_impossible_wave_keeps_telemetry_without_partial_plan(client, database):
    prepare(client, database, 2, narrow=True)
    identity = queue(client)
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "FAILED", run
    assert run["error_code"] == "INITIAL_ORDER_TIME_WINDOW", run
    assert run["result_plan_version_id"] is None
    assert run["metrics"]["completed_partitions"] == 1
    assert len(run["metrics"]["quantum_partitions"]) == 2
    with database.transaction() as db:
        assert db.scalar(select(func.count()).select_from(PlanVersion)) == 0
    quantum = client.get("/api/runs/" + identity + "/quantum").json()
    assert quantum["execution_scope"] == "LAST_PARTITION"
    assert quantum["partition_index"] == 1
    assert quantum["representative_status"] == "SELECTED"
    assert quantum["partition_summaries"][-1]["status"] == "NO_FEASIBLE_SELECTION"

    # A lost provider response leaves a known lower bound, not an invented total.
    from app.database.models import OptimizationRun

    with database.transaction() as db:
        row = db.get(OptimizationRun, identity)
        row.metrics = {**row.metrics, "shot_accounting_complete": False}
    incomplete = client.get("/api/runs/" + identity + "/quantum").json()
    assert incomplete["shot_accounting_complete"] is False
    assert incomplete["total_shots_all_partitions"] is None
    assert incomplete["known_shots_all_partitions"] > 0
