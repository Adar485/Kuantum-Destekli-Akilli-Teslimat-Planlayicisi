from datetime import date, datetime
from unittest.mock import Mock

from app.database.models import OptimizationRun, PlanVersion, Route
from app.domain.enums import RunKind
from app.schemas.responses import FrontPlan
from app.services.serialization import frontend_plan


def wave(vehicle, number, start, end):
    start_at = datetime.fromisoformat(f"2026-12-12T{start}:00+03:00")
    end_at = datetime.fromisoformat(f"2026-12-12T{end}:00+03:00")
    return Route(
        vehicle_id=vehicle,
        wave_no=number,
        start_at=start_at,
        end_at=end_at,
        distance_m=28900,
        duration_s=int((end_at - start_at).total_seconds()),
    )


def serialized_routes(waves, kind, now="2026-12-12T10:46:00Z"):
    run = OptimizationRun(id="run", kind=kind, snapshot={"kind": kind.value, "now": now})
    plan = PlanVersion(
        source_run_id=run.id,
        version_no=2,
        base_revision=1,
        plan_date=date(2026, 12, 12),
        created_at=datetime.fromisoformat("2026-12-12T14:00:00+03:00"),
        changed_assignments=0,
        routes=waves,
    )
    db = Mock()
    db.get.return_value = run
    result = FrontPlan.model_validate(frontend_plan(db, plan, source_run=run))
    return {route["vehicleId"]: route for route in result.model_dump(mode="json", exclude_unset=True)["routes"]}


def test_replan_duration_uses_snapshot_time_instead_of_elapsed_shift():
    route = serialized_routes([wave("vehicle", 1, "08:00", "14:37")], RunKind.REPLAN)["vehicle"]

    assert route["distanceKm"] == 28.9
    assert route["durationMinutes"] == 397
    assert route["remainingDurationMinutes"] == 51
    assert route["remainingFrom"] == "2026-12-12T10:46:00Z"
    assert route["startAt"] == "2026-12-12T05:00:00Z"
    assert route["endAt"] == "2026-12-12T11:37:00Z"


def test_remaining_time_spans_upcoming_waves_and_clamps_completed_routes():
    routes = serialized_routes(
        [
            wave("active", 3, "15:00", "15:30"),
            wave("active", 1, "08:00", "09:00"),
            wave("active", 2, "13:30", "14:30"),
            wave("future", 1, "15:00", "15:30"),
            wave("finished", 1, "08:00", "09:00"),
        ],
        RunKind.REPLAN,
    )

    assert routes["active"]["remainingDurationMinutes"] == 104
    assert routes["active"]["endAt"] == "2026-12-12T12:30:00Z"
    assert routes["future"]["remainingDurationMinutes"] == 30
    assert routes["future"]["remainingFrom"] == "2026-12-12T12:00:00Z"
    assert routes["finished"]["remainingDurationMinutes"] == 0


def test_initial_plans_keep_the_full_estimated_duration():
    route = serialized_routes([wave("vehicle", 1, "08:40", "10:00")], RunKind.INITIAL_PLAN)["vehicle"]

    assert route["durationMinutes"] == 80
    assert route["startAt"] == "2026-12-12T05:40:00Z"
    assert route["endAt"] == "2026-12-12T07:00:00Z"
    assert "remainingDurationMinutes" not in route
    assert "remainingFrom" not in route


def test_replan_on_another_day_keeps_the_estimate_for_the_plan_date():
    route = serialized_routes(
        [wave("vehicle", 1, "08:40", "10:00")], RunKind.REPLAN, now="2026-12-13T10:46:00Z"
    )["vehicle"]

    assert route["durationMinutes"] == 80
    assert "remainingDurationMinutes" not in route
