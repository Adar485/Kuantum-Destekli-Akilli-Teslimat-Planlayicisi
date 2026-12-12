from app.optimization.patches import apply_selection
from app.optimization.routing import pyvrp_assign
from app.optimization.validation import build_routes, validate


def source():
    day = "2026-12-01"
    orders = [
        {
            "id": "a",
            "location": {"lat": 41.001, "lng": 29.001},
            "weight_g": 1000,
            "volume_cm3": 1000,
            "service_time_s": 60,
            "ready_at": None,
            "window_start": day + "T09:00:00+03:00",
            "window_end": day + "T17:00:00+03:00",
            "status": "PENDING",
            "loaded_vehicle_id": None,
        },
        {
            "id": "b",
            "location": {"lat": 41.002, "lng": 29.002},
            "weight_g": 1000,
            "volume_cm3": 1000,
            "service_time_s": 60,
            "ready_at": day + "T12:00:00+03:00",
            "window_start": day + "T12:00:00+03:00",
            "window_end": day + "T17:00:00+03:00",
            "status": "PENDING",
            "loaded_vehicle_id": None,
        },
    ]
    return {
        "plan_date": day,
        "now": day + "T08:00:00+03:00",
        "kind": "INITIAL_PLAN",
        "depot": {
            "location": {"lat": 41, "lng": 29},
            "open_time": "08:00",
            "close_time": "18:00",
            "loading_time_s": 600,
        },
        "vehicles": [
            {
                "id": "v",
                "capacity_weight_g": 1000,
                "capacity_volume_cm3": 1000,
                "shift_start": "08:00",
                "shift_end": "18:00",
                "cost_per_km": 1,
                "fixed_cost": 0,
                "is_active": True,
            }
        ],
        "orders": orders,
        "base_routes": [],
        "matrix": {
            "provider": "TEST",
            "distances_m": [[0, 100, 200], [100, 0, 100], [200, 100, 0]],
            "durations_s": [[0, 60, 120], [60, 0, 60], [120, 60, 0]],
        },
    }


def test_pyvrp_multi_wave_and_ready_time():
    snapshot = source()
    assignments, deferred = pyvrp_assign(snapshot, iterations=30000)
    assert not deferred
    routes = build_routes(snapshot, assignments)
    assert len(routes) == 2
    assert validate(snapshot, routes, [], 0) == ([], 0)
    second = next(r for r in routes if any(s.get("order_id") == "b" for s in r["stops"]))
    assert second["start_at"] >= "2026-12-01T12:00:00+03:00"


def test_loaded_packages_cannot_receive_new_order_without_depot_return():
    snapshot = source()
    snapshot["vehicles"][0]["capacity_weight_g"] = 5000
    snapshot["vehicles"][0]["capacity_volume_cm3"] = 5000
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"]]})
    snapshot["orders"][0]["status"] = "LOADED"
    snapshot["orders"][0]["loaded_vehicle_id"] = "v"
    snapshot["base_routes"][0]["stops"][1]["is_locked"] = True
    snapshot["kind"] = "REPLAN"
    invalid = build_routes(snapshot, {"v": [["a", "b"]]})
    issues, _ = validate(snapshot, invalid, [], 0)
    assert any(e["code"] == "PACKAGE_NOT_LOADED" for e in issues)
    valid = build_routes(snapshot, {"v": [["a"], ["b"]]})
    assert validate(snapshot, valid, [], 0) == ([], 0)


def test_independent_validator_rejects_corrupt_distance_and_location():
    snapshot = source()
    routes = build_routes(snapshot, {"v": [["a"], ["b"]]})
    routes[0]["distance_m"] += 1
    routes[0]["stops"][1]["location"] = {"lat": 0, "lng": 0}
    issues, _ = validate(snapshot, routes)
    assert {"DISTANCE_MISMATCH", "DELIVERY_LOCATION"} <= {e["code"] for e in issues}


def test_delivered_prefix_preserves_actual_timestamp_and_committed_schedule():
    snapshot = source()
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"]]})
    old = snapshot["base_routes"][0]["stops"][1]
    old["delivered_at"] = "2026-12-01T08:59:00+03:00"
    old["is_locked"] = True
    snapshot["orders"][0]["status"] = "DELIVERED"
    snapshot["orders"][0]["loaded_vehicle_id"] = "v"
    snapshot["kind"] = "REPLAN"
    snapshot["now"] = "2026-12-01T09:00:00+03:00"
    routes = build_routes(snapshot, {"v": [["a"], ["b"]]})
    assert routes[0]["stops"][1]["delivered_at"] == old["delivered_at"]
    assert validate(snapshot, routes, [], 0) == ([], 0)


def test_cancelled_customer_does_not_shift_pyvrp_customer_indices():
    snapshot = source()
    snapshot["orders"][0]["status"] = "CANCELLED"
    assignments, deferred = pyvrp_assign(snapshot, iterations=3000)
    assert not deferred
    assert assignments == {"v": [["b"]]}
    assert validate(snapshot, build_routes(snapshot, assignments), [], 0) == ([], 0)


def test_no_active_customers_does_not_call_an_empty_solver():
    snapshot = source()
    for order in snapshot["orders"]:
        order["status"] = "CANCELLED"
    assert pyvrp_assign(snapshot) == ({}, [])


def test_replan_schedules_unstarted_base_and_new_vehicle_from_snapshot_time():
    snapshot = source()
    snapshot["vehicles"].append({**snapshot["vehicles"][0], "id": "v2"})
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"]]})
    snapshot.update(kind="REPLAN", now="2026-12-01T10:46:00Z")

    routes = build_routes(snapshot, {"v": [["a"]], "v2": [["b"]]})

    assert [r["start_at"] for r in routes] == ["2026-12-01T10:46:00+00:00"] * 2
    assert routes[0]["stops"][0]["departure_at"] == "2026-12-01T10:56:00+00:00"
    assert validate(snapshot, routes, [], 0) == ([], 0)


def test_replan_selection_refreshes_an_untouched_overdue_wave():
    snapshot = source()
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"], ["b"]]})
    snapshot.update(kind="REPLAN", now="2026-12-01T13:46:00+03:00")
    assert snapshot["base_routes"][-1]["end_at"] < snapshot["now"]

    routes, deferred = apply_selection(snapshot, {"patches": [], "new_orders": []}, [])

    assert routes[0]["start_at"] == snapshot["now"]
    assert routes[1]["start_at"] == routes[0]["end_at"]
    assert validate(snapshot, routes, deferred, 0) == ([], 0)


def test_started_wave_preserves_delivery_before_replan_and_does_not_repeat_vehicle_delay():
    snapshot = source()
    snapshot["vehicles"][0].update(capacity_weight_g=3000, capacity_volume_cm3=3000)
    snapshot["orders"].append({**snapshot["orders"][1], "id": "c"})
    snapshot["orders"][1]["ready_at"] = None
    for key in ("distances_m", "durations_s"):
        matrix = snapshot["matrix"][key]
        for row in matrix:
            row.append(row[2])
        matrix.append(matrix[2].copy())
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a", "b"]]})
    first = snapshot["base_routes"][0]["stops"][1]
    first.update(delivered_at="2026-12-01T13:44:00+03:00", is_locked=True)
    snapshot["orders"][0]["status"] = "DELIVERED"
    snapshot["orders"][1].update(status="LOADED", loaded_vehicle_id="v")
    snapshot.update(kind="REPLAN", now="2026-12-01T13:46:00+03:00", delays={"v": 120})

    routes = build_routes(snapshot, {"v": [["a", "b"], ["c"]]})

    assert routes[0]["start_at"] == snapshot["base_routes"][0]["start_at"]
    assert routes[0]["stops"][1] == first
    assert routes[0]["stops"][2]["arrival_at"] == "2026-12-01T13:49:00+03:00"
    assert routes[1]["start_at"] == routes[0]["end_at"]
    assert routes[1]["stops"][1]["arrival_at"] == "2026-12-01T14:04:00+03:00"
    assert validate(snapshot, routes, [], 0) == ([], 0)


def test_replan_capture_on_another_date_does_not_shift_the_plan_day():
    snapshot = source()
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"], ["b"]]})
    snapshot.update(kind="REPLAN", now="2026-12-02T13:46:00+03:00")

    routes = build_routes(snapshot, {"v": [["a"], ["b"]]})

    assert routes == snapshot["base_routes"]
    assert validate(snapshot, routes, [], 0) == ([], 0)


def test_pyvrp_neighbourhood_respects_replan_clock_and_vehicle_shift():
    snapshot = source()
    snapshot["vehicles"].append({**snapshot["vehicles"][0], "id": "later"})
    snapshot["vehicles"][0]["shift_end"] = "12:00"
    snapshot["orders"][0]["window_end"] = "2026-12-01T13:50:00+03:00"
    snapshot.update(kind="REPLAN", now="2026-12-01T13:46:00+03:00")

    assignments, deferred = pyvrp_assign(snapshot, iterations=3000)

    assert assignments == {"later": [["b"]]}
    assert deferred == ["a"]
    assert validate(snapshot, build_routes(snapshot, assignments), deferred, 0) == ([], 0)
