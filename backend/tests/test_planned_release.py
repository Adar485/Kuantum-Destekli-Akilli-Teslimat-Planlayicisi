from types import SimpleNamespace

from app.domain.enums import OrderStatus
from app.services.planned_release import release_planned, releasable_order_ids


def order(identity, status, loaded_vehicle_id=None):
    return SimpleNamespace(id=identity, status=status, loaded_vehicle_id=loaded_vehicle_id)


def stop(order_id, locked=False):
    return {"order_id": order_id, "is_locked": locked}


def route(vehicle, *stops):
    return {"vehicle_id": vehicle, "stops": [stop(None), *stops, stop(None)]}


def ids(routes):
    return [[s["order_id"] for s in r["stops"] if s["order_id"]] for r in routes]


def test_only_unloaded_planned_orders_are_releasable():
    orders = [
        order("p", OrderStatus.PLANNED),
        order("pl", OrderStatus.PLANNED, "v1"),
        order("l", OrderStatus.LOADED, "v1"),
        order("d", OrderStatus.DELIVERED),
        order("n", OrderStatus.PENDING),
    ]
    assert releasable_order_ids(orders) == {"p"}


def test_planned_orders_leave_routes_and_empty_routes_vanish():
    routes = [route("v1", stop("a"), stop("b")), route("v2", stop("c"))]
    orders = [order("a", OrderStatus.PLANNED), order("b", OrderStatus.PLANNED), order("c", OrderStatus.PLANNED)]
    result, changed = release_planned(routes, orders)
    assert changed and result == []


def test_loaded_delivered_and_locked_orders_stay_frozen():
    routes = [route("v1", stop("a"), stop("b", True), stop("c"), stop("d"), stop("e"))]
    orders = [
        order("a", OrderStatus.PLANNED),
        order("b", OrderStatus.PLANNED),
        order("c", OrderStatus.PLANNED),
        order("d", OrderStatus.LOADED, "v1"),
        order("e", OrderStatus.PLANNED, "v1"),
    ]
    result, changed = release_planned(routes, orders)
    assert changed
    assert ids(result) == [["a", "b", "d", "e"]]


def test_nothing_changes_when_no_planned_orders():
    routes = [route("v1", stop("a"))]
    result, changed = release_planned(routes, [order("a", OrderStatus.LOADED, "v1")])
    assert not changed and ids(result) == [["a"]]
