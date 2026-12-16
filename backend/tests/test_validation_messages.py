from app.domain.errors import optimization_error_message
from app.optimization.validation import validation_error_code


def issues(*codes):
    return [{"code": c, "vehicle_id": None, "order_id": None, "message": c} for c in codes]


def test_after_hours_plan_gets_a_time_specific_message():
    code = validation_error_code(issues("TIME_WINDOW", "TIME_WINDOW"))
    assert code == "VALIDATION_TIME_WINDOW"
    assert "zaman aralık" in optimization_error_message(code)


def test_capacity_only_and_mixed_issues():
    assert validation_error_code(issues("CAPACITY_WEIGHT", "CAPACITY_VOLUME")) == "VALIDATION_CAPACITY"
    assert validation_error_code(issues("TIME_WINDOW", "CAPACITY_WEIGHT")) == "VALIDATION_FAILED"
    assert validation_error_code(issues("ORDER_COVERAGE")) == "VALIDATION_FAILED"
    assert validation_error_code([]) == "VALIDATION_FAILED"


def test_unplaceable_orders_get_a_plain_reason_naming_them():
    from app.optimization.validation import unplaced_reasons

    order = {
        "weight_g": 10, "volume_cm3": 10,
        "window_start": "2026-12-15T06:00:00Z", "window_end": "2026-12-15T14:00:00Z",
    }
    snapshot = {
        "kind": "REPLAN",
        "now": "2026-12-15T16:26:00Z",  # 19:26 local, after the 17:00 window end
        "plan_date": "2026-12-15",
        "vehicles": [{"is_active": True, "capacity_weight_g": 100, "capacity_volume_cm3": 100}],
        "orders": [
            {"id": "a", "external_id": "100000000001", **order},
            {"id": "huge", "external_id": "100000000002", **order | {"weight_g": 999, "window_end": "2026-12-15T20:00:00Z"}},
        ],
    }
    reasons, summary = unplaced_reasons(snapshot, ["a", "huge"])
    assert reasons == {"a": "WINDOW_CLOSED", "huge": "CAPACITY"}
    assert "17:00" in summary and "kapasitesine sığmıyor" in summary
    assert "100000000001" in summary and "100000000002" in summary
    assert "ertel" not in summary.lower()


def test_unplaced_orders_lists_selected_orders_missing_from_routes():
    from app.optimization.validation import unplaced_orders

    snapshot = {
        "orders": [
            {"id": "a", "status": "PENDING"},
            {"id": "b", "status": "PENDING"},
            {"id": "c", "status": "CANCELLED"},
        ]
    }
    routes = [{"stops": [{"order_id": "a"}, {"order_id": None}]}]
    assert unplaced_orders(snapshot, routes) == ["b"]


def test_orders_unplaceable_error_carries_its_message():
    from app.domain.errors import OrdersUnplaceable

    error = OrdersUnplaceable("100000000001 sığmıyor")
    assert str(error) == "ORDERS_UNPLACEABLE" and error.message == "100000000001 sığmıyor"
    assert "yerleştirilemedi" in optimization_error_message("ORDERS_UNPLACEABLE")
