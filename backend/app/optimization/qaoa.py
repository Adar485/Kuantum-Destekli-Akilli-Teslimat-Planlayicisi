"""QAOA / warm-start QAOA with real Aer execution and an explicit sampling budget."""

import math
import time
import numpy as np
from scipy.optimize import minimize
from qiskit import QuantumCircuit, transpile
from qiskit.quantum_info import Statevector
from qiskit_aer import AerSimulator
from qiskit_aer.noise import NoiseModel, depolarizing_error
from .qubo import all_energies


class BudgetReached(Exception):
    pass


def circuit(model, params, warm=False):
    h, j, _ = model.ising()
    scale = max([abs(v) for v in h] + [abs(v) for v in j.values()] + [1.0])
    layers = len(params) // 2
    qc = QuantumCircuit(model.n)
    theta = None
    if warm:
        # Heuristic seed only: the exact optimum is never used to initialise QAOA.
        if hasattr(model, "warm_start_bits"):
            bits = model.warm_start_bits()
        else:
            bits = [0] * model.n
            used = set()
            changes = 0
            covered = set()
            for index, patch in sorted(
                enumerate(model.pool["patches"]), key=lambda pair: pair[1]["delta_cost"]
            ):
                if (
                    used.intersection(patch["affected_vehicle_ids"])
                    or changes + patch["changed_assignments"] > model.pool["budget"]
                ):
                    continue
                if covered.intersection(patch["covered_new_order_ids"]):
                    continue
                if (
                    patch["delta_cost"] >= 0
                    and not patch["covered_new_order_ids"]
                    and not set(patch["affected_vehicle_ids"]).intersection(model.pool["broken_vehicles"])
                ):
                    continue
                bits[index] = 1
                used.update(patch["affected_vehicle_ids"])
                covered.update(patch["covered_new_order_ids"])
                changes += patch["changed_assignments"]
            start = len(model.pool["patches"])
            for i, identity in enumerate(model.pool["new_orders"]):
                bits[start + i] = int(identity not in covered)
            remaining = model.pool["budget"] - changes
            for i in reversed(range(len(model.slack_weights))):
                weight = model.slack_weights[i]
                if weight <= remaining:
                    bits[start + len(model.pool["new_orders"]) + i] = 1
                    remaining -= weight
        theta = [2 * math.asin(math.sqrt(0.75 if bit else 0.25)) for bit in bits]
        for i, value in enumerate(theta):
            qc.ry(value, i)
    else:
        qc.h(range(model.n))
    for layer in range(layers):
        gamma, beta = params[layer], params[layers + layer]
        for i, value in enumerate(h):
            if value:
                qc.rz(2 * gamma * value / scale, i)
        for (i, k), value in j.items():
            if value:
                qc.rzz(2 * gamma * value / scale, i, k)
        for i in range(model.n):
            if warm:
                qc.ry(-theta[i], i)
                qc.rz(-2 * beta, i)
                qc.ry(theta[i], i)
            else:
                qc.rx(2 * beta, i)
    return qc


def logical_counts(raw):
    if not isinstance(raw, dict) or any(not isinstance(key, str) for key in raw):
        raise ValueError("QUANTUM_COUNTS_INVALID")
    counts = {bitstring.replace(" ", "")[::-1]: value for bitstring, value in raw.items()}
    if len(counts) != len(raw):
        raise ValueError("QUANTUM_COUNTS_INVALID")
    return counts


def checked_counts(counts, n, shots):
    """Validate logical-order binary counts before evaluating any measured state."""
    if not isinstance(counts, dict) or not counts:
        raise ValueError("QUANTUM_COUNTS_INVALID")
    if any(
        not isinstance(key, str)
        or len(key) != n
        or set(key) - {"0", "1"}
        or isinstance(value, bool)
        or not isinstance(value, (int, np.integer))
        or value < 0
        for key, value in counts.items()
    ):
        raise ValueError("QUANTUM_COUNTS_INVALID")
    if sum(counts.values()) != shots:
        raise ValueError("QUANTUM_COUNTS_INVALID")
    return {key: int(value) for key, value in counts.items() if value}


def wait_aer(job, deadline, check):
    """Poll cancellation/time while Aer works; cancellation is best effort."""
    try:
        while not job.in_final_state():
            check()
            if time.perf_counter() >= deadline:
                raise ValueError("COMPUTE_BUDGET_EXCEEDED")
            time.sleep(min(0.05, max(0, deadline - time.perf_counter())))
        check()
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            raise ValueError("COMPUTE_BUDGET_EXCEEDED")
        return job.result(timeout=remaining if math.isfinite(remaining) else None)
    except BaseException:
        try:
            job.cancel()
        except Exception:
            pass
        raise


def solve_qaoa(model, config, max_total_shots, seconds, check=lambda: None, qpu=None):
    if not 1 <= model.n <= 16:
        raise ValueError("QUBIT_BUDGET_EXCEEDED")
    started = time.perf_counter()
    deadline = started + seconds
    # Leave time for final sampling, feasibility checks and diagnostic bookkeeping.
    optimization_deadline = deadline - min(15.0, max(1.0, seconds * 0.30))
    last_evaluation_seconds = 0.0
    best_probabilities = None
    rng = np.random.default_rng(config["seed"])
    mode = config["backend"]
    # Hybrid QPU run: parameters are optimised on the ideal local simulator, only sampling uses the QPU.
    optimizer_mode = "statevector" if mode == "qpu" and config.get("optimize_on") == "simulator" else mode
    p = config["p"]
    eval_shots = config.get("shots", 1024)
    final_shots = config.get("final_shots", 4096)
    n_evaluations = 0
    used_shots = 0
    best_params = None
    best_value = float("inf")
    build_ms = 0
    transpile_ms = 0
    noise = None
    if mode == "noisy":
        noise = NoiseModel()
        noise.add_all_qubit_quantum_error(depolarizing_error(0.001, 1), ["rz", "sx", "x"])
        noise.add_all_qubit_quantum_error(depolarizing_error(0.01, 2), ["cx"])
    backend = (
        None
        if mode == "qpu"
        else AerSimulator(
            noise_model=noise,
            seed_simulator=config["seed"],
            max_parallel_threads=1,
            basis_gates=["rz", "sx", "x", "cx"],
        )
    )
    reference = config.get("reference_diagnostics")
    reference = optimizer_mode == "statevector" if reference is None else bool(reference)
    bits, energies = all_energies(model) if optimizer_mode == "statevector" or reference else (None, None)

    def guard():
        check()
        if time.perf_counter() + last_evaluation_seconds >= optimization_deadline:
            raise BudgetReached()

    def sample(params, shots):
        nonlocal build_ms, transpile_ms
        begin = time.perf_counter()
        qc = circuit(model, params, config.get("warm_start", False))
        qc.measure_all()
        build_ms += (time.perf_counter() - begin) * 1000
        begin = time.perf_counter()
        if mode == "qpu":
            if qpu is None:
                raise ValueError("QPU_NOT_CONFIGURED")
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                raise ValueError("COMPUTE_BUDGET_EXCEEDED")
            return checked_counts(qpu(qc, shots, remaining), model.n, shots)
        compiled = transpile(
            qc,
            backend,
            optimization_level=1,
            seed_transpiler=config["seed"],
        )
        transpile_ms += (time.perf_counter() - begin) * 1000
        check()
        if time.perf_counter() >= deadline:
            raise ValueError("COMPUTE_BUDGET_EXCEEDED")
        job = backend.run(compiled, shots=shots, seed_simulator=config["seed"] + n_evaluations)
        raw = wait_aer(job, deadline, check).get_counts()
        return checked_counts(logical_counts(raw), model.n, shots)

    def objective(params):
        nonlocal n_evaluations, used_shots, best_params, best_value, build_ms
        nonlocal last_evaluation_seconds, best_probabilities
        guard()
        evaluation_started = time.perf_counter()
        if optimizer_mode != "statevector" and used_shots + eval_shots + final_shots > max_total_shots:
            raise BudgetReached()
        if optimizer_mode == "statevector":
            begin = time.perf_counter()
            state = Statevector.from_instruction(circuit(model, params, config.get("warm_start", False)))
            build_ms += (time.perf_counter() - begin) * 1000
            probabilities = state.probabilities()
            value = float(np.dot(probabilities, energies))
        else:
            counts = sample(params, eval_shots)
            used_shots += eval_shots
            value = (
                sum(model.energy(list(map(int, key))) * count for key, count in counts.items()) / eval_shots
            )
        n_evaluations += 1
        if value < best_value:
            best_value = value
            best_params = np.asarray(params).copy()
            if optimizer_mode == "statevector":
                best_probabilities = probabilities
        last_evaluation_seconds = time.perf_counter() - evaluation_started
        return value

    optimize_started = time.perf_counter()
    for restart in range(config.get("restarts", 1)):
        params = rng.uniform(0, np.pi, 2 * p)
        try:
            minimize(
                objective,
                params,
                method="COBYLA",
                options={"maxiter": config.get("maxiter", 30), "rhobeg": 0.5},
            )
        except BudgetReached:
            break
    optimize_ms = (time.perf_counter() - optimize_started) * 1000
    if best_params is None:
        raise ValueError("COMPUTE_BUDGET_EXCEEDED")
    check()
    if used_shots + final_shots > max_total_shots:
        raise ValueError("SHOT_BUDGET_EXCEEDED")
    sample_started = time.perf_counter()
    counts = sample(best_params, final_shots)
    used_shots += final_shots
    sample_ms = (time.perf_counter() - sample_started) * 1000
    feasible = [list(map(int, key)) for key in counts if model.feasible(list(map(int, key)))]
    best = min(feasible, key=model.objective) if feasible else None
    # Reference-optimum diagnostics are optional; they must not consume the time
    # reserved for retaining the measured solution. Never use partial enumeration
    # as an exact optimum and never select unmeasured classical states as a result.
    diagnostic_deadline = deadline - min(2.0, max(0.25, seconds * 0.05))
    valid_states = []
    diagnostics_complete = reference
    for index, state in enumerate(bits if reference else []):
        if index % 256 == 0 and time.perf_counter() >= diagnostic_deadline:
            diagnostics_complete = False
            break
        if model.feasible(state):
            valid_states.append((index, model.objective(state)))
    optimum = min((value for _, value in valid_states), default=None) if diagnostics_complete else None

    def optimal(key):
        state = list(map(int, key))
        return optimum is not None and model.feasible(state) and abs(model.objective(state) - optimum) < 1e-7

    prob_optimal = (
        sum(value for key, value in counts.items() if optimal(key)) / final_shots
        if optimum is not None
        else None
    )
    ideal_prob_optimal = None
    if optimizer_mode == "statevector" and optimum is not None:
        ideal_prob_optimal = float(
            sum(best_probabilities[i] for i, value in valid_states if abs(value - optimum) < 1e-7)
        )
        if mode == "statevector":
            prob_optimal = ideal_prob_optimal
    compiled = circuit(model, best_params, config.get("warm_start", False))
    if mode != "qpu":
        compiled = transpile(compiled, basis_gates=["rz", "sx", "x", "cx"], seed_transpiler=config["seed"])

    check()
    if time.perf_counter() > deadline:
        raise ValueError("COMPUTE_BUDGET_EXCEEDED")
    return {
        "bits": best,
        "objective": model.objective(best) if best is not None else None,
        "counts": counts,
        "quantum": {
            # Keys here must match quantum_executions columns (stored as-is).
            "backend": mode,
            "n_qubits": model.n,
            "p": p,
            "warm_start": config.get("warm_start", False),
            "shots_per_eval": 0 if optimizer_mode == "statevector" else eval_shots,
            "final_shots": final_shots,
            "optimizer": "COBYLA",
            "n_evaluations": n_evaluations,
            "optimal_params": best_params.tolist(),
            "best_energy": best_value,
            "qubo": model.artifact(),
            "bit_order": model.names,
            "counts": counts,
            "prob_optimal": prob_optimal,
            "raw_feasible_rate": sum(
                count for key, count in counts.items() if model.feasible(list(map(int, key)))
            )
            / final_shots,
            "timing": {
                "build_ms": build_ms,
                "transpile_ms": transpile_ms,
                "optimize_ms": optimize_ms,
                "sample_ms": sample_ms,
                "total_ms": (time.perf_counter() - started) * 1000,
            },
            "seed": config["seed"],
        },
        "metrics": {
            "total_shots": used_shots,
            "optimizer_backend": optimizer_mode,
            "ideal_prob_optimal": ideal_prob_optimal,
            "optimality_diagnostics_complete": diagnostics_complete,
            "optimality_diagnostics_requested": reference,
            "circuit_depth": compiled.depth(),
            "two_qubit_gate_count": sum(
                instruction.operation.num_qubits == 2 for instruction in compiled.data
            ),
            "noise_model": "depolarizing_1q_0.001_2q_0.01" if mode == "noisy" else None,
        },
    }


def solve_configured_qaoa(model, config, max_shots, seconds, check, settings):
    """Shared simulation/QPU dispatch for initial planning and replanning."""
    configured_started = time.perf_counter()
    provider = None
    if config["backend"] == "qpu":
        from .ibm import IBMRunner

        if getattr(settings, "ibm_quantum_optimizer", "device") == "simulator":
            config = {**config, "optimize_on": "simulator"}
        provider = IBMRunner(settings, check, config.get("seed"))
    remaining = seconds - (time.perf_counter() - configured_started)
    if remaining <= 0:
        raise ValueError("COMPUTE_BUDGET_EXCEEDED")
    result = solve_qaoa(model, config, max_shots, remaining, check, provider)
    if provider:
        result["quantum"]["provider_job_id"] = provider.job_ids[-1] if provider.job_ids else None
        result["metrics"].update(
            provider_job_ids=provider.job_ids,
            circuit_depth=provider.circuit_depth,
            two_qubit_gate_count=provider.two_qubit_gate_count,
            allocated_qubits=provider.allocated_qubits,
            qpu_device=getattr(provider, "device_name", None),
            qpu_quantum_seconds=getattr(provider, "quantum_seconds", None),
            qpu_error_suppression=getattr(provider, "error_suppression", None),
        )
        result["quantum"]["timing"]["transpile_ms"] += provider.transpile_ms
    return result
