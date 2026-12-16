from app.domain.enums import OrderStatus


def releasable_order_ids(orders):
    """PLANNED orders that are not loaded onto a vehicle may be planned again."""
    return {o.id for o in orders if o.status == OrderStatus.PLANNED and not o.loaded_vehicle_id}


def release_planned(routes, orders):
    """Drop releasable PLANNED orders from base routes so they are planned like new orders.

    Stops up to the last locked delivery of each route stay frozen; loaded and delivered orders are
    never releasable. Routes left without deliveries are removed. Returns (routes, changed).
    """
    free = releasable_order_ids(orders)
    changed = False
    for route in routes:
        deliveries = [s for s in route["stops"] if s["order_id"]]
        last_locked = max((i for i, s in enumerate(deliveries) if s["is_locked"]), default=-1)
        keep = {s["order_id"] for s in deliveries[: last_locked + 1]}
        remaining = [s for s in route["stops"] if not s["order_id"] or s["order_id"] not in free or s["order_id"] in keep]
        if len(remaining) != len(route["stops"]):
            route["stops"] = remaining
            changed = True
    return [r for r in routes if any(s["order_id"] for s in r["stops"])], changed
