import copy
from datetime import timedelta
from uuid import uuid4
from app.optimization.append_replan import needs_append_replan, solve_append_replan
from app.optimization.validation import build_routes, validate, assignment_map
from app.services.common import today
from app.worker import Worker
from test_routing import source
from test_quantum_decomposition import config, fake_samples, expanded
from app.optimization.initial_planning import solve_initial
from test_workflows import plan
from test_api import order_payload


def test_append_model_preserves_locked_assignment_and_source():
    snapshot = source()
    snapshot["vehicles"][0].update(capacity_weight_g=10000, capacity_volume_cm3=10000)
    snapshot["orders"] += [{**snapshot["orders"][1], "id": "c"}, {**snapshot["orders"][1], "id": "d"}]
    snapshot["matrix"] = {
        "provider": "TEST",
        "distances_m": [[0 if i == j else 100 for j in range(5)] for i in range(5)],
        "durations_s": [[0 if i == j else 60 for j in range(5)] for i in range(5)],
    }
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"]]})
    snapshot["base_routes"][0]["stops"][1]["is_locked"] = True
    snapshot["orders"][0]["status"] = "PLANNED"
    snapshot["kind"] = "REPLAN"
    original = copy.deepcopy(snapshot)
    assert needs_append_replan(snapshot, 2, 4)
    result = solve_append_replan(snapshot, config(), 4, 45056, 30, lambda: None, fake_samples)
    assert result["routes"], result
    assert validate(snapshot, result["routes"], [], 0) == ([], 0)
    assert assignment_map(result["routes"])["a"] == "v"
    assert result["routes"][0]["stops"][1]["is_locked"]
    assert result["metrics"]["formulation"] == "DECOMPOSED_APPEND_ONLY_QAOA"
    assert result["metrics"]["changed_assignments"] == 0
    assert all("a" not in part["order_ids"] for part in result["metrics"]["quantum_partitions"])
    assert result["quantum"]["qubo"]["published_base_plan"] is True
    assert "classical_base_plan" not in result["metrics"]
    assert snapshot == original


def test_fleet_subset_is_reported_as_decomposition():
    snapshot = expanded(1)
    snapshot["vehicles"] += [{**snapshot["vehicles"][0], "id": f"extra-{i}"} for i in range(10)]
    result = solve_initial(snapshot, config(), 4, 1024, 30, lambda: None, fake_samples)
    assert result["routes"]
    assert result["metrics"]["formulation"] == "DECOMPOSED_DIRECT_QAOA"
    assert result["metrics"]["global_optimality_guarantee"] is False


def test_large_operational_replan_uses_real_quantum_new_waves(client, database, monkeypatch):
    day = today() + timedelta(days=1)
    base, vehicle, first = plan(client, database, day)
    original = client.get("/api/plan-versions/" + base["id"]).json()
    ids = [first["id"]]
    for i in range(3):
        payload = order_payload(f"APPEND-{i}")
        payload["window_start"] = str(day) + "T09:00:00+03:00"
        payload["window_end"] = str(day) + "T17:00:00+03:00"
        response = client.post("/api/orders", json=payload, headers={"Idempotency-Key": str(uuid4())})
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])

    def forbidden(*args, **kwargs):
        raise AssertionError("Append-only QAOA replan must not call PyVRP or a patch pool")

    monkeypatch.setattr("app.worker.pyvrp_assign", forbidden)
    monkeypatch.setattr("app.worker.generate_pool", forbidden)
    state = client.get("/api/frontend-state?date=" + str(day)).json()
    response = client.post(
        "/api/planning-runs",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "base_plan_version": base["version_no"],
            "snapshot_id": "revision-" + str(state["revision"]),
            "solver_mode": "qaoa_statevector",
            "date": str(day),
            "qaoa": {"p": 1},
            "stability": {
                "reference_plan_version": base["version_no"],
                "max_changed_existing_assignments": 2,
            },
            "compute_budget": {"max_logical_qubits": 4, "max_total_shots": 45056, "wall_clock_seconds": 60},
        },
    )
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    assert run["result_plan_version_id"]
    assert run["metrics"]["formulation"] == "DECOMPOSED_APPEND_ONLY_QAOA"
    assert run["metrics"]["max_logical_qubits"] <= 4
    assert run["metrics"]["total_shots"] <= 45056
    assert client.get("/api/plan-versions/" + base["id"]).json() == original
    response = client.post(
        "/api/plan-versions/" + run["result_plan_version_id"] + "/publish",
        json={"expected_active_version": base["version_no"]},
    )
    assert response.status_code == 200, response.text
    newer = response.json()
    assert newer["changed_assignments"] == 0
    served = [s["order_id"] for r in newer["routes"] for s in r["stops"] if s["order_id"]]
    assert sorted(served) == sorted(ids)


def test_standalone_dataset_run_keeps_research_pool_semantics(database, account, monkeypatch):
    from app.database.models import Dataset, OptimizationRun
    from app.domain.enums import RunKind, SolverMode, RunStatus

    snapshot = expanded(3)
    snapshot["kind"] = "REPLAN"
    seen = []

    def research_pool(*args, **kwargs):
        seen.append(True)
        raise ValueError("RESEARCH_POOL_SENTINEL")

    monkeypatch.setattr("app.worker.generate_pool", research_pool)
    monkeypatch.setattr("app.worker.matrix_for", lambda *args: snapshot["matrix"])
    with database.transaction() as db:
        dataset = Dataset(
            org_id=account["org_id"],
            created_by=account["user_id"],
            name="Isolated research",
            snapshot=snapshot,
            content_hash="0" * 64,
        )
        db.add(dataset)
        db.flush()
        run = OptimizationRun(
            org_id=account["org_id"],
            created_by=account["user_id"],
            dataset_id=dataset.id,
            kind=RunKind.REPLAN,
            solver_mode=SolverMode.QAOA,
            status=RunStatus.QUEUED,
            snapshot=snapshot,
            change_budget=0,
            config={"seconds": 30, "max_qubits": 1, "max_shots": 1024},
            quantum_config={"backend": "statevector", "p": 1, "maxiter": 8, "final_shots": 128, "seed": 11},
        )
        db.add(run)
        db.flush()
        identity = run.id
    Worker(database).once()
    assert seen
    with database.transaction() as db:
        run = db.get(OptimizationRun, identity)
        assert run.error_code == "RESEARCH_POOL_SENTINEL"
