from datetime import datetime, timezone
from types import SimpleNamespace

from app.schemas.responses import FrontPlan
from app.services.serialization import frontend_plan


def plan_for(*vehicles):
    start = datetime(2026, 12, 12, 8, tzinfo=timezone.utc)
    return SimpleNamespace(
        org_id="test-org",
        version_no=1,
        base_revision=1,
        created_at=start,
        plan_date=start.date(),
        changed_assignments=0,
        source_run_id=None,
        routes=[
            SimpleNamespace(
                vehicle_id=vehicle,
                wave_no=wave,
                start_at=start,
                end_at=start,
                stops=[],
                distance_m=0,
                duration_s=0,
                geometry_json=None,
            )
            for wave, vehicle in enumerate(vehicles, start=1)
        ],
    )


def test_vehicle_colors_are_assigned_before_driver_scope():
    plan = plan_for("van-b", "van-a", "van-b")
    full = frontend_plan(None, plan)
    assert {r["vehicleId"]: r["vehicleColorIndex"] for r in full["routes"]} == {"van-a": 0, "van-b": 1}

    scoped = FrontPlan.model_validate(frontend_plan(None, plan, "van-b")).model_dump(exclude_unset=True)
    assert len(scoped["routes"]) == 1
    assert scoped["routes"][0]["vehicleId"] == "van-b"
    assert scoped["routes"][0]["vehicleColorIndex"] == 1


def test_unused_selected_vehicle_enables_fleet_colors_without_creating_a_route():
    plan = plan_for("van-b", "van-b")
    assert "vehicleColorIndex" not in frontend_plan(None, plan)["routes"][0]

    single = SimpleNamespace(snapshot={"selected_vehicle_ids": ["van-b"]})
    assert "vehicleColorIndex" not in frontend_plan(None, plan, source_run=single)["routes"][0]

    multi = SimpleNamespace(snapshot={"selected_vehicle_ids": ["van-b", "van-a"]})
    result = frontend_plan(None, plan, source_run=multi)
    assert len(result["routes"]) == 1
    assert result["routes"][0]["vehicleId"] == "van-b"
    assert result["routes"][0]["vehicleColorIndex"] == 1
