import json
from uuid import uuid4
import httpx
import pytest
from sqlalchemy import select
from app.config import Settings
from app.services.road_routes import RoadRoutes
from app.domain.errors import DomainError
from app.database.models import PlanVersion, Route, Membership, Vehicle, Organization
from app.domain.enums import Role
from test_workflows import plan

POINTS = [[39.17, 38.67], [39.18, 38.68], [39.17, 38.67]]
LINE = {
    "type": "LineString",
    "coordinates": [[39.17, 38.67], [39.175, 38.67], [39.18, 38.68], [39.17, 38.67]],
}

LEG_LINES = [
    {"type": "LineString", "coordinates": LINE["coordinates"][:3]},
    {"type": "LineString", "coordinates": LINE["coordinates"][2:]},
]


def osrm_body():
    return {
        "code": "Ok",
        "routes": [
            {"geometry": LINE, "legs": [{"steps": [{"geometry": geometry}]} for geometry in LEG_LINES]}
        ],
    }


def transport(monkeypatch, handler):
    real = httpx.Client
    monkeypatch.setattr(
        "app.services.road_routes.httpx.Client",
        lambda **kwargs: real(transport=httpx.MockTransport(handler), **kwargs),
    )


def settings():
    return Settings(_env_file=None, app_env="test", geoapify_api_key="private-test-key")


def test_osrm_preserves_waypoint_order_and_caches_by_tenant(monkeypatch):
    calls = []

    def respond(request):
        calls.append(request)
        assert str(request.url.path).endswith("39.17,38.67;39.18,38.68;39.17,38.67")
        assert request.url.params["overview"] == "full" and request.url.params["geometries"] == "geojson"
        assert request.url.params["steps"] == "true"
        return httpx.Response(200, json=osrm_body())

    transport(monkeypatch, respond)
    service = RoadRoutes()
    result = service.resolve(settings(), "org-1", POINTS, "https://router.project-osrm.org")
    assert result == {"provider": "OSRM", "geometry": LINE, "legs": LEG_LINES}
    service.resolve(settings(), "org-1", POINTS, "https://router.project-osrm.org")
    assert len(calls) == 1
    service.resolve(settings(), "org-2", POINTS, "https://router.project-osrm.org")
    assert len(calls) == 2


def test_geoapify_fallback_never_optimizes_stops_and_hides_key(monkeypatch):
    def respond(request):
        if request.url.host == "router.project-osrm.org":
            raise httpx.ReadTimeout("request failed", request=request)
        assert request.url.host == "api.geoapify.com"
        assert request.url.params["waypoints"] == "38.67,39.17|38.68,39.18|38.67,39.17"
        assert request.url.params["optimize_stops"] == "false"
        assert request.url.params["mode"] == "drive"
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {
                            "type": "MultiLineString",
                            "coordinates": [leg["coordinates"] for leg in LEG_LINES],
                        },
                        "properties": {"legs": [{}, {}]},
                    }
                ]
            },
        )

    transport(monkeypatch, respond)
    result = RoadRoutes().resolve(settings(), "org", POINTS, "https://router.project-osrm.org")
    assert result["provider"] == "GEOAPIFY"
    assert result["geometry"]["type"] == "MultiLineString"
    assert result["legs"] == LEG_LINES
    assert "private-test-key" not in json.dumps(result)


def test_provider_failure_does_not_generate_straight_lines(monkeypatch):
    transport(monkeypatch, lambda request: httpx.Response(503, text="private-test-key"))
    with pytest.raises(DomainError) as caught:
        RoadRoutes().resolve(settings(), "org", POINTS, "https://router.project-osrm.org")
    assert caught.value.code == "ROAD_GEOMETRY_UNAVAILABLE"
    assert "private-test-key" not in caught.value.message


def test_untrusted_url_is_not_requested_and_bad_geometry_is_rejected(monkeypatch):
    calls = []

    def respond(request):
        calls.append(request.url.host)
        return httpx.Response(200, json={"features": [{"geometry": {"type": "Polygon", "coordinates": []}}]})

    transport(monkeypatch, respond)
    with pytest.raises(DomainError):
        RoadRoutes().resolve(settings(), "org", POINTS, "http://untrusted.invalid")
    assert calls == ["api.geoapify.com"]


def test_existing_plan_geometry_is_read_only_and_network_holds_no_db_connection(
    client, database, monkeypatch
):
    published, vehicle, order = plan(client, database)
    calls = []

    def resolve(*args):
        assert database.engine.pool.checkedout() == 0
        calls.append(args)
        return {"provider": "OSRM", "geometry": LINE, "legs": LEG_LINES}

    monkeypatch.setattr(client.app.state.road_routes, "resolve", resolve)
    response = client.get(f"/api/v1/plan-versions/{published['id']}/road-geometry?vehicle_id={vehicle['id']}")
    assert response.status_code == 200, response.text
    assert response.json()["routes"][0]["geometry"] == LINE
    legs = response.json()["routes"][0]["legs"]
    assert [leg["order_id"] for leg in legs] == [order["id"], None]
    assert [leg["to_sequence"] for leg in legs] == [1, 2]
    assert [leg["stop_type"] for leg in legs] == ["DELIVERY", "DEPOT_RETURN"]
    assert len(calls[0][2]) == 3  # depot, delivery, depot: exact persisted order.
    with database.session_factory() as db:
        assert db.get(PlanVersion, published["id"]).status.value == "PUBLISHED"
        assert db.scalar(select(Route).where(Route.plan_version_id == published["id"])).geometry is None

    def unavailable(*args):
        raise DomainError(503, "ROAD_GEOMETRY_UNAVAILABLE", "Unavailable")

    monkeypatch.setattr(client.app.state.road_routes, "resolve", unavailable)
    body = client.get(f"/api/v1/plan-versions/{published['id']}/road-geometry").json()
    assert body["routes"][0]["geometry"] is None
    assert body["routes"][0]["error"] == "ROAD_GEOMETRY_UNAVAILABLE"


def test_road_geometry_is_scoped_to_org_and_driver_vehicle(client, database, account, monkeypatch):
    published, vehicle, _ = plan(client, database)
    monkeypatch.setattr(
        client.app.state.road_routes, "resolve", lambda *args: {"provider": "OSRM", "geometry": LINE}
    )
    with database.transaction() as db:
        other = Organization(name="Other organization")
        db.add(other)
        db.flush()
        target = PlanVersion(
            org_id=other.id, created_by=account["user_id"], plan_date=__import__("datetime").date.today()
        )
        db.add(target)
        db.flush()
        other_plan_id = target.id
    assert client.get(f"/api/v1/plan-versions/{other_plan_id}/road-geometry").status_code == 404
    with database.transaction() as db:
        member = db.scalar(select(Membership).where(Membership.user_id == account["user_id"]))
        member.role = Role.DRIVER
    assert client.get(f"/api/v1/plan-versions/{published['id']}/road-geometry").status_code == 404
    with database.transaction() as db:
        db.get(Vehicle, vehicle["id"]).driver_user_id = account["user_id"]
    assert client.get(f"/api/v1/plan-versions/{published['id']}/road-geometry").status_code == 200
    assert (
        client.get(f"/api/v1/plan-versions/{published['id']}/road-geometry?vehicle_id={uuid4()}").status_code
        == 404
    )


def test_provider_leg_count_and_order_are_not_guessed(monkeypatch):
    def respond(request):
        if request.url.host == "router.project-osrm.org":
            body = osrm_body()
            body["routes"][0]["legs"] = body["routes"][0]["legs"][:1]
            return httpx.Response(200, json=body)
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"type": "MultiLineString", "coordinates": [LINE["coordinates"]]},
                        "properties": {"legs": [{}, {}]},
                    }
                ]
            },
        )

    transport(monkeypatch, respond)
    with pytest.raises(DomainError, match="ROAD_GEOMETRY_UNAVAILABLE"):
        RoadRoutes().resolve(settings(), "org", POINTS, "https://router.project-osrm.org")


def test_osrm_step_boundaries_and_road_snapping(monkeypatch):
    def respond(request):
        body = osrm_body()
        # A snapped building entrance differs by metres; a zero-length arrival
        # step is valid and must not make an artificial connection elsewhere.
        body["routes"][0]["legs"][0]["steps"].append(
            {"geometry": {"type": "LineString", "coordinates": [POINTS[1], POINTS[1]]}}
        )
        return httpx.Response(200, json=body)

    transport(monkeypatch, respond)
    shifted = [[p[0] + 0.00005, p[1] + 0.00005] for p in POINTS]
    result = RoadRoutes().resolve(settings(), "org", shifted, "https://router.project-osrm.org")
    assert len(result["legs"]) == 2
    assert result["legs"][0]["coordinates"][0] == POINTS[0]
    assert result["legs"][0]["coordinates"][-1] == POINTS[1]


def test_mismatched_leg_destination_rejected(monkeypatch):
    def respond(request):
        body = osrm_body()
        body["routes"][0]["legs"][0]["steps"][0]["geometry"] = {
            "type": "LineString",
            "coordinates": [[0, 0], [1, 1]],
        }
        return (
            httpx.Response(200, json=body)
            if request.url.host == "router.project-osrm.org"
            else httpx.Response(503)
        )

    transport(monkeypatch, respond)
    with pytest.raises(DomainError):
        RoadRoutes().resolve(settings(), "org", POINTS, "https://router.project-osrm.org")
