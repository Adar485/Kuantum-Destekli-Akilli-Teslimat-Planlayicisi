"""Bounded large operational replan: freeze existing assignments, append measured-QAOA waves.

Shared-pool research experiments keep their original comparison model. This path
is intentionally narrower than arbitrary rerouting, and reports that restriction.
"""

import copy
from .initial_planning import solve_initial
from .validation import assignment_map, assignments_from_routes, validate, validation_error_code


def new_order_ids(snapshot):
    old = assignment_map(snapshot.get("base_routes", []))
    return [
        o["id"]
        for o in snapshot["orders"]
        if o["id"] not in old and o["status"] not in {"CANCELLED", "UNSERVICEABLE", "DELIVERED"}
    ]


def needs_append_replan(snapshot, budget, max_qubits):
    # At least one patch bit is needed to serve an incoming customer rather than
    # trivially skipping every new order in a too-small patch-selection model.
    new = new_order_ids(snapshot)
    return bool(new) and len(new) + budget.bit_length() + 1 > max_qubits


def solve_append_replan(
    snapshot,
    config,
    max_qubits,
    max_shots,
    seconds,
    check,
    solver,
    on_partition=lambda metrics, quantum: None,
):
    context = copy.deepcopy(snapshot)
    context["planning_order_ids"] = new_order_ids(snapshot)
    context["planning_assignments"] = assignments_from_routes(snapshot.get("base_routes", []))
    context["planning_policy"] = "APPEND_ONLY_REPLAN"
    if not context["planning_order_ids"]:
        raise ValueError("INITIAL_QUANTUM_INPUT_REQUIRED")

    def annotate(metrics):
        result = dict(metrics)
        result.pop("classical_base_plan", None)
        result.update(
            formulation="DECOMPOSED_APPEND_ONLY_QAOA",
            base_plan_preserved=True,
            replan_policy="FIXED_ASSIGNMENTS_NEW_DEPOT_WAVES",
            changed_assignments=0,
            global_optimality_guarantee=False,
        )
        return result

    result = solve_initial(
        context,
        config,
        max_qubits,
        max_shots,
        seconds,
        check,
        solver,
        lambda metrics, quantum: on_partition(annotate(metrics), quantum),
    )
    result["metrics"] = annotate(result["metrics"])
    issues = validate(snapshot, result["routes"], 0)[0] if result["routes"] else []
    if issues:
        result.update(routes=[], error_code=validation_error_code(issues))
    return result
