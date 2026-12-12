"""Road geometry for a fixed, already-optimised stop order. Never reorders stops."""

from collections import OrderedDict
from copy import deepcopy
from hashlib import sha256
from threading import Lock, BoundedSemaphore
from time import monotonic
import json
import math
import httpx
from app.domain.errors import DomainError


def checked_geometry(geometry):
    kind = geometry["type"]
    coordinates = geometry["coordinates"]
    lines = [coordinates] if kind == "LineString" else coordinates if kind == "MultiLineString" else []
    if not lines or sum(len(line) for line in lines) > 50_000:
        raise ValueError("Invalid road geometry")
    for line in lines:
        if len(line) < 2:
            raise ValueError("Invalid road geometry")
        for point in line:
            if len(point) != 2 or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in point):
                raise ValueError("Invalid coordinate")
            if not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                raise ValueError("Invalid coordinate")
    return {"type": kind, "coordinates": coordinates}


def geometry_lines(geometry):
    value = checked_geometry(geometry)
    return [value["coordinates"]] if value["type"] == "LineString" else value["coordinates"]


def merged_geometry(geometries):
    """Join only shared road endpoints; never invent connecting segments."""
    lines = []
    for geometry in geometries:
        for line in geometry_lines(geometry):
            if lines and lines[-1][-1] == line[0]:
                lines[-1] = lines[-1] + line[1:]
            else:
                lines.append(list(line))
    return checked_geometry(
        {"type": "LineString", "coordinates": lines[0]}
        if len(lines) == 1
        else {"type": "MultiLineString", "coordinates": lines}
    )


def near_waypoint(coordinate, point):
    # Building entrances may snap to a nearby road, so exact equality is wrong.
    lat1, lat2 = map(math.radians, [coordinate[1], point[1]])
    a = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(math.radians(point[0] - coordinate[0]) / 2) ** 2
    )
    return 6371008.8 * 2 * math.asin(min(1, math.sqrt(a))) <= 500


def checked_legs(geometries, points):
    if len(geometries) != len(points) - 1:
        raise ValueError("Road leg count does not match persisted stops")
    result = []
    for index, geometry in enumerate(geometries):
        lines = geometry_lines(geometry)
        if not near_waypoint(lines[0][0], points[index]) or not near_waypoint(
            lines[-1][-1], points[index + 1]
        ):
            raise ValueError("Road leg does not match its persisted waypoints")
        result.append(checked_geometry(geometry))
    return result


def osrm_legs(route, points):
    return checked_legs(
        [merged_geometry([step["geometry"] for step in leg["steps"]]) for leg in route["legs"]], points
    )


def geoapify_legs(feature, points):
    geometry = checked_geometry(feature["geometry"])
    if len(points) == 2:
        return checked_legs([geometry], points)
    if geometry["type"] != "MultiLineString" or len(feature["properties"]["legs"]) != len(points) - 1:
        raise ValueError("Geoapify did not return independent legs per stopover")
    return checked_legs(
        [{"type": "LineString", "coordinates": line} for line in geometry["coordinates"]], points
    )


class RoadRoutes:
    def __init__(self):
        self.lock = Lock()
        self.cache = OrderedDict()
        self.slots = BoundedSemaphore(4)

    def resolve(self, settings, tenant, points, osrm_url=None):
        if not 2 <= len(points) <= 80:
            raise DomainError(
                422, "ROAD_WAYPOINT_LIMIT", "Yol gösterimi bir yükleme dalgasında 2–80 nokta destekliyor."
            )
        for point in points:
            if not (
                math.isfinite(point[0])
                and math.isfinite(point[1])
                and -180 <= point[0] <= 180
                and -90 <= point[1] <= 90
            ):
                raise DomainError(422, "INVALID_WAYPOINT", "Rota konumu geçersiz.")
        allowed = {url.rstrip("/") for url in settings.allowed_osrm_urls}
        osrm_url = osrm_url.rstrip("/") if osrm_url and osrm_url.rstrip("/") in allowed else None
        key = sha256(json.dumps([tenant, points, osrm_url], separators=(",", ":")).encode()).hexdigest()
        with self.lock:
            cached = self.cache.get(key)
            if cached and monotonic() - cached[0] < 3600:
                self.cache.move_to_end(key)
                return deepcopy(cached[1])
        if not self.slots.acquire(timeout=0.5):
            raise DomainError(503, "ROAD_SERVICE_BUSY", "Yol servisi yoğun. Biraz bekleyip yeniden deneyin.")
        try:
            result = None
            if osrm_url:
                try:
                    with httpx.Client(timeout=httpx.Timeout(6, connect=3), follow_redirects=False) as client:
                        response = client.get(
                            osrm_url + "/route/v1/driving/" + ";".join(f"{lng},{lat}" for lng, lat in points),
                            params={
                                "overview": "full",
                                "geometries": "geojson",
                                "steps": "true",
                                "alternatives": "false",
                            },
                        )
                        response.raise_for_status()
                        body = response.json()
                    if body["code"] == "Ok":
                        result = {
                            "provider": "OSRM",
                            "geometry": checked_geometry(body["routes"][0]["geometry"]),
                            "legs": osrm_legs(body["routes"][0], points),
                        }
                except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                    result = None
            secret = settings.geoapify_api_key
            if result is None and secret and secret.get_secret_value().strip():
                try:
                    with httpx.Client(timeout=httpx.Timeout(10, connect=4), follow_redirects=False) as client:
                        response = client.get(
                            "https://api.geoapify.com/v1/routing",
                            params={
                                "waypoints": "|".join(f"{lat},{lng}" for lng, lat in points),
                                "mode": "drive",
                                "type": "balanced",
                                "optimize_stops": "false",
                                "intermediate_waypoint_mode": "stopover",
                                "units": "metric",
                                "format": "geojson",
                                "apiKey": secret.get_secret_value(),
                            },
                        )
                        response.raise_for_status()
                        body = response.json()
                    result = {
                        "provider": "GEOAPIFY",
                        "geometry": checked_geometry(body["features"][0]["geometry"]),
                        "legs": geoapify_legs(body["features"][0], points),
                    }
                except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
                    result = None
            if result is None:
                raise DomainError(
                    503,
                    "ROAD_GEOMETRY_UNAVAILABLE",
                    "Yol rotası alınamadı. Bağlantıyı ve servis kotasını kontrol edip yeniden deneyin.",
                )
            with self.lock:
                self.cache[key] = (monotonic(), deepcopy(result))
                self.cache.move_to_end(key)
                while len(self.cache) > 64:
                    self.cache.popitem(last=False)
            return result
        finally:
            self.slots.release()
