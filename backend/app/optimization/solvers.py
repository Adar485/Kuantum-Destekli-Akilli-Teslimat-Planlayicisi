import time
from collections import Counter
import numpy as np
from .qubo import all_energies


def exact(model, check=lambda: None):
    check()
    bits, energy = all_energies(model)
    valid = [i for i, b in enumerate(bits) if model.feasible(b)]
    if not valid:
        return {"bits": None, "counts": {}, "objective": None}
    index = min(valid, key=lambda i: (model.objective(bits[i]), energy[i], i))
    return {
        "bits": bits[index].tolist(),
        "counts": {"".join(map(str, bits[index].tolist())): 1},
        "objective": model.objective(bits[index]),
    }


def classical(model, mode, shots=45056, seed=11, seconds=30, check=lambda: None):
    if mode == "EXACT":
        return exact(model, check)
    rng = np.random.default_rng(seed)
    deadline = time.monotonic() + seconds
    counts = Counter()
    bits = rng.integers(0, 2, model.n).tolist()
    energy = model.energy(bits)
    for iteration in range(shots):
        if iteration % 128 == 0:
            check()
            if time.monotonic() > deadline:
                break
        if mode == "RANDOM_SAMPLING":
            bits = rng.integers(0, 2, model.n).tolist()
        else:
            candidate = list(bits)
            i = int(rng.integers(model.n))
            candidate[i] = 1 - candidate[i]
            value = model.energy(candidate)
            temperature = max(0.01, model.penalty * (1 - iteration / max(1, shots)) ** 3)
            if value < energy or rng.random() < np.exp(min(0, (energy - value) / temperature)):
                bits, energy = candidate, value
        counts["".join(map(str, bits))] += 1
    feasible = [list(map(int, b)) for b in counts if model.feasible(list(map(int, b)))]
    best = min(feasible, key=model.objective) if feasible else None
    return {
        "bits": best,
        "counts": dict(counts),
        "objective": model.objective(best) if best is not None else None,
    }
