from dataclasses import dataclass
import numpy as np


@dataclass
class Qubo:
    names: list[str]
    linear: list[float]
    quadratic: dict[tuple[int, int], float]
    constant: float
    pool: dict
    penalty: float
    slack_weights: list[int]

    @property
    def n(self):
        return len(self.names)

    def energy(self, bits):
        return (
            self.constant
            + sum(a * x for a, x in zip(self.linear, bits))
            + sum(b * bits[i] * bits[j] for (i, j), b in self.quadratic.items())
        )

    def objective(self, bits):
        bits = [int(value) for value in bits]
        k = len(self.pool["patches"])
        return sum(p["delta_cost"] * bits[i] for i, p in enumerate(self.pool["patches"])) + self.pool[
            "rho"
        ] * sum(bits[k : k + len(self.pool["new_orders"])])

    def feasible(self, bits, ignore_slack=True):
        bits = [int(value) for value in bits]
        patches = self.pool["patches"]
        k = len(patches)
        selected = [p for i, p in enumerate(patches) if bits[i]]
        for i, identity in enumerate(self.pool["new_orders"]):
            if sum(identity in p["covered_new_order_ids"] for p in selected) + bits[k + i] != 1:
                return False
        for vid in self.pool["broken_vehicles"]:
            if sum(vid in p["affected_vehicle_ids"] for p in selected) != 1:
                return False
        used = []
        for p in selected:
            used += p["affected_vehicle_ids"]
        if len(set(used)) != len(used):
            return False
        changes = sum(p["changed_assignments"] for p in selected)
        if changes > self.pool["budget"]:
            return False
        if not ignore_slack:
            start = k + len(self.pool["new_orders"])
            if (
                changes + sum(w * bits[start + i] for i, w in enumerate(self.slack_weights))
                != self.pool["budget"]
            ):
                return False
        return True

    def ising(self):
        h = np.asarray(self.linear, dtype=float) * -0.5
        j = {}
        constant = self.constant + sum(self.linear) / 2
        for (i, k), value in self.quadratic.items():
            j[i, k] = value / 4
            h[i] -= value / 4
            h[k] -= value / 4
            constant += value / 4
        return h, j, constant

    def artifact(self):
        return {
            "linear": self.linear,
            "quadratic": [[i, j, v] for (i, j), v in sorted(self.quadratic.items())],
            "constant": self.constant,
            "penalty": self.penalty,
            "bit_order": self.names,
            "slack_weights": self.slack_weights,
            "coefficient_convention": "sum_i a_i*x_i + sum_i<j b_ij*x_i*x_j + constant",
            "pool_hash": self.pool.get("hash"),
        }


def build_qubo(pool, max_qubits=16):
    patches = pool["patches"]
    new = pool["new_orders"]
    budget = pool["budget"]
    if budget == 0:
        patches = [p for p in patches if p["changed_assignments"] == 0]
        pool = {**pool, "patches": patches}
    m = budget.bit_length()
    weights = [2**i for i in range(max(0, m - 1))]
    if m:
        weights.append(budget - (2 ** (m - 1) - 1))
    names = (
        ["z_" + str(i) for i in range(len(patches))]
        + ["u_" + str(i) for i in range(len(new))]
        + ["y_" + str(i) for i in range(m)]
    )
    if len(names) > max_qubits:
        raise ValueError("QUBIT_BUDGET_EXCEEDED")
    penalty = sum(abs(p["delta_cost"]) for p in patches) + len(new) * pool["rho"] + 1
    model = Qubo(names, [0.0] * len(names), {}, 0.0, pool, penalty, weights)
    for i, p in enumerate(patches):
        model.linear[i] += p["delta_cost"]
    for i in range(len(new)):
        model.linear[len(patches) + i] += pool["rho"]

    def square(terms, target):
        model.constant += penalty * target**2
        for i, a in terms.items():
            model.linear[i] += penalty * (a * a - 2 * target * a)
        for i, j in __import__("itertools").combinations(sorted(terms), 2):
            model.quadratic[i, j] = model.quadratic.get((i, j), 0) + 2 * penalty * terms[i] * terms[j]

    for index, identity in enumerate(new):
        terms = {i: 1 for i, p in enumerate(patches) if identity in p["covered_new_order_ids"]}
        terms[len(patches) + index] = 1
        square(terms, 1)
    for vid in pool["broken_vehicles"]:
        square({i: 1 for i, p in enumerate(patches) if vid in p["affected_vehicle_ids"]}, 1)
    for i, j in __import__("itertools").combinations(range(len(patches)), 2):
        if set(patches[i]["affected_vehicle_ids"]) & set(patches[j]["affected_vehicle_ids"]):
            model.quadratic[i, j] = model.quadratic.get((i, j), 0) + penalty
    terms = {i: p["changed_assignments"] for i, p in enumerate(patches)}
    terms.update({len(patches) + len(new) + i: w for i, w in enumerate(weights)})
    square(terms, budget)
    return model


def all_energies(model):
    states = np.arange(2**model.n, dtype=np.uint64)
    bits = ((states[:, None] >> np.arange(model.n, dtype=np.uint64)) & 1).astype(np.int8)
    # bits are int8 to save memory; coefficients must be float64 or NumPy 2 raises OverflowError
    # as soon as a penalty weight (e.g. 10002) does not fit in int8.
    energies = np.full(2**model.n, float(model.constant)) + bits @ np.asarray(model.linear, dtype=np.float64)
    for (i, j), v in model.quadratic.items():
        energies += np.float64(v) * bits[:, i] * bits[:, j]
    return bits, energies
