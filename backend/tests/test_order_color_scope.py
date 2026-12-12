from contextlib import nullcontext
from types import SimpleNamespace as Obj
from app.api import road_geometry as api
from app.domain.enums import Role, PlanStatus
from app.services.common import today
from app.database.models import Vehicle


def test_driver_color_index_uses_full_plan_without_leaking_foreign_orders(monkeypatch):
    def stop(sequence, order_id=None):
        return Obj(
            sequence=sequence,
            order_id=order_id,
            stop_type="DELIVERY" if order_id else ("DEPOT_START" if sequence == 0 else "DEPOT_RETURN"),
            lng=29.0 + sequence * 0.001,
            lat=41.0,
        )

    def route(identity, order):
        return Obj(
            id=identity,
            vehicle_id=identity,
            wave_no=1,
            geometry_json=None,
            stops=[stop(0), stop(1, order), stop(2)],
        )

    plan = Obj(
        status=PlanStatus.PUBLISHED,
        plan_date=today(),
        version_no=3,
        source_run_id=None,
        routes=[route("other", "a-foreign"), route("own", "z-own")],
    )

    class DB:
        def get(self, model, identity):
            return (
                Obj(driver_user_id="driver" if identity == "own" else "someone-else")
                if model is Vehicle
                else None
            )

        def scalar(self, *args):
            return None

    def resolve(settings, tenant, points, url):
        legs = [{"type": "LineString", "coordinates": points[i : i + 2]} for i in range(len(points) - 1)]
        return {"provider": "OSRM", "geometry": {"type": "LineString", "coordinates": points}, "legs": legs}

    request = Obj(
        app=Obj(
            state=Obj(
                database=Obj(session_factory=lambda: nullcontext(DB())),
                settings=None,
                road_routes=Obj(resolve=resolve),
            )
        )
    )
    monkeypatch.setattr(api, "plan_lookup", lambda *args: plan)
    p = Obj(role=Role.DRIVER, org_id="org", user_id="driver")
    result = api.road_geometry("3", request, vehicle_id=None, p=p)
    assert len(result["routes"]) == 1
    legs = result["routes"][0]["legs"]
    assert legs[0]["order_id"] == "z-own" and legs[0]["color_index"] == 1
    assert legs[1]["order_id"] is None and legs[1]["color_index"] is None
    assert "a-foreign" not in str(result)
    p.role = Role.ADMIN
    admin = api.road_geometry("3", request, vehicle_id=None, p=p)
    own = next(r for r in admin["routes"] if r["vehicle_id"] == "own")
    assert own["legs"][0]["color_index"] == legs[0]["color_index"]
