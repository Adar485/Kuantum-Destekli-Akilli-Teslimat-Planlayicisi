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
    assignments, unserved = pyvrp_assign(snapshot, iterations=30000)
    assert not unserved
    routes = build_routes(snapshot, assignments)
    assert len(routes) == 2
    assert validate(snapshot, routes, 0) == ([], 0)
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
    issues, _ = validate(snapshot, invalid, 0)
    assert any(e["code"] == "PACKAGE_NOT_LOADED" for e in issues)
    valid = build_routes(snapshot, {"v": [["a"], ["b"]]})
    assert validate(snapshot, valid, 0) == ([], 0)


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
    assert validate(snapshot, routes, 0) == ([], 0)


def test_cancelled_customer_does_not_shift_pyvrp_customer_indices():
    snapshot = source()
    snapshot["orders"][0]["status"] = "CANCELLED"
    assignments, unserved = pyvrp_assign(snapshot, iterations=3000)
    assert not unserved
    assert assignments == {"v": [["b"]]}
    assert validate(snapshot, build_routes(snapshot, assignments), 0) == ([], 0)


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
    assert validate(snapshot, routes, 0) == ([], 0)


def test_replan_selection_refreshes_an_untouched_overdue_wave():
    snapshot = source()
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"], ["b"]]})
    snapshot.update(kind="REPLAN", now="2026-12-01T13:46:00+03:00")
    assert snapshot["base_routes"][-1]["end_at"] < snapshot["now"]

    routes = apply_selection(snapshot, {"patches": [], "new_orders": []}, [])

    assert routes[0]["start_at"] == snapshot["now"]
    assert routes[1]["start_at"] == routes[0]["end_at"]
    assert validate(snapshot, routes, 0) == ([], 0)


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
    assert validate(snapshot, routes, 0) == ([], 0)


def test_replan_capture_on_another_date_does_not_shift_the_plan_day():
    snapshot = source()
    snapshot["base_routes"] = build_routes(snapshot, {"v": [["a"], ["b"]]})
    snapshot.update(kind="REPLAN", now="2026-12-02T13:46:00+03:00")

    routes = build_routes(snapshot, {"v": [["a"], ["b"]]})

    assert routes == snapshot["base_routes"]
    assert validate(snapshot, routes, 0) == ([], 0)


def test_pyvrp_ignores_shift_and_depot_hours_but_respects_replan_clock():
    snapshot = source()
    snapshot["vehicles"][0]["shift_end"] = "12:00"  # before "now": used to make the vehicle unusable
    snapshot["depot"]["close_time"] = "12:00"
    snapshot.update(kind="REPLAN", now="2026-12-01T13:46:00+03:00")

    assignments, unserved = pyvrp_assign(snapshot, iterations=3000)
    routes = build_routes(snapshot, assignments)

    assert unserved == []
    assert sorted(i for waves in assignments.values() for wave in waves for i in wave) == ["a", "b"]
    assert all(r["start_at"] >= snapshot["now"] for r in routes)
    assert validate(snapshot, routes, 0) == ([], 0)


def test_route_starts_exactly_at_the_chosen_distribution_start():
    snapshot = source()
    snapshot["distribution_start"] = "2026-12-01T07:30:00+03:00"
    snapshot["now"] = "2026-12-01T23:50:00+03:00"  # the moment of planning must not matter
    routes = build_routes(snapshot, {"v": [["a"]]})

    assert validate(snapshot, routes, 0, ["b"]) == ([], 0)  # only a patch candidate may skip b
    assert routes[0]["start_at"] == snapshot["distribution_start"]
    assert routes[0]["stops"][0]["arrival_at"] == snapshot["distribution_start"]


def test_pyvrp_vehicles_start_at_the_distribution_start():
    snapshot = source()
    snapshot["distribution_start"] = "2026-12-01T07:30:00+03:00"
    assignments, unserved = pyvrp_assign(snapshot, iterations=3000)
    routes = build_routes(snapshot, assignments)

    assert routes and all(r["start_at"] >= snapshot["distribution_start"] for r in routes)
    assert validate(snapshot, routes, 0) == ([], 0)


def test_without_a_start_time_the_route_leaves_just_in_time_for_its_first_window():
    # Experiments / canonical runs have no distribution start: avoid idling at the depot from midnight.
    snapshot = source()
    routes = build_routes(snapshot, {"v": [["a"]]})

    assert [i["code"] for i in validate(snapshot, routes, 0)[0]] == ["ORDER_COVERAGE"]  # b is not left out silently
    assert validate(snapshot, routes, 0, ["b"]) == ([], 0)  # only a patch candidate may skip it
    stop = routes[0]["stops"][1]
    assert stop["arrival_at"] == stop["service_start_at"] == snapshot["orders"][0]["window_start"]
