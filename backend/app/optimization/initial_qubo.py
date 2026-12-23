"""Direct vehicle/position QUBO. No classical route solver or route candidate pool.

One departure per active vehicle. Time/ready/shift constraints are enforced by
physical postselection, not falsely described as fully encoded time variables.
"""

import copy
from datetime import timedelta
from functools import reduce
from itertools import combinations
from math import gcd
from .qubo import Qubo
from .validation import build_routes, validate, vehicle_available_at, dt


def layout(snapshot, order_ids=None, vehicle_ids=None):
    if order_ids is None:
        order_ids = snapshot.get("planning_order_ids")
    orders = [
        o
        for o in snapshot["orders"]
        if o["status"] not in {"CANCELLED", "UNSERVICEABLE"} and (order_ids is None or o["id"] in order_ids)
    ]
    vehicles = [
        v for v in snapshot["vehicles"] if v["is_active"] and (vehicle_ids is None or v["id"] in vehicle_ids)
    ]
    if not orders or not vehicles:
        raise ValueError("INITIAL_QUANTUM_INPUT_REQUIRED")
    n = len(orders)
    count = len(vehicles) * n * n
    capacities = []
    for v, vehicle in enumerate(vehicles):
        for demand, capacity in (
            ("weight_g", "capacity_weight_g"),
            ("volume_cm3", "capacity_volume_cm3"),
        ):
            values = [o[demand] for o in orders]
            if sum(values) <= vehicle[capacity]:
                continue
            unit = reduce(gcd, values) or 1
            target = vehicle[capacity] // unit
            scaled = [value // unit for value in values]
            m = target.bit_length()
            weights = [2**i for i in range(max(0, m - 1))]
            if m:
                weights.append(target - (2 ** (m - 1) - 1))
            start = count
            count += m
            capacities.append((v, scaled, target, weights, start))
    return orders, vehicles, count, capacities


def required_qubits(snapshot, order_ids=None, vehicle_ids=None):
    return layout(snapshot, order_ids, vehicle_ids)[2]


class InitialQubo(Qubo):
    def __init__(
        self,
        snapshot,
        max_qubits=16,
        order_ids=None,
        previous_assignments=None,
        vehicle_ids=None,
        extend=None,
        exit_order_ids=None,
    ):
        """``extend`` continues that vehicle's last tour from its last stop instead of the depot;
        ``exit_order_ids`` are the orders visited next, so the group ends near them, not at the depot."""
        sizing = snapshot
        if extend:
            vehicle_ids = [extend]
            loaded = (previous_assignments or {})[extend][-1]
            used = [o for o in snapshot["orders"] if o["id"] in loaded]
            sizing = {
                **snapshot,
                "vehicles": [
                    {
                        **v,
                        "capacity_weight_g": v["capacity_weight_g"] - sum(o["weight_g"] for o in used),
                        "capacity_volume_cm3": v["capacity_volume_cm3"] - sum(o["volume_cm3"] for o in used),
                    }
                    for v in snapshot["vehicles"]
                    if v["id"] == extend
                ],
            }
        orders, vehicles, count, capacities = layout(sizing, order_ids, vehicle_ids)
        if count > min(max_qubits, 16):
            raise ValueError("QUBIT_BUDGET_EXCEEDED")
        names = [
            f"x_{v}_{p}_{i}"
            for v in range(len(vehicles))
            for p in range(len(orders))
            for i in range(len(orders))
        ]
        for v, _, _, weights, start in capacities:
            names += [f"slack_{v}_{start}_{j}" for j in range(len(weights))]
        self.snapshot, self.orders, self.vehicles = snapshot, orders, vehicles
        self.previous_assignments = copy.deepcopy(previous_assignments or {})
        previous_routes = build_routes(snapshot, self.previous_assignments)
        self.available_at = {
            v["id"]: max(
                [vehicle_available_at(snapshot, v)]
                + [dt(r["end_at"]) for r in previous_routes if r["vehicle_id"] == v["id"]]
            )
            for v in vehicles
        }
        self.capacities = capacities
        self.extend = extend
        self.size = len(orders)
        self._feasible_cache = {}
        super().__init__(names, [0.0] * len(names), {}, 0.0, {}, 0.0, [])
        distances = snapshot["matrix"]["distances_m"]
        indices = {o["id"]: i + 1 for i, o in enumerate(snapshot["orders"])}
        origin, departure = 0, None
        if extend:
            tail = [r for r in previous_routes if r["vehicle_id"] == extend][-1]["stops"][-2]
            origin, departure = indices[tail["order_id"]], dt(tail["departure_at"])
        exits = [indices[i] for i in exit_order_ids or []] or [0]

        def onward(a):
            return min(distances[a][b] for b in exits)

        for v, vehicle in enumerate(vehicles):
            rate = float(vehicle.get("cost_per_km", 1)) / 1000
            for p in range(self.size):
                for i, order in enumerate(orders):
                    a = indices[order["id"]]
                    x = self.index(v, p, i)
                    self.linear[x] += onward(a) * rate
                    if p == 0:
                        # A continued tour replaces the old return leg with the leg to this order.
                        lead = distances[origin][a] - (distances[origin][0] if extend else 0)
                        self.linear[x] += lead * rate + (
                            0
                            if self.previous_assignments.get(vehicle["id"])
                            else float(vehicle.get("fixed_cost", 0))
                        )
                    if p + 1 < self.size:
                        for j, other in enumerate(orders):
                            b = indices[other["id"]]
                            self.add(
                                x,
                                self.index(v, p + 1, j),
                                (distances[a][b] - onward(a)) * rate,
                            )
        self.cost_linear = self.linear.copy()
        self.cost_quadratic = self.quadratic.copy()
        self.penalty = 2 * (sum(map(abs, self.linear)) + sum(map(abs, self.quadratic.values()))) + 1
        # Every customer exactly once over every vehicle and position.
        for i in range(self.size):
            self.square(
                {self.index(v, p, i): 1 for v in range(len(vehicles)) for p in range(self.size)},
                1,
            )
        for v in range(len(vehicles)):
            for p in range(self.size):
                # At most one customer per position.
                for i, j in combinations(range(self.size), 2):
                    self.add(
                        self.index(v, p, i),
                        self.index(v, p, j),
                        (self.size + 1) * self.penalty,
                    )
                # Positions form a prefix; an unused slot cannot precede a used slot.
                if p:
                    for j in range(self.size):
                        self.linear[self.index(v, p, j)] += self.penalty
                        for i in range(self.size):
                            self.add(
                                self.index(v, p - 1, i),
                                self.index(v, p, j),
                                -self.penalty,
                            )
        # Exact integer capacity inequalities using gcd-compressed binary slack.
        for v, values, target, weights, start in capacities:
            terms = {self.index(v, p, i): values[i] for p in range(self.size) for i in range(self.size)}
            terms.update({start + j: w for j, w in enumerate(weights)})
            self.square(terms, target)

        # Necessary temporal bounds only. Full global schedules remain independently
        # checked; no triangle inequality is assumed for the directed road matrix.
        durations = snapshot["matrix"]["durations_s"]
        loading = snapshot["depot"]["loading_time_s"]
        for v, vehicle in enumerate(vehicles):
            for i, order in enumerate(orders):
                start = max(
                    self.available_at[vehicle["id"]],
                    dt(order["ready_at"]) if order.get("ready_at") else self.available_at[vehicle["id"]],
                )
                earliest = max(dt(order["window_start"]), start + timedelta(seconds=loading))
                if extend:
                    reach = departure + timedelta(seconds=durations[origin][indices[order["id"]]])
                    earliest = max(dt(order["window_start"]), reach)
                latest = dt(order["window_end"])
                for p in range(self.size):
                    if earliest > latest:
                        self.linear[self.index(v, p, i)] += self.penalty
                    elif (
                        not extend
                        and p == 0
                        and start + timedelta(seconds=loading + durations[0][indices[order["id"]]]) > latest
                    ):
                        self.linear[self.index(v, p, i)] += self.penalty
                    if p + 1 < self.size:
                        for j, other in enumerate(orders):
                            arrival = earliest + timedelta(
                                seconds=order["service_time_s"]
                                + durations[indices[order["id"]]][indices[other["id"]]]
                            )
                            if arrival > dt(other["window_end"]):
                                self.add(
                                    self.index(v, p, i),
                                    self.index(v, p + 1, j),
                                    self.penalty,
                                )

    def index(self, v, p, i):
        return (v * self.size + p) * self.size + i

    def add(self, i, j, value):
        i, j = sorted((i, j))
        self.quadratic[i, j] = self.quadratic.get((i, j), 0.0) + value

    def square(self, terms, target):
        self.constant += self.penalty * target**2
        for i, a in terms.items():
            self.linear[i] += self.penalty * (a * a - 2 * target * a)
        for i, j in combinations(sorted(terms), 2):
            self.add(i, j, 2 * self.penalty * terms[i] * terms[j])

    def objective(self, bits):
        return sum(a * int(x) for a, x in zip(self.cost_linear, bits)) + sum(
            a * int(bits[i]) * int(bits[j]) for (i, j), a in self.cost_quadratic.items()
        )

    def assignments(self, bits):
        result = copy.deepcopy(self.previous_assignments)
        for v, vehicle in enumerate(self.vehicles):
            ids = [
                self.orders[i]["id"]
                for p in range(self.size)
                for i in range(self.size)
                if bits[self.index(v, p, i)]
            ]
            if ids and self.extend:
                result[vehicle["id"]][-1] = result[vehicle["id"]][-1] + ids
            elif ids:
                result.setdefault(vehicle["id"], []).append(ids)
        return result

    def routes(self, bits):
        return build_routes(self.snapshot, self.assignments(bits))

    def feasible(self, bits, ignore_slack=True):
        key = tuple(map(int, bits))
        if key not in self._feasible_cache:
            self._feasible_cache[key] = self._physical_feasible(key)
        if not self._feasible_cache[key]:
            return False
        if not ignore_slack:
            for v, values, target, weights, start in self.capacities:
                used = sum(
                    values[i] * key[self.index(v, p, i)] for p in range(self.size) for i in range(self.size)
                )
                if used + sum(w * key[start + j] for j, w in enumerate(weights)) != target:
                    return False
        return True

    def _physical_feasible(self, bits):
        for i in range(self.size):
            if (
                sum(bits[self.index(v, p, i)] for v in range(len(self.vehicles)) for p in range(self.size))
                != 1
            ):
                return False
        for v in range(len(self.vehicles)):
            unused = False
            for p in range(self.size):
                count = sum(bits[self.index(v, p, i)] for i in range(self.size))
                if count > 1 or (unused and count):
                    return False
                unused = unused or count == 0
        routes = self.routes(bits)
        served = {s["order_id"] for r in routes for s in r["stops"] if s.get("order_id")}
        # Orders outside this group are covered by other groups; the final plan is checked globally.
        outside = [
            o["id"]
            for o in self.snapshot["orders"]
            if o["id"] not in served and o["status"] not in {"CANCELLED", "UNSERVICEABLE"}
        ]
        return not validate(self.snapshot, routes, 0, outside)[0]

    def warm_start_bits(self):
        # Optional deterministic seed only, not an optimised classical base plan.
        bits = [0] * self.n
        used = {}
        for i, order in enumerate(self.orders):
            for v, vehicle in enumerate(self.vehicles):
                weight, volume, position = used.get(v, (0, 0, 0))
                if (
                    weight + order["weight_g"] <= vehicle["capacity_weight_g"]
                    and volume + order["volume_cm3"] <= vehicle["capacity_volume_cm3"]
                ):
                    bits[self.index(v, position, i)] = 1
                    used[v] = (
                        weight + order["weight_g"],
                        volume + order["volume_cm3"],
                        position + 1,
                    )
                    break
        for v, values, target, weights, start in self.capacities:
            remaining = target - sum(
                values[i] * bits[self.index(v, p, i)] for p in range(self.size) for i in range(self.size)
            )
            for j in reversed(range(len(weights))):
                if weights[j] <= remaining:
                    bits[start + j] = 1
                    remaining -= weights[j]
        return bits

    def artifact(self):
        result = {
            **super().artifact(),
            "formulation": "DIRECT_VEHICLE_POSITION",
            "order_ids": [o["id"] for o in self.orders],
            "vehicle_ids": [v["id"] for v in self.vehicles],
            "positions_per_vehicle": self.size,
            "waves_per_vehicle": 1,
            "continues_previous_wave": bool(self.extend),
            "time_constraints": "necessary_quadratic_bounds_and_physical_postselection",
            "previous_wave_count": sum(len(waves) for waves in self.previous_assignments.values()),
            "capacity_constraints": "quadratic_integer_slack",
            "classical_base_plan": False,
        }

        if self.snapshot.get("planning_policy") == "APPEND_ONLY_REPLAN":
            result.pop("classical_base_plan", None)
            result["published_base_plan"] = True
        return result
