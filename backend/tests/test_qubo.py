import itertools
import numpy as np
from app.optimization.qubo import build_qubo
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
