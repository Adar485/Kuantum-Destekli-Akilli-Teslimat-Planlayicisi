from copy import deepcopy
from itertools import product
import pytest
from app.optimization.initial_planning import solve_initial, preflight_initial
from app.optimization.initial_qubo import InitialQubo
from app.optimization.validation import validate, plan_cost
from app.optimization.qaoa import solve_configured_qaoa
from test_routing import source


def fake_samples(model, config, shots, seconds, check):
    """Deterministic measured-state fixture; not a production classical fallback."""
    check()
    candidates = [bits for bits in product([0, 1], repeat=model.n) if model.feasible(bits)]
    bits = min(candidates, key=model.objective) if candidates else None
    final = config["final_shots"]
    key = "".join(map(str, bits if bits is not None else [0] * model.n))
    evaluations = config.get("maxiter", 8)
    used = final if config["backend"] == "statevector" else final + evaluations * config["shots"]
    assert used <= shots
    return {
        "bits": bits,
        "counts": {key: final},
        "objective": model.objective(bits) if bits else None,
        "quantum": {
            "backend": config["backend"],
            "n_qubits": model.n,
            "p": config["p"],
            "warm_start": False,
            "shots_per_eval": 0 if config["backend"] == "statevector" else config["shots"],
            "final_shots": final,
            "optimizer": "COBYLA",
            "n_evaluations": evaluations,
            "optimal_params": [0] * (2 * config["p"]),
            "best_energy": 0,
            "qubo": model.artifact(),
            "bit_order": model.names,
            "counts": {key: final},
            "prob_optimal": None,
            "raw_feasible_rate": float(bits is not None),
            "timing": {},
            "seed": 11,
        },
        "metrics": {"total_shots": used},
    }


def config(mode="statevector"):
    return {
        "backend": mode,
        "p": 1,
        "seed": 11,
        "maxiter": 8,
        "shots": 128,
        "final_shots": 128,
    }


def expanded(count=5):
    snap = source()
    template = snap["orders"][0]
    snap["orders"] = [{**deepcopy(template), "id": f"order-{i}"} for i in range(count)]
    snap["vehicles"][0].update(capacity_weight_g=10000, capacity_volume_cm3=10000, fixed_cost=10)
    snap["matrix"]["distances_m"] = [
        [0 if i == j else 100 for j in range(count + 1)] for i in range(count + 1)
    ]
    snap["matrix"]["durations_s"] = [
        [0 if i == j else 60 for j in range(count + 1)] for i in range(count + 1)
    ]
    return snap


def test_large_plan_partitions_and_records_only_real_per_part_counts():
    snap = expanded()
    progress = []
    result = solve_initial(
        snap,
        config(),
        4,
        1024,
        30,
        lambda: None,
        fake_samples,
        lambda metrics, quantum: progress.append((metrics, quantum)),
    )
    assert validate(snap, result["routes"], [], 0) == ([], 0)
    metrics = result["metrics"]
    assert metrics["formulation"] == "DECOMPOSED_DIRECT_QAOA"
    assert metrics["partition_count"] == metrics["completed_partitions"] == 3
    assert metrics["wave_count"] == 3
    assert metrics["global_optimality_guarantee"] is False
    assert metrics["classical_base_plan"] is False
    assert metrics["logical_qubits"] <= 4
    assert metrics["total_shots"] == sum(p["total_shots"] for p in metrics["quantum_partitions"])
    assert sum(result["quantum"]["counts"].values()) == result["quantum"]["final_shots"]
    assert result["quantum"] == metrics["quantum_partitions"][-1]["quantum"]
    assert metrics["partition_index"] == 3 and len(progress) == 3
    assert plan_cost(snap, result["routes"]) == 10.8  # one fixed cost globally
    assert metrics["objective"] == 10.8


def test_capacity_reload_and_previous_timing_are_preserved():
    snap = source()
    snap["vehicles"][0]["fixed_cost"] = 10
    model = InitialQubo(snap, 16, ["b"], {"v": [["a"]]}, ["v"])
    assert model.objective([1]) == pytest.approx(0.4)
    assert model.feasible([1])
    routes = model.routes([1])
    assert len(routes) == 2 and routes[1]["start_at"] >= routes[0]["end_at"]
    assert validate(snap, routes, [], 0) == ([], 0)
    result = solve_initial(snap, config(), 16, 1024, 30, lambda: None, fake_samples)
    assert len(result["routes"]) == 2
    assert validate(snap, result["routes"], [], 0) == ([], 0)


def test_global_infeasibility_never_returns_a_partial_plan():
    snap = source()
    for order in snap["orders"]:
        order.update(
            ready_at=None,
            window_start="2026-12-01T09:00:00+03:00",
            window_end="2026-12-01T09:00:30+03:00",
        )
    result = solve_initial(snap, config(), 16, 1024, 30, lambda: None, fake_samples)
    assert not result["routes"]
    assert result["error_code"] == "INITIAL_ORDER_TIME_WINDOW"
    assert result["metrics"]["completed_partitions"] == 1
    assert result["metrics"]["partition_count"] == 2
    assert result["metrics"]["partition_index"] == 1
    assert result["quantum"] == result["metrics"]["quantum_partitions"][0]["quantum"]


def test_shot_noisy_allocations_share_one_global_budget():
    result = solve_initial(
        expanded(),
        {**config("noisy"), "shots": 1024, "final_shots": 4096, "maxiter": 30},
        4,
        5000,
        30,
        lambda: None,
        fake_samples,
    )
    assert result["routes"]
    assert 0 < result["metrics"]["total_shots"] <= 5000
    for part in result["metrics"]["quantum_partitions"]:
        c = part["config"]
        assert c["maxiter"] >= 8 and c["shots"] >= 128 and c["final_shots"] >= 128
        assert part["total_shots"] == c["shots"] * c["maxiter"] + c["final_shots"]


def test_capacity_preflight_and_cancellation():
    snap = expanded()
    snap["orders"][0]["weight_g"] = 100000
    with pytest.raises(ValueError, match="INITIAL_ORDER_CAPACITY"):
        preflight_initial(snap, 16)

    class Cancelled(Exception):
        pass

    calls = []

    def check():
        calls.append(1)
        if len(calls) > 2:
            raise Cancelled()

    with pytest.raises(Cancelled):
        solve_initial(expanded(), config(), 4, 1024, 30, check, fake_samples)


def test_real_aer_capacity_reload_without_classical_route_solver():
    snap = source()
    result = solve_initial(
        snap,
        {**config(), "final_shots": 512},
        16,
        2048,
        30,
        lambda: None,
        lambda model, c, shots, seconds, check: solve_configured_qaoa(model, c, shots, seconds, check, None),
    )
    assert result["routes"]
    assert len(result["routes"]) == 2
    assert validate(snap, result["routes"], [], 0) == ([], 0)
    assert result["metrics"]["total_shots"] <= 2048


def test_minimum_noisy_budget_preserves_eight_evaluations_for_p3():
    from app.optimization.initial_planning import _allocation

    cfg, budget = _allocation({**config("noisy"), "p": 3, "shots": 1024, "final_shots": 4096}, 1152, 1)
    assert cfg["shots"] == cfg["final_shots"] == 128
    assert cfg["maxiter"] == 8 and budget == 1152


def test_direct_single_group_preserves_requested_restarts_and_diagnostics():
    cfg = {**config(), "restarts": 3, "reference_diagnostics": True}
    result = solve_initial(expanded(1), cfg, 16, 1024, 30, lambda: None, fake_samples)
    assert result["metrics"]["quantum_partitions"][0]["config"] == cfg


def test_callback_time_is_inside_the_orchestrator_deadline(monkeypatch):
    from types import SimpleNamespace
    from app.optimization import initial_planning

    clock = SimpleNamespace(now=0.0)
    monkeypatch.setattr(initial_planning, "time", SimpleNamespace(monotonic=lambda: clock.now))

    def slow_callback(metrics, quantum):
        clock.now += 2

    result = solve_initial(expanded(1), config(), 16, 1024, 1, lambda: None, fake_samples, slow_callback)
    assert result["error_code"] == "COMPUTE_BUDGET_EXCEEDED"
    assert not result["routes"]
    assert result["metrics"]["completed_partitions"] == 1


def test_qpu_timeout_preserves_partial_telemetry_and_marks_unknown_shots():
    calls = []
    persisted = []

    def solver(model, cfg, shots, seconds, check):
        calls.append(1)
        if len(calls) == 2:
            raise TimeoutError("QPU_QUEUE_TIMEOUT")
        return fake_samples(model, cfg, shots, seconds, check)

    result = solve_initial(
        source(),
        config(),
        16,
        2048,
        30,
        lambda: None,
        solver,
        lambda m, q: persisted.append(m),
    )
    assert result["error_code"] == "QPU_QUEUE_TIMEOUT"
    assert result["metrics"]["shot_accounting_complete"] is False
    assert persisted[-1]["partition_failure_code"] == "QPU_QUEUE_TIMEOUT"
    assert result["metrics"]["completed_partitions"] == 1
    assert not result["routes"]


def test_measured_failure_is_retained_before_any_success():
    def no_valid_measurement(model, cfg, shots, seconds, check):
        result = fake_samples(model, cfg, shots, seconds, check)
        result["bits"] = None
        result["quantum"]["counts"] = {"0" * model.n: cfg["final_shots"]}
        return result

    result = solve_initial(expanded(1), config(), 16, 1024, 30, lambda: None, no_valid_measurement)
    assert result["error_code"] == "NO_FEASIBLE_QUANTUM_SAMPLE"
    assert result["quantum"] is not None
    assert result["metrics"]["representative_status"] == "NO_FEASIBLE_SELECTION"
    assert result["metrics"]["partition_index"] == 1


def test_partition_order_compares_timezone_instants():
    from app.optimization.initial_planning import partition_orders

    snap = expanded(2)
    snap["orders"][0].update(window_start="2026-12-01T08:00:00+00:00", window_end="2026-12-01T09:00:00+00:00")
    snap["orders"][1].update(window_start="2026-12-01T08:00:00+03:00", window_end="2026-12-01T11:00:00+03:00")
    assert partition_orders(snap, 1) == [["order-1"], ["order-0"]]
