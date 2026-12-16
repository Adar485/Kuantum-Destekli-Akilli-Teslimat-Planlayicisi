import copy
import hashlib
import json
from .validation import build_routes, validate, plan_cost, assignment_map, assignments_from_routes, replan_time


def canonical_hash(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    ).hexdigest()


def generate_pool(snapshot, budget, max_qubits, check=lambda: None):
    original = snapshot.get("base_routes", [])
    orders = {o["id"]: o for o in snapshot["orders"]}
    base = assignments_from_routes(original)
    old_assign = assignment_map(original)
    new = [
        i
        for i, o in orders.items()
        if i not in old_assign and o["status"] not in {"CANCELLED", "DELIVERED", "UNSERVICEABLE"}
    ]
    broken = set(snapshot.get("broken_vehicles", []))
    slack_bits = budget.bit_length()
    capacity = max_qubits - len(new) - slack_bits
    if capacity < 1:
        raise ValueError("QUBIT_BUDGET_EXCEEDED")
    patches = []
    seen = set()
    vehicles = [v["id"] for v in snapshot["vehicles"] if v["is_active"]]
    for vid in vehicles:
        base.setdefault(vid, [])

    def add(assignments, affected, generator):
        check()
        affected = set(affected)
        candidate = build_routes(snapshot, assignments)
        covered = [i for i in new if i in assignment_map(candidate)]
        uncovered = set(new) - set(covered)
        issues, changes = validate(snapshot, candidate, budget, uncovered)
        if issues:
            return
        routes = [r for r in candidate if r["vehicle_id"] in affected]
        old = [r for r in original if r["vehicle_id"] in affected]
        delta = round(plan_cost(snapshot, routes) - plan_cost(snapshot, old), 2)
        signature = canonical_hash({"vehicles": sorted(affected), "routes": routes})
        if signature in seen:
            return
        seen.add(signature)
        patches.append(
            {
                "affected_vehicle_ids": sorted(affected),
                "covered_new_order_ids": covered,
                "routes": routes,
                "delta_cost": delta,
                "changed_assignments": changes,
                "is_feasible": True,
                "violations": [],
                "generator": generator,
            }
        )

    # Repair-only alternatives are necessary for K2 even if there is no new order.
    for vid in vehicles:
        if vid in broken:
            add(copy.deepcopy(base), [vid], "KEEP_AND_RESCHEDULE")
    # Candidate neighbourhood widens in deterministic vehicle-distance order.
    for identity in new:
        from .routing import haversine

        ranked = sorted(
            vehicles,
            key=lambda vid: (
                min(
                    [
                        haversine(orders[i]["location"], orders[identity]["location"])
                        for wave in base[vid]
                        for i in wave
                        if i in orders
                    ]
                    + [haversine(snapshot["depot"]["location"], orders[identity]["location"])]
                ),
                vid,
            ),
        )
        for width in (1, 2, len(ranked)):
            for vid in ranked[:width]:
                waves = base[vid]
                for wave_index, wave in enumerate(waves):
                    if any(orders[i].get("loaded_vehicle_id") == vid for i in wave):
                        continue
                    for position in range(len(wave) + 1):
                        proposal = copy.deepcopy(base)
                        proposal[vid][wave_index].insert(position, identity)
                        add(proposal, [vid], "INSERTION")
                proposal = copy.deepcopy(base)
                proposal[vid].append([identity])
                add(proposal, [vid], "NEXT_DEPOT_WAVE")
            if any(identity in p["covered_new_order_ids"] for p in patches):
                break
    # Multi-order insertions avoid limiting a vehicle to one newly arrived order.
    if len(new) > 1:
        for vid in vehicles:
            proposal = copy.deepcopy(base)
            proposal[vid].append(list(new))
            add(proposal, [vid], "BATCH_DEPOT_WAVE")
    # Real cross-vehicle moves: only unloaded, unlocked existing customers may change assignment.
    locked = {s["order_id"] for r in original for s in r["stops"] if s.get("order_id") and s["is_locked"]}
    movable = [
        i
        for i in old_assign
        if i in orders and i not in locked and orders[i]["status"] not in {"LOADED", "DELIVERED", "CANCELLED"}
    ]
    for identity in movable[:40]:
        source = old_assign[identity]
        for target in vehicles:
            if source == target:
                continue
            for incoming in (None, *new):
                proposal = copy.deepcopy(base)
                for wave in proposal[source]:
                    if identity in wave:
                        wave.remove(identity)
                if not proposal[target]:
                    proposal[target] = [[]]
                # A current loaded trip cannot receive a package from another vehicle.
                if any(orders[i].get("loaded_vehicle_id") == target for i in proposal[target][-1]):
                    proposal[target].append([])
                proposal[target][-1].append(identity)
                if incoming:
                    proposal[target][-1].append(incoming)
                add(proposal, [source, target], "CUSTOMER_TRANSFER")
    # PyVRP neighbourhoods may replace only whole unloaded, unlocked vehicle routes.
    # All methods later receive this same persisted candidate pool.
    from .routing import pyvrp_assign

    protected = {
        r["vehicle_id"]
        for r in original
        for s in r["stops"]
        if s.get("order_id")
        and (s["is_locked"] or orders[s["order_id"]]["status"] in {"LOADED", "DELIVERED"})
    }
    unlocked = [v for v in vehicles if v not in protected]
    for width in (1, 2):
        affected = unlocked[:width]
        if len(affected) != width:
            continue
        identities = [
            i
            for i in orders
            if (old_assign.get(i) in affected or i in new) and orders[i]["status"] != "CANCELLED"
        ]
        if not identities:
            continue
        local = copy.deepcopy(snapshot)
        local["orders"] = [orders[i] for i in identities]
        local["vehicles"] = [v for v in snapshot["vehicles"] if v["id"] in affected]
        indices = [0] + [
            1 + next(index for index, o in enumerate(snapshot["orders"]) if o["id"] == i) for i in identities
        ]
        local["matrix"] = {
            "provider": snapshot["matrix"]["provider"],
            **{
                key: [[snapshot["matrix"][key][i][j] for j in indices] for i in indices]
                for key in ("distances_m", "durations_s")
            },
        }
        proposal = copy.deepcopy(base)
        optimized, unserved = pyvrp_assign(local, check=check, iterations=250)
        if any(i not in new for i in unserved):
            continue
        for vid in affected:
            proposal[vid] = optimized.get(vid, [])
        add(proposal, affected, "PYVRP_NEIGHBOURHOOD")
    # Cost sorting plus reserved coverage/repair alternatives; do not silently drop a mandatory repair.
    selected = []

    def reserve(predicate):
        candidate = next(
            (
                p
                for p in sorted(
                    patches, key=lambda p: (p["delta_cost"], p["changed_assignments"], canonical_hash(p))
                )
                if predicate(p)
            ),
            None,
        )
        if candidate and candidate not in selected:
            selected.append(candidate)

    for vid in sorted(broken):
        reserve(lambda p: vid in p["affected_vehicle_ids"])
    for identity in new:
        reserve(lambda p: identity in p["covered_new_order_ids"])
    if len(selected) > capacity:
        raise ValueError("QUBIT_BUDGET_EXCEEDED")
    for patch in sorted(
        patches, key=lambda p: (p["delta_cost"], p["changed_assignments"], canonical_hash(p))
    ):
        if len(selected) >= capacity:
            break
        if patch not in selected:
            selected.append(patch)
    if broken and any(not any(vid in p["affected_vehicle_ids"] for p in selected) for vid in broken):
        return {
            "patches": [],
            "new_orders": new,
            "broken_vehicles": sorted(broken),
            "budget": budget,
            "rho": 1000,
            "generated": len(patches),
            "diagnostics": ["NO_FEASIBLE_REPAIR"],
        }
    pool = {
        "patches": selected,
        "new_orders": new,
        "broken_vehicles": sorted(broken),
        "budget": budget,
        "rho": max(1000, sum(abs(p["delta_cost"]) for p in selected) + 1),
        "generated": len(patches),
    }
    for index, patch in enumerate(selected):
        patch["patch_index"] = index
    pool["hash"] = canonical_hash(pool)
    return pool


def apply_selection(snapshot, pool, bits):
    chosen = [p for i, p in enumerate(pool["patches"]) if bits[i]]
    affected = {v for p in chosen for v in p["affected_vehicle_ids"]}
    unchanged = [r for r in snapshot.get("base_routes", []) if r["vehicle_id"] not in affected]
    if replan_time(snapshot) is not None:
        unchanged = build_routes(snapshot, assignments_from_routes(unchanged))
    routes = unchanged + [r for p in chosen for r in p["routes"]]
    # The internal "skip" bits of the QUBO are not applied here: an order that no chosen patch covers
    # simply is not in the routes, and the worker fails the run when any order is left unplaced.
    return routes
