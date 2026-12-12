from concurrent.futures import ThreadPoolExecutor
import json
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from pydantic import BaseModel, Field
from app.auth.dependencies import ReadIdentity, get_read_identity
from app.database.models import Vehicle, SystemSettings, OptimizationRun
from app.domain.enums import Role, PlanStatus
from app.domain.errors import DomainError
from app.services.common import plan_lookup, today
from app.services.road_routes import checked_geometry

router = APIRouter(tags=["Road geometry"])


class LineGeometry(BaseModel):
    type: Literal["LineString"]
    coordinates: list[tuple[float, float]]


class MultiGeometry(BaseModel):
    type: Literal["MultiLineString"]
    coordinates: list[list[tuple[float, float]]]


class RoadLegOut(BaseModel):
    from_sequence: int
    to_sequence: int
    order_id: str | None
    color_index: int | None = None
    stop_type: str
    geometry: LineGeometry | MultiGeometry


class RoadRouteOut(BaseModel):
    route_id: str
    vehicle_id: str
    wave_no: int
    geometry: LineGeometry | MultiGeometry | None
    provider: Literal["OSRM", "GEOAPIFY", "PLAN"] | None
    error: str | None
    legs: list[RoadLegOut] = Field(default_factory=list)


class RoadGeometryOut(BaseModel):
    plan_version: int
    matrix_provider: str
    routes: list[RoadRouteOut]


@router.get("/plan-versions/{identity}/road-geometry", response_model=RoadGeometryOut)
def road_geometry(
    identity: str,
    request: Request,
    vehicle_id: UUID | None = None,
    p: ReadIdentity = Depends(get_read_identity),
):
    # Materialise immutable stop coordinates and release the DB connection before HTTP.
    with request.app.state.database.session_factory() as db:
        plan = plan_lookup(db, identity, p.org_id)
        if p.role == Role.DRIVER and (plan.status != PlanStatus.PUBLISHED or plan.plan_date != today()):
            raise DomainError(404, "NOT_FOUND", "Plan bulunamadı.")
        # Compute indices before the authorization/vehicle filter. Only indices
        # for authorized destination orders are returned, never other order IDs.
        color_indices = {
            identity: index
            for index, identity in enumerate(
                sorted({stop.order_id for route in plan.routes for stop in route.stops if stop.order_id})
            )
        }
        routes = []
        for route in plan.routes:
            if vehicle_id and route.vehicle_id != str(vehicle_id):
                continue
            if p.role == Role.DRIVER:
                vehicle = db.get(Vehicle, route.vehicle_id)
                if not vehicle or vehicle.driver_user_id != p.user_id:
                    continue
            ordered = sorted(route.stops, key=lambda s: s.sequence)
            stored = json.loads(route.geometry_json) if route.geometry_json else None
            routes.append(
                {
                    "route_id": route.id,
                    "vehicle_id": route.vehicle_id,
                    "wave_no": route.wave_no,
                    "points": [[float(stop.lng), float(stop.lat)] for stop in ordered],
                    "stored": stored,
                    "stops": [
                        {"sequence": stop.sequence, "order_id": stop.order_id, "stop_type": stop.stop_type}
                        for stop in ordered
                    ],
                }
            )
        if not routes:
            raise DomainError(404, "NOT_FOUND", "Bu araç için rota bulunamadı.")
        settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
        source = db.get(OptimizationRun, plan.source_run_id) if plan.source_run_id else None
        matrix_provider = (source.metrics or {}).get("matrix_provider", "UNKNOWN") if source else "UNKNOWN"
        source_settings = (source.snapshot or {}).get("settings", {}) if source else {}
        osrm_url = source_settings.get("osrm_base_url") or (settings.osrm_base_url if settings else None)
        if not source_settings.get("osrm_enabled", settings.osrm_enabled if settings else True):
            osrm_url = None
        version = plan.version_no

    def resolve(route):
        item = {key: route[key] for key in ("route_id", "vehicle_id", "wave_no")}
        try:
            # Stored aggregate geometry has no trustworthy order boundaries.
            result = request.app.state.road_routes.resolve(
                request.app.state.settings, p.org_id, route["points"], osrm_url
            )
            geometries = result.get("legs", [])
            if geometries and len(geometries) != len(route["stops"]) - 1:
                raise DomainError(503, "ROAD_LEGS_UNAVAILABLE", "Siparişlere ait yol parçaları alınamadı.")
            legs = [
                {
                    "from_sequence": route["stops"][index]["sequence"],
                    "to_sequence": route["stops"][index + 1]["sequence"],
                    "order_id": route["stops"][index + 1]["order_id"],
                    "color_index": color_indices.get(route["stops"][index + 1]["order_id"]),
                    "stop_type": route["stops"][index + 1]["stop_type"],
                    "geometry": checked_geometry(geometry),
                }
                for index, geometry in enumerate(geometries)
            ]
            return {
                **item,
                "provider": result["provider"],
                "geometry": result["geometry"],
                "legs": legs,
                "error": None if legs else "ROAD_LEGS_UNAVAILABLE",
            }
        except DomainError as error:
            if route["stored"]:
                try:
                    return {
                        **item,
                        "geometry": checked_geometry(route["stored"]),
                        "provider": "PLAN",
                        "legs": [],
                        "error": "ROAD_LEGS_UNAVAILABLE",
                    }
                except (ValueError, KeyError, TypeError):
                    pass
            return {**item, "geometry": None, "provider": None, "legs": [], "error": error.code}

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(resolve, routes))
    return {"plan_version": version, "matrix_provider": matrix_provider, "routes": results}
