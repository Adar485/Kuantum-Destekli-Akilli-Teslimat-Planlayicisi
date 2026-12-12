from itertools import product
from uuid import uuid4
import numpy as np
import pytest
from pydantic import ValidationError
from sqlalchemy import select, func
from app.database.models import CandidatePatch, OptimizationRun
from app.optimization.initial_qubo import InitialQubo, required_qubits
from app.optimization.qaoa import solve_qaoa
from app.optimization.solvers import exact
from app.optimization.validation import plan_cost, validate
from app.schemas.requests import RunCreate
from app.worker import Worker
from test_routing import source
from test_api import depot, vehicle, add_order
from app.services.common import today


def small():
    snapshot = source()
    snapshot["vehicles"][0].update(capacity_weight_g=5000, capacity_volume_cm3=5000)
    # Deliberately asymmetric: route reversal must change the objective.
    snapshot["matrix"]["distances_m"] = [[0, 100, 900], [400, 0, 200], [300, 700, 0]]
    return snapshot


def test_direct_cost_ising_and_structural_penalties():
    model = InitialQubo(small())
    assert model.n == 4
    h, j, c = model.ising()
    feasible = []
    for bits in product([0, 1], repeat=model.n):
        z = 1 - 2 * np.asarray(bits)
        assert model.energy(bits) == pytest.approx(
            c + sum(h * z) + sum(a * z[i] * z[k] for (i, k), a in j.items())
        )
        penalty = model.energy(bits) - model.objective(bits)
        assert penalty >= -1e-8
        assert (abs(penalty) < 1e-8) == model.feasible(bits, ignore_slack=False)
        if model.feasible(bits):
            feasible.append(bits)
            assert model.objective(bits) == pytest.approx(plan_cost(model.snapshot, model.routes(bits)))
    assert len(feasible) == 2
    assert exact(model)["objective"] == pytest.approx(0.6)
    artifact = model.artifact()
    assert artifact["formulation"] == "DIRECT_VEHICLE_POSITION"
    assert artifact["classical_base_plan"] is False


def test_multiple_vehicles_capacity_slack_and_empty_vehicles():
    snapshot = source()
    snapshot["vehicles"].append({**snapshot["vehicles"][0], "id": "w"})
    model = InitialQubo(snapshot)
    assert model.n == 12
    valid = 0
    for bits in product([0, 1], repeat=model.n):
        penalty = model.energy(bits) - model.objective(bits)
        assert penalty >= -1e-8
        assert (abs(penalty) < 1e-8) == model.feasible(bits, ignore_slack=False)
        valid += int(model.feasible(bits, ignore_slack=False))
    assert valid == 2
    # Increasing capacities lets QAOA choose an unused vehicle, without a forced assignment.
    for v in snapshot["vehicles"]:
        v.update(capacity_weight_g=5000, capacity_volume_cm3=5000, fixed_cost=20)
    model = InitialQubo(snapshot)
    best = exact(model)
    assert len(model.routes(best["bits"])) == 1


def test_colliding_slots_cannot_cancel_prefix_penalties():
    snapshot = small()
    snapshot["orders"] += [{**snapshot["orders"][0], "id": "c"}, {**snapshot["orders"][0], "id": "d"}]
    snapshot["matrix"] = {
        "provider": "TEST",
        "distances_m": [[0 if i == j else 100 for j in range(5)] for i in range(5)],
        "durations_s": [[0 if i == j else 60 for j in range(5)] for i in range(5)],
    }
    model = InitialQubo(snapshot)
    bits = [0] * model.n
    for p, i in ((0, 0), (0, 1), (1, 2), (1, 3)):
        bits[model.index(0, p, i)] = 1
    assert not model.feasible(bits)
    assert model.energy(bits) > model.objective(bits)


def test_time_windows_and_single_trip_capacity_are_never_ignored():
    snapshot = small()
    snapshot["orders"][1]["window_end"] = "2026-12-01T09:00:00+03:00"
    assert exact(InitialQubo(snapshot))["bits"] is None
    # This input requires reloading; direct first-plan model intentionally has one trip.
    assert exact(InitialQubo(source()))["bits"] is None


def test_qubit_limit_and_no_previous_plan():
    snapshot = small()
    assert required_qubits(snapshot) == 4
    with pytest.raises(ValueError, match="QUBIT_BUDGET_EXCEEDED"):
        InitialQubo(snapshot, 3)
    assert snapshot["base_routes"] == []
    for mode in ["PYVRP", "QAOA"]:
        body = {"kind": "INITIAL_PLAN", "solver_mode": mode}
        if mode == "QAOA":
            body["quantum_config"] = {"backend": "statevector"}
        assert RunCreate.model_validate(body).solver_mode.value == mode
    with pytest.raises(ValidationError):
        RunCreate.model_validate(
            {
                "kind": "INITIAL_PLAN",
                "solver_mode": "QAOA",
                "quantum_config": {},
                "base_plan_version_id": str(uuid4()),
            }
        )


@pytest.mark.parametrize(
    "backend,warm", [("statevector", False), ("statevector", True), ("shots", False), ("noisy", True)]
)
def test_direct_real_aer(backend, warm):
    model = InitialQubo(small())
    result = solve_qaoa(
        model,
        {
            "backend": backend,
            "seed": 11,
            "p": 1,
            "warm_start": warm,
            "shots": 128,
            "final_shots": 1024,
            "maxiter": 12,
        },
        4096,
        30,
    )
    assert result["bits"] is not None
    assert validate(model.snapshot, model.routes(result["bits"]), [], 0) == ([], 0)
    assert sum(result["counts"].values()) == 1024
    assert result["quantum"]["qubo"]["formulation"] == "DIRECT_VEHICLE_POSITION"
    assert result["metrics"]["total_shots"] <= 4096


@pytest.mark.parametrize("frontend", [False, True])
def test_first_quantum_plan_without_pyvrp_or_patches(client, database, monkeypatch, frontend):
    def forbidden(*args, **kwargs):
        pytest.fail("Initial QAOA must not call a classical route solver or candidate pool")

    monkeypatch.setattr("app.worker.pyvrp_assign", forbidden)
    monkeypatch.setattr("app.worker.generate_pool", forbidden)
    depot(client)
    vehicle(client)
    assert add_order(client).status_code == 201
    if not frontend:
        assert add_order(client, external="TWO").status_code == 201
    if frontend:
        state = client.get("/api/frontend-state").json()
        body = {
            "base_plan_version": 0,
            "snapshot_id": "revision-" + str(state["revision"]),
            "solver_mode": "qaoa_noisy_simulator",
            "stability": {"reference_plan_version": 0, "max_changed_existing_assignments": 0},
            "compute_budget": {"wall_clock_seconds": 60, "max_logical_qubits": 16, "max_total_shots": 45056},
            "qaoa": {"p": 1},
            "date": str(today()),
        }
        path = "/api/planning-runs"
    else:
        path = "/api/runs"
        body = {
            "kind": "INITIAL_PLAN",
            "solver_mode": "QAOA",
            "quantum_config": {"backend": "statevector", "p": 1, "maxiter": 8, "final_shots": 128},
        }
    response = client.post(path, json=body, headers={"Idempotency-Key": str(uuid4())})
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    assert run["result_plan_version_id"], run
    assert run["metrics"]["classical_base_plan"] is False
    assert run["metrics"]["formulation"] == "DIRECT_VEHICLE_POSITION"
    quantum = client.get("/api/runs/" + identity + "/quantum?include=qubo").json()
    assert quantum["n_qubits"] == (1 if frontend else 4)
    with database.transaction() as db:
        assert (
            db.scalar(
                select(func.count()).select_from(CandidatePatch).where(CandidatePatch.run_id == identity)
            )
            == 0
        )
    response = client.post(
        "/api/plan-versions/" + run["result_plan_version_id"] + "/publish",
        json={"expected_active_version": 0},
    )
    assert response.status_code == 200, response.text


def test_frontend_large_initial_is_decomposed_with_one_global_budget(client, database):
    depot(client)
    vehicle(client)
    for i in range(3):
        assert add_order(client, external=f"Q{i}").status_code == 201
    state = client.get("/api/frontend-state").json()
    response = client.post(
        "/api/planning-runs",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "base_plan_version": 0,
            "snapshot_id": "revision-" + str(state["revision"]),
            "solver_mode": "qaoa_statevector",
            "stability": {"reference_plan_version": 0, "max_changed_existing_assignments": 0},
            "compute_budget": {"max_logical_qubits": 4},
            "qaoa": {"p": 1},
            "date": str(today()),
        },
    )
    assert response.status_code == 202, response.text
    identity = response.json()["id"]
    Worker(database).once()
    run = client.get("/api/runs/" + identity).json()
    assert run["status"] == "COMPLETED", run
    assert run["result_plan_version_id"], run
    metrics = run["metrics"]
    assert metrics["formulation"] == "DECOMPOSED_DIRECT_QAOA"
    assert metrics["partition_count"] >= 2
    assert metrics["max_logical_qubits"] <= 4
    assert metrics["total_shots"] <= 45056
    assert metrics["global_optimality_guarantee"] is False
    assert metrics["total_shots"] == sum(part["total_shots"] for part in metrics["quantum_partitions"])
    quantum = client.get("/api/runs/" + identity + "/quantum?include=qubo").json()
    assert quantum["execution_scope"] == "LAST_PARTITION"
    selected = [part for part in metrics["quantum_partitions"] if part["status"] == "SELECTED"]
    assert quantum["partition_index"] == selected[-1]["index"]
    assert quantum["total_shots_all_partitions"] == metrics["total_shots"]
    assert len(quantum["partition_summaries"]) == metrics["partition_count"]
    assert quantum["final_shots"] == selected[-1]["quantum"]["final_shots"]
    assert sum(selected[-1]["quantum"]["counts"].values()) == quantum["final_shots"]
    frontend = client.get("/api/planning-runs/" + identity).json()
    assert "quantum_partitions" not in frontend["metrics"]
    assert len(frontend["metrics"]["partition_summaries"]) == metrics["partition_count"]
    response = client.post(
        "/api/plan-versions/" + run["result_plan_version_id"] + "/publish",
        json={"expected_active_version": 0},
    )
    assert response.status_code == 200, response.text


def test_initial_quantum_migration_preserves_history_and_refuses_lossy_downgrade(database, account):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.orm import Session
    from sqlalchemy import text
    from app.domain.enums import RunKind, SolverMode, RunStatus

    cfg = Config("alembic.ini")
    with database.engine.connect() as conn:
        transaction = conn.begin()
        cfg.attributes["connection"] = conn
        try:
            command.downgrade(cfg, "0006_operations_updates")
            session = Session(bind=conn)
            run = OptimizationRun(
                org_id=account["org_id"],
                created_by=account["user_id"],
                kind=RunKind.INITIAL_PLAN,
                solver_mode=SolverMode.PYVRP,
                status=RunStatus.QUEUED,
                config={"preserved": True},
            )
            session.add(run)
            session.flush()
            identity = run.id
            command.upgrade(cfg, "head")
            row = conn.execute(
                text("SELECT solver_mode,config FROM optimization_runs WHERE id=:id"), {"id": identity}
            ).one()
            assert row.solver_mode == "PYVRP" and row.config == {"preserved": True}
            qrun = OptimizationRun(
                org_id=account["org_id"],
                created_by=account["user_id"],
                kind=RunKind.INITIAL_PLAN,
                solver_mode=SolverMode.QAOA,
                status=RunStatus.QUEUED,
                quantum_config={"backend": "statevector"},
            )
            session.add(qrun)
            session.flush()
            with pytest.raises(RuntimeError, match="Cannot downgrade"):
                command.downgrade(cfg, "0006_operations_updates")
            assert conn.scalar(text("SELECT count(*) FROM optimization_runs")) == 2
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == "0007_initial_quantum"
            session.close()
        finally:
            transaction.rollback()


def test_initial_quantum_failure_never_falls_back_to_classical(client, database, monkeypatch):
    from app.database.models import Vehicle, PlanVersion

    def forbidden(*args, **kwargs):
        pytest.fail("No automatic classical fallback is allowed")

    monkeypatch.setattr("app.worker.pyvrp_assign", forbidden)
    monkeypatch.setattr("app.worker.generate_pool", forbidden)
    depot(client)
    v = vehicle(client)
    add_order(client)
    with database.transaction() as db:
        db.get(Vehicle, v["id"]).capacity_weight_g = 500
    response = client.post(
        "/api/runs",
        headers={"Idempotency-Key": str(uuid4())},
        json={
            "kind": "INITIAL_PLAN",
            "solver_mode": "QAOA",
            "quantum_config": {"backend": "statevector", "p": 1, "maxiter": 8, "final_shots": 128},
        },
    )
    assert response.status_code == 422, response.text
    assert "INITIAL_ORDER_CAPACITY" in response.text
    with database.transaction() as db:
        assert db.scalar(select(func.count()).select_from(PlanVersion)) == 0
        assert db.scalar(select(func.count()).select_from(OptimizationRun)) == 0
