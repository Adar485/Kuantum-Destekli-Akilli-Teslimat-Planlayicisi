from datetime import date

from app.optimization.distribution_start import distribution_start_at, start_time_message
from app.optimization.validation import build_routes, replan_time, vehicle_available_at

START = distribution_start_at(date(2026, 5, 4), "08:30")


def order(identity, external, end, status="NEW"):
    return {"id": identity, "external_id": external, "window_end": end, "status": status}


def test_all_orders_fit_start_returns_no_message():
    orders = [order("a", "S-1", "2026-05-04T12:00:00+03:00")]
    assert start_time_message(orders, START) == (None, [])


def test_closed_orders_named_with_start_time():
    orders = [
        order("a", "S-1", "2026-05-04T08:00:00+03:00"),
        order("b", "S-2", "2026-05-04T09:00:00+03:00"),
        order("c", "S-3", "2026-05-04T07:00:00+03:00", "CANCELLED"),
        order("d", "S-4", "2026-05-04T07:00:00+03:00", "DELIVERED"),
    ]
    message, ids = start_time_message(orders, START)
    assert ids == ["S-1"]
    assert "08:30" in message and "S-1" in message and "S-2" not in message


def snapshot(kind="INITIAL_PLAN", **extra):
    base = {"plan_date": "2026-05-04", "kind": kind, "now": "2026-05-04T23:10:00+03:00"}
    return base | extra


def test_available_at_uses_distribution_start_not_now():
    snap = snapshot("REPLAN", distribution_start=START.isoformat())
    assert vehicle_available_at(snap, {}) == START
    assert replan_time(snap) == START


def test_fallback_without_start_is_day_start():
    snap = snapshot()
    assert vehicle_available_at(snap, {}).isoformat() == "2026-05-04T00:00:00+03:00"


def test_route_starts_exactly_at_distribution_start():
    depot = {"loading_time_s": 600, "location": {"lat": 0, "lng": 0}}
    snap = snapshot(
        distribution_start=START.isoformat(),
        depot=depot,
        matrix={"durations_s": [[0, 60], [60, 0]], "distances_m": [[0, 100], [100, 0]]},
        vehicles=[{"id": "v1"}],
        orders=[
            {
                "id": "o1",
                "status": "NEW",
                "ready_at": None,
                "window_start": "2026-05-04T14:00:00+03:00",
                "window_end": "2026-05-04T18:00:00+03:00",
                "weight_g": 1,
                "volume_cm3": 1,
                "service_time_s": 60,
                "location": {"lat": 0, "lng": 0},
            }
        ],
    )
    routes = build_routes(snap, {"v1": [["o1"]]})
    assert routes[0]["start_at"] == START.isoformat()
