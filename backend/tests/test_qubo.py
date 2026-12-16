import itertools
import numpy as np
from app.optimization.qubo import all_energies, build_qubo
from app.optimization.solvers import exact
from app.optimization.qaoa import solve_qaoa, logical_counts


def pool():
    return {
        "patches": [
            {
                "delta_cost": -4,
                "changed_assignments": 1,
                "affected_vehicle_ids": ["a"],
                "covered_new_order_ids": ["new"],
            },
            {
                "delta_cost": -2,
                "changed_assignments": 0,
                "affected_vehicle_ids": ["a"],
                "covered_new_order_ids": ["new"],
            },
        ],
        "new_orders": ["new"],
        "broken_vehicles": [],
        "budget": 1,
        "rho": 20,
        "hash": "test",
    }


def test_qubo_ising_and_constraints_exhaustively():
    q = build_qubo(pool())
    h, j, c = q.ising()
    for bits in itertools.product([0, 1], repeat=q.n):
        spin = 1 - 2 * np.asarray(bits)
        ising = c + sum(h * spin) + sum(v * spin[a] * spin[b] for (a, b), v in j.items())
        assert abs(ising - q.energy(bits)) < 1e-8
        penalties = q.energy(bits) - q.objective(bits)
        assert (abs(penalties) < 1e-8) == q.feasible(bits, ignore_slack=False)
    assert exact(q)["objective"] == -4


def test_qiskit_bit_order():
    assert logical_counts({"100": 7, "001": 3}) == {"001": 7, "100": 3}


def test_real_aer_standard_and_warm_start():
    q = build_qubo(pool())
    for warm in [False, True]:
        result = solve_qaoa(
            q,
            {
                "backend": "statevector",
                "seed": 11,
                "p": 1,
                "warm_start": warm,
                "final_shots": 128,
                "maxiter": 8,
            },
            128,
            20,
        )
        quantum = result["quantum"]
        assert sum(quantum["counts"].values()) == 128
        assert quantum["n_evaluations"] >= 4
        assert len(quantum["optimal_params"]) == 2
        assert result["metrics"]["total_shots"] == 128


def test_shot_and_noisy_aer_budget_accounting():
    q = build_qubo(pool())
    for mode in ["shots", "noisy"]:
        result = solve_qaoa(
            q, {"backend": mode, "seed": 13, "p": 1, "shots": 128, "final_shots": 128, "maxiter": 8}, 1152, 20
        )
        execution = result["quantum"]
        assert sum(execution["counts"].values()) == 128
        assert result["metrics"]["total_shots"] == 128 * (execution["n_evaluations"] + 1)
        assert result["metrics"]["total_shots"] <= 1152
        assert 0 <= execution["raw_feasible_rate"] <= 1


def test_time_reserve_retains_measured_result_and_skips_incomplete_diagnostics(monkeypatch):
    from types import SimpleNamespace
    from app.optimization import qaoa

    clock = SimpleNamespace(value=0.0)
    monkeypatch.setattr(
        qaoa, "time", SimpleNamespace(perf_counter=lambda: clock.value, sleep=__import__("time").sleep)
    )
    real_state = qaoa.Statevector.from_instruction

    def evaluate(*args, **kwargs):
        result = real_state(*args, **kwargs)
        clock.value += 2.0
        return result

    monkeypatch.setattr(qaoa.Statevector, "from_instruction", evaluate)
    real_aer = qaoa.AerSimulator

    def simulator(*args, **kwargs):
        backend = real_aer(*args, **kwargs)
        run = backend.run

        def final_sample(*args, **kwargs):
            clock.value = 9.6
            return run(*args, **kwargs)

        monkeypatch.setattr(backend, "run", final_sample)
        return backend

    monkeypatch.setattr(qaoa, "AerSimulator", simulator)
    model = build_qubo(pool())
    result = qaoa.solve_qaoa(
        model, {"backend": "statevector", "seed": 11, "p": 1, "maxiter": 30, "final_shots": 512}, 512, 10
    )
    assert 1 <= result["quantum"]["n_evaluations"] < 30
    assert result["bits"] is not None and model.feasible(result["bits"])
    assert result["quantum"]["prob_optimal"] is None
    assert result["metrics"]["optimality_diagnostics_complete"] is False
    assert sum(result["counts"].values()) == 512
    assert clock.value < 10


def test_ibm_setup_time_is_subtracted_from_solver_budget(monkeypatch):
    from types import SimpleNamespace
    from app.optimization import qaoa, ibm

    clock = SimpleNamespace(value=0.0)
    monkeypatch.setattr(
        qaoa, "time", SimpleNamespace(perf_counter=lambda: clock.value, sleep=__import__("time").sleep)
    )

    def provider(*args):
        clock.value += 3
        return SimpleNamespace(
            job_ids=[], circuit_depth=1, two_qubit_gate_count=0, allocated_qubits=1, transpile_ms=0
        )

    monkeypatch.setattr(ibm, "IBMRunner", provider)
    captured = {}

    def solve(model, config, shots, seconds, check, runner):
        captured["seconds"] = seconds
        return {"quantum": {"timing": {"transpile_ms": 0}}, "metrics": {}}

    monkeypatch.setattr(qaoa, "solve_qaoa", solve)
    qaoa.solve_configured_qaoa(None, {"backend": "qpu"}, 128, 10, lambda: None, None)
    assert captured["seconds"] == 7


def test_all_energies_handles_penalties_larger_than_int8():
    # Regression: penalty weights such as 10002 used to overflow the int8 bit matrix under NumPy 2.
    big = pool() | {"rho": 5000}
    q = build_qubo(big)
    assert max(abs(v) for v in q.quadratic.values()) > 127
    bits, energies = all_energies(q)
    for row, energy in zip(bits, energies):
        assert abs(energy - q.energy([int(b) for b in row])) < 1e-6
