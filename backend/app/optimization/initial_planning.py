"""Bounded measured-QAOA initial planning with depot reload waves.

Grouping is deterministic classical preprocessing, not a classical route solution:
a short closed tour through all orders (road distances, nearest neighbour + 2-opt/or-opt)
is cut into consecutive groups, so each group is a tight cluster and consecutive groups are
adjacent. A group continues the previous group's tour while the vehicle still has room.
Each appended group's vehicle assignment and order comes from a measured QAOA
bitstring. No cross-partition global optimum or full quantum routing is claimed.
"""

import copy
import math
import time
import numpy as np
from .initial_qubo import InitialQubo, required_qubits
from .validation import build_routes, validate, validation_error_code, plan_cost, vehicle_available_at, dt


def eligible_orders(snapshot):
    selected = snapshot.get("planning_order_ids")
    return [
        o
        for o in snapshot["orders"]
        if o["status"] not in {"CANCELLED", "UNSERVICEABLE"} and (selected is None or o["id"] in selected)
    ]


def preflight_initial(snapshot, max_qubits):
    orders = eligible_orders(snapshot)
    vehicles = [v for v in snapshot["vehicles"] if v["is_active"]]
    if not orders or not vehicles:
        raise ValueError("INITIAL_QUANTUM_INPUT_REQUIRED")
    if max_qubits < 1:
        raise ValueError("QUBIT_BUDGET_EXCEEDED")
    for order in orders:
        if not any(
            order["weight_g"] <= v["capacity_weight_g"] and order["volume_cm3"] <= v["capacity_volume_cm3"]
            for v in vehicles
        ):
            raise ValueError("INITIAL_ORDER_CAPACITY")
    return {
        "direct_required_qubits": required_qubits(snapshot),
        "minimum_partition_qubits": 1,
        "decomposition_available": True,
    }


def _fleet(snapshot, ids, assignments, max_qubits):
    selected = [o for o in eligible_orders(snapshot) if o["id"] in ids]
    previous = build_routes(snapshot, assignments)

    def key(v):
        available = max(
            [vehicle_available_at(snapshot, v)]
            + [dt(r["end_at"]) for r in previous if r["vehicle_id"] == v["id"]]
        )
        return (
            available,
            float(v.get("fixed_cost", 0)) if not assignments.get(v["id"]) else 0,
            v["id"],
        )

    ranked = sorted(
        [
            v
            for v in snapshot["vehicles"]
            if v["is_active"]
            and any(
                o["weight_g"] <= v["capacity_weight_g"] and o["volume_cm3"] <= v["capacity_volume_cm3"]
                for o in selected
            )
        ],
        key=key,
    )
    limit = max_qubits // (len(selected) ** 2)
    if not limit:
        return None
    weight = sum(o["weight_g"] for o in selected)
    volume = sum(o["volume_cm3"] for o in selected)
    # When the preferred vehicles cannot carry the group, one that carries it alone still can,
    # even if it is busy and only comes first after a reload.
    alone = next(
        (
            [v["id"]]
            for v in ranked
            if weight <= v["capacity_weight_g"] and volume <= v["capacity_volume_cm3"]
        ),
        None,
    )
    mandatory = []
    for o in selected:
        candidates = [
            v
            for v in ranked
            if o["weight_g"] <= v["capacity_weight_g"] and o["volume_cm3"] <= v["capacity_volume_cm3"]
        ]
        if not candidates:
            return alone
        choice = next((v for v in mandatory if v in candidates), candidates[0])
        if choice not in mandatory:
            mandatory.append(choice)
    if len(mandatory) > limit:
        return alone
    fleet = mandatory + [v for v in ranked if v not in mandatory][: max(0, limit - len(mandatory))]
    while fleet and required_qubits(snapshot, ids, [v["id"] for v in fleet]) > max_qubits:
        removable = [v for v in reversed(fleet) if v not in mandatory]
        if not removable:
            return alone
        fleet.remove(removable[0])
    if weight > sum(v["capacity_weight_g"] for v in fleet) or volume > sum(
        v["capacity_volume_cm3"] for v in fleet
    ):
        return alone
    return [v["id"] for v in fleet]


def _distances(snapshot, orders):
    """Symmetric road distances between the depot (row 0) and the given orders."""
    places = [snapshot["depot"]["location"]] + [o["location"] for o in orders]
    matrix = (snapshot.get("matrix") or {}).get("distances_m")
    if matrix is not None:
        position = {o["id"]: i + 1 for i, o in enumerate(snapshot["orders"])}
        index = [0] + [position[o["id"]] for o in orders]
        full = np.asarray(matrix, dtype=float)[np.ix_(index, index)]
    else:
        lat = np.radians([p["lat"] for p in places])
        lng = np.radians([p["lng"] for p in places])
        a = (
            np.sin((lat[:, None] - lat[None, :]) / 2) ** 2
            + np.cos(lat)[:, None] * np.cos(lat)[None, :] * np.sin((lng[:, None] - lng[None, :]) / 2) ** 2
        )
        full = 6371008.8 * 2 * np.arcsin(np.sqrt(np.minimum(1.0, a)))
    return (full + full.T) / 2


def _two_opt(tour, dist):
    improved = False
    m = len(tour)
    for i in range(m - 2):
        t = np.asarray(tour)
        a, b = t[i], t[i + 1]
        js = np.arange(i + 2, m)
        c, d = t[js], t[(js + 1) % m]
        delta = dist[a, c] + dist[b, d] - dist[a, b] - dist[c, d]
        k = int(np.argmin(delta))
        if delta[k] < -1e-9:
            j = int(js[k])
            tour[i + 1 : j + 1] = tour[i + 1 : j + 1][::-1]
            improved = True
    return improved


def _or_opt(tour, dist):
    improved = False
    for length in (1, 2, 3):
        i = 1
        while i + length <= len(tour):
            seg = tour[i : i + length]
            rest = tour[:i] + tour[i + length :]
            before, after = tour[i - 1], tour[(i + length) % len(tour)]
            removal = dist[before, seg[0]] + dist[seg[-1], after] - dist[before, after]
            best_cost, best = -1e-9, None
            for k in range(len(rest)):
                x, y = rest[k], rest[(k + 1) % len(rest)]
                if x == before:
                    continue
                base = dist[x, y] + removal
                for cost, moved in (
                    (dist[x, seg[0]] + dist[seg[-1], y] - base, seg),
                    (dist[x, seg[-1]] + dist[seg[0], y] - base, seg[::-1]),
                ):
                    if cost < best_cost:
                        best_cost, best = cost, (k, moved)
            if best:
                k, moved = best
                tour[:] = rest[: k + 1] + moved + rest[k + 1 :]
                improved = True
            i += 1
    return improved


def _short_tour(snapshot, orders, check=lambda: None):
    """Orders in the visiting order of a short closed tour from the depot (deterministic)."""
    if len(orders) <= 2:
        return list(orders)
    dist = _distances(snapshot, orders)
    tour, left = [0], set(range(1, len(orders) + 1))
    while left:
        nearest = min(left, key=lambda j: (dist[tour[-1], j], j))
        tour.append(nearest)
        left.remove(nearest)
    for _ in range(100):
        check()
        moved = _two_opt(tour, dist)
        moved = _or_opt(tour, dist) or moved
        if not moved:
            break
    if dist[0, tour[1]] > dist[0, tour[-1]]:
        tour[1:] = tour[:0:-1]
    return [orders[j - 1] for j in tour[1:]]


def partition_orders(snapshot, max_qubits, check=lambda: None, proximity=True):
    """Keep the full direct problem if it fits; otherwise neighbour (or deadline) groups."""
    preflight_initial(snapshot, max_qubits)
    def urgency(o):
        return (
            dt(o["window_end"]),
            dt(o["window_start"]),
            o["location"]["lat"],
            o["location"]["lng"],
            o["id"],
        )

    orders = sorted(eligible_orders(snapshot), key=urgency)
    if proximity:
        orders = _short_tour(snapshot, orders, check)
    ids = [o["id"] for o in orders]
    if required_qubits(snapshot) <= max_qubits and _fleet(
        snapshot, ids, snapshot.get("planning_assignments", {}), max_qubits
    ):
        return [ids]
    groups = []
    while ids:
        check()
        group = []
        for identity in ids[: max(1, math.isqrt(max_qubits))]:
            proposed = group + [identity]
            if _fleet(snapshot, proposed, snapshot.get("planning_assignments", {}), max_qubits) is None:
                break
            group = proposed
        if not group:
            # A capacity-feasible singleton always has a one-qubit fleet option.
            group = [ids[0]]
        groups.append(group)
        ids = ids[len(group) :]
    if proximity:
        # Stable sort: groups with equal deadlines stay in tour order, so consecutive groups are neighbours.
        rank = {o["id"]: (dt(o["window_end"]), dt(o["window_start"])) for o in eligible_orders(snapshot)}
        groups.sort(key=lambda group: min(rank[i] for i in group))
    return groups


def _continuable(snapshot, assignments, vehicle_id, ids):
    """Whether these orders still fit into the vehicle's open tour."""
    if not vehicle_id:
        return False
    vehicle = next(v for v in snapshot["vehicles"] if v["id"] == vehicle_id)
    carried = set(assignments[vehicle_id][-1]) | set(ids)
    orders = [o for o in snapshot["orders"] if o["id"] in carried]
    return (
        sum(o["weight_g"] for o in orders) <= vehicle["capacity_weight_g"]
        and sum(o["volume_cm3"] for o in orders) <= vehicle["capacity_volume_cm3"]
    )


def _allocation(config, remaining_shots, remaining_groups, preserve_original=False):
    budget = remaining_shots // max(1, remaining_groups)
    cfg = copy.deepcopy(config)
    local = cfg["backend"] == "statevector" or (cfg["backend"] == "qpu" and cfg.get("optimize_on") == "simulator")
    requested = cfg.get("final_shots", 4096) + (
        0 if local else cfg.get("shots", 1024) * cfg.get("maxiter", 30) * cfg.get("restarts", 1)
    )
    if preserve_original and requested <= budget:
        return cfg, budget
    cfg["reference_diagnostics"] = False
    cfg["restarts"] = 1
    if local:
        if budget < 128:
            raise ValueError("SHOT_BUDGET_EXCEEDED")
        cfg["final_shots"] = min(cfg.get("final_shots", 4096), budget)
    else:
        if budget < 128 * 9:
            raise ValueError("SHOT_BUDGET_EXCEEDED")
        cfg["final_shots"] = min(cfg.get("final_shots", 4096), max(128, budget // 4), budget - 8 * 128)
        cfg["shots"] = min(cfg.get("shots", 1024), max(128, (budget - cfg["final_shots"]) // 8))
        cfg["maxiter"] = min(cfg.get("maxiter", 30), (budget - cfg["final_shots"]) // cfg["shots"])
    return cfg, budget


def solve_initial(
    snapshot,
    config,
    max_qubits,
    max_shots,
    seconds,
    check,
    solver,
    on_partition=lambda metrics, quantum: None,
):
    """Returns no partial plan on any failure. One global time/shot envelope."""
    deadline = time.monotonic() + seconds
    queue = partition_orders(snapshot, max_qubits, check)
    initial_groups = len(queue)
    fallback = partition_orders(snapshot, max_qubits, check, proximity=False)
    # Only worth retrying in deadline order when that actually gives other groups.
    fallback = fallback if len(queue) > 1 and fallback != queue else None
    policy = "proximity_tour_groups_continued_in_one_tour"
    open_vehicle = None  # vehicle whose last tour, created by this run, may be continued
    separate = False
    originally_oversized = required_qubits(snapshot) > max_qubits
    assignments = copy.deepcopy(snapshot.get("planning_assignments", {}))
    executions = []
    representative = None
    used_shots = 0
    accounting_complete = True
    last_index = None
    representative_status = None

    def metrics(error=None):
        routes = build_routes(snapshot, assignments)
        decomposed = (
            originally_oversized
            or len(executions) != 1
            or initial_groups != 1
            or len(routes) > len([v for v in snapshot["vehicles"] if v["is_active"]])
        )
        result = {
            "formulation": "DECOMPOSED_DIRECT_QAOA" if decomposed else "DIRECT_VEHICLE_POSITION",
            "classical_base_plan": False,
            "global_optimality_guarantee": False,
            "partitioning_policy": policy,
            "continued_partitions": sum(
                e["status"] == "SELECTED" and e["continues_tour"] for e in executions
            ),
            "partition_count": len(executions),
            "completed_partitions": sum(e["status"] == "SELECTED" for e in executions),
            "partition_index": last_index,
            "representative_status": representative_status,
            "wave_count": len(routes),
            "logical_qubits": max([e["quantum"]["n_qubits"] for e in executions if e.get("quantum")] + [0]),
            "max_logical_qubits": max(
                [e["quantum"]["n_qubits"] for e in executions if e.get("quantum")] + [0]
            ),
            "total_shots": used_shots,
            "shot_accounting_complete": accounting_complete,
            "n_evaluations": sum(e["quantum"]["n_evaluations"] for e in executions if e.get("quantum")),
            "sample_count": sum(sum(e["quantum"]["counts"].values()) for e in executions if e.get("quantum")),
            "quantum_partitions": copy.deepcopy(executions),
            "partition_boundaries": [
                {
                    "index": e["index"],
                    "order_ids": e["order_ids"],
                    "vehicle_ids": e["vehicle_ids"],
                    "status": e["status"],
                }
                for e in executions
            ],
        }
        if not error and not queue:
            result["objective"] = plan_cost(snapshot, routes)
        if error:
            result["partition_failure_code"] = error
        return result

    while queue:
        check()
        ids = queue.pop(0)
        extend = (
            open_vehicle
            if not separate
            and len(ids) ** 2 <= max_qubits
            and _continuable(snapshot, assignments, open_vehicle, ids)
            else None
        )
        separate = False
        fleet = [extend] if extend else _fleet(snapshot, ids, assignments, max_qubits)
        if not fleet:
            return {
                "routes": [],
                "quantum": representative,
                "metrics": metrics("INITIAL_ORDER_CAPACITY"),
                "error_code": "INITIAL_ORDER_CAPACITY",
            }
        following = queue[0] if queue else []
        # End near the next group only if it can really join this tour.
        room = extend or (len(fleet) == 1 and fleet[0])
        if following and room:
            trial = {**assignments, room: assignments[room][:-1] + [assignments[room][-1] + ids]} if extend \
                else {**assignments, room: [*assignments.get(room, []), ids]}
            following = following if _continuable(snapshot, trial, room, following) else []
        options = {"extend": extend, "exit_order_ids": following}
        try:
            model = InitialQubo(snapshot, max_qubits, ids, assignments, fleet, **options)
        except ValueError:
            # Remaining capacity needs more slack qubits than available: start a new tour.
            if not extend:
                raise
            queue.insert(0, ids)
            separate = True
            continue
        submitted = False
        try:
            part_config, part_shots = _allocation(
                config,
                max_shots - used_shots,
                len(queue) + 1,
                preserve_original=initial_groups == 1
                and not originally_oversized
                and not executions
                and not queue,
            )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ValueError("COMPUTE_BUDGET_EXCEEDED")
            part_seconds = remaining / (len(queue) + 1)
            submitted = True
            result = solver(model, part_config, part_shots, part_seconds, check)
        except (ValueError, TimeoutError) as exc:
            code = str(exc).split(":")[0]
            if code not in {
                "COMPUTE_BUDGET_EXCEEDED",
                "SHOT_BUDGET_EXCEEDED",
                "QPU_QUEUE_TIMEOUT",
                "QPU_TIME_LIMIT",
            }:
                raise
            accounting_complete = accounting_complete and not submitted
            on_partition(metrics(code), representative)
            return {
                "routes": [],
                "quantum": representative,
                "metrics": metrics(code),
                "error_code": code,
            }
        actual_shots = result.get("metrics", {}).get("total_shots", 0)
        if not isinstance(actual_shots, int) or actual_shots < 0 or actual_shots > part_shots:
            raise ValueError("SHOT_ACCOUNTING_INVALID")
        used_shots += actual_shots
        selected = result.get("bits")
        if selected is not None and not model.feasible(selected):
            raise ValueError("INVALID_QUANTUM_SELECTION")
        entry = {
            "index": len(executions) + 1,
            "order_ids": ids,
            "vehicle_ids": fleet,
            "continues_tour": bool(extend),
            "status": "SELECTED" if selected is not None else "NO_FEASIBLE_SELECTION",
            "total_shots": actual_shots,
            "config": part_config,
            "quantum": copy.deepcopy(result["quantum"]),
            "metrics": copy.deepcopy(result.get("metrics", {})),
            "selected_bits": selected,
        }
        executions.append(entry)
        if selected is None:
            if representative_status != "SELECTED":
                representative = copy.deepcopy(result["quantum"])
                representative_status = "NO_FEASIBLE_SELECTION"
                last_index = entry["index"]
            if extend:
                queue.insert(0, ids)
                separate = True
                continue
            if len(ids) > 1:
                middle = len(ids) // 2
                queue[:0] = [ids[:middle], ids[middle:]]
                on_partition(metrics(), representative)
                if time.monotonic() > deadline:
                    on_partition(metrics("COMPUTE_BUDGET_EXCEEDED"), representative)
                    return {
                        "routes": [],
                        "quantum": representative,
                        "metrics": metrics("COMPUTE_BUDGET_EXCEEDED"),
                        "error_code": "COMPUTE_BUDGET_EXCEEDED",
                    }
                continue
            # Distinguish true singleton schedule impossibility from stochastic
            # failure to observe a feasible state. This never supplies a result.
            possible = False
            for v in range(len(model.vehicles)):
                trial = [0] * model.n
                trial[model.index(v, 0, 0)] = 1
                possible = possible or model.feasible(trial)
            code = "NO_FEASIBLE_QUANTUM_SAMPLE" if possible else "INITIAL_ORDER_TIME_WINDOW"
            if fallback:
                # Neighbour order cannot meet the time windows: redo in deadline order.
                queue, fallback = fallback, None
                policy = "deadline_groups_after_proximity_failed"
                assignments = copy.deepcopy(snapshot.get("planning_assignments", {}))
                open_vehicle = None
                for e in executions:
                    e["status"] = "DISCARDED" if e["status"] == "SELECTED" else e["status"]
                on_partition(metrics(), representative)
                continue
            on_partition(metrics(code), representative)
            return {
                "routes": [],
                "quantum": representative,
                "metrics": metrics(code),
                "error_code": code,
            }
        previous = assignments
        assignments = model.assignments(selected)
        changed = [v for v in assignments if assignments[v] != previous.get(v)]
        open_vehicle = changed[-1] if changed else open_vehicle
        representative = copy.deepcopy(result["quantum"])
        representative_status = "SELECTED"
        last_index = entry["index"]
        on_partition(metrics(), representative)
        if time.monotonic() > deadline:
            on_partition(metrics("COMPUTE_BUDGET_EXCEEDED"), representative)
            return {
                "routes": [],
                "quantum": representative,
                "metrics": metrics("COMPUTE_BUDGET_EXCEEDED"),
                "error_code": "COMPUTE_BUDGET_EXCEEDED",
            }
    check()
    routes = build_routes(snapshot, assignments)
    issues = validate(snapshot, routes, 0)[0]
    if issues:
        code = validation_error_code(issues)
        return {
            "routes": [],
            "quantum": representative,
            "metrics": metrics(code),
            "error_code": code,
        }
    if time.monotonic() > deadline:
        on_partition(metrics("COMPUTE_BUDGET_EXCEEDED"), representative)
        return {
            "routes": [],
            "quantum": representative,
            "metrics": metrics("COMPUTE_BUDGET_EXCEEDED"),
            "error_code": "COMPUTE_BUDGET_EXCEEDED",
        }
    final_metrics = metrics()
    if len(executions) == 1:
        final_metrics.update(executions[0]["metrics"])
        final_metrics["selected_bits"] = executions[0]["selected_bits"]
        final_metrics["qubo"] = executions[0]["quantum"]["qubo"]
        for key in ("raw_feasible_rate", "prob_optimal", "best_energy"):
            value = executions[0]["quantum"].get(key)
            if value is not None:
                final_metrics[key] = value
    return {"routes": routes, "quantum": representative, "metrics": final_metrics}
