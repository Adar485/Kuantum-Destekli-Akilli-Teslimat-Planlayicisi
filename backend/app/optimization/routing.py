"""Road matrices and PyVRP integration. No database or HTTP request objects enter solvers."""

import math
import time
from datetime import datetime
import httpx
import numpy as np
from pyvrp import Model
from pyvrp.stop import MaxRuntime, MaxIterations
from .validation import at, vehicle_available_at


def haversine(a, b):
    lat1, lat2 = map(math.radians, [a["lat"], b["lat"]])
    dlat = lat2 - lat1
    dlng = math.radians(b["lng"] - a["lng"])
    return (
        6371008.8
        * 2
        * math.atan2(
            math.sqrt(math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2),
            math.sqrt(
                max(
                    0,
                    1 - (math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlng / 2) ** 2),
                )
            ),
        )
    )


def coordinate_list(snapshot):
    return [snapshot["depot"]["location"]] + [o["location"] for o in snapshot["orders"]]


# The public OSRM server rejects /table requests with more than 100 coordinates ("TooBig").
OSRM_TABLE_LIMIT = 100


def _osrm_table(client, base_url, points):
    url = base_url + "/table/v1/driving/" + ";".join(str(p["lng"]) + "," + str(p["lat"]) for p in points)
    response = client.get(url, params={"annotations": "distance,duration"})
    response.raise_for_status()
    body = response.json()
    d = np.asarray(body["distances"], dtype=float)
    t = np.asarray(body["durations"], dtype=float)
    size = len(points)
    if (
        body.get("code") != "Ok"
        or d.shape != (size, size)
        or t.shape != (size, size)
        or not np.isfinite(d).all()
        or not np.isfinite(t).all()
    ):
        raise ValueError("Invalid OSRM matrix")
    return d, t


def osrm_matrix(base_url, coordinates, limit=OSRM_TABLE_LIMIT):
    """Full road matrix; larger inputs are assembled from sub-matrices of at most `limit` points.

    Coordinates are split into blocks of limit // 2. Every pair of blocks is requested once and its
    sub-matrix covers both blocks' diagonal parts and the two off-diagonal parts, so each cell comes
    from a real road query (never from a straight-line estimate).
    """
    n = len(coordinates)
    with httpx.Client(timeout=httpx.Timeout(15, connect=5), follow_redirects=False) as client:
        if n <= limit:
            return _osrm_table(client, base_url, coordinates)
        half = max(1, limit // 2)
        blocks = [list(range(start, min(start + half, n))) for start in range(0, n, half)]
        d = np.zeros((n, n))
        t = np.zeros((n, n))
        for a in range(len(blocks)):
            for b in range(a + 1, len(blocks)):
                index = blocks[a] + blocks[b]
                sub_d, sub_t = _osrm_table(client, base_url, [coordinates[i] for i in index])
                d[np.ix_(index, index)] = sub_d
                t[np.ix_(index, index)] = sub_t
        return d, t


def fetch_matrix(snapshot, fallback=None):
    coordinates = coordinate_list(snapshot)
    settings = snapshot["settings"]
    if settings.get("osrm_enabled", True):
        try:
            d, t = osrm_matrix(settings["osrm_base_url"].rstrip("/"), coordinates)
            return {
                "provider": "OSRM",
                "distances_m": np.rint(d).astype(int).tolist(),
                "durations_s": np.rint(t).astype(int).tolist(),
            }
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
    if fallback is None:
        raise ValueError("POSTGIS_FALLBACK_REQUIRED")
    return fallback()


def pyvrp_assign(snapshot, seconds=5, seed=11, check=lambda: None, iterations=None):
    model = Model()
    depot_info = snapshot["depot"]
    orders = [o for o in snapshot["orders"] if o["status"] not in {"CANCELLED", "UNSERVICEABLE"}]
    if not orders:
        return {}, []

    day = at(snapshot, "00:00")

    def seconds_from_midnight(moment):
        return max(0, round((moment - day).total_seconds()))

    def offset(stamp):
        return seconds_from_midnight(datetime.fromisoformat(stamp.replace("Z", "+00:00")))

    def xy(location):
        return round(location["lng"] * 1000000), round(location["lat"] * 1000000)

    # No shift or depot-hours limit: vehicles may leave from the start of the day (or "now" on a re-plan).
    vehicle_windows = [(v, vehicle_available_at(snapshot, v)) for v in snapshot["vehicles"]]
    if not vehicle_windows:
        return {}, [order["id"] for order in orders]

    depot = model.add_depot(*xy(depot_info["location"]))
    locations = [(depot, 0)]
    prize = max(1000000, max(max(r) for r in snapshot["matrix"]["distances_m"]) * len(orders) * 100000)
    original_index = {o["id"]: i + 1 for i, o in enumerate(snapshot["orders"])}
    for order in orders:
        client = model.add_client(
            *xy(order["location"]),
            delivery=[order["weight_g"], order["volume_cm3"]],
            service_duration=order["service_time_s"],
            tw_early=offset(order["window_start"]),
            tw_late=offset(order["window_end"]),
            release_time=offset(order["ready_at"]) if order.get("ready_at") else 0,
            required=False,
            prize=prize,
            name=order["id"],
        )
        locations.append((client, original_index[order["id"]]))
    for vehicle, start in vehicle_windows:
        model.add_vehicle_type(
            num_available=1,
            capacity=[vehicle["capacity_weight_g"], vehicle["capacity_volume_cm3"]],
            start_depot=depot,
            end_depot=depot,
            tw_early=seconds_from_midnight(start),
            unit_distance_cost=round(float(vehicle.get("cost_per_km", 1)) * 100),
            fixed_cost=round(float(vehicle.get("fixed_cost", 0)) * 100000),
            reload_depots=[depot],
            max_reloads=1,
            name=vehicle["id"],
        )
    for a, i in locations:
        for b, j in locations:
            # PyVRP 0.11 has no depot service_duration. Charging loading on each
            # depot-to-customer edge also covers reloads between successive trips.
            loading = depot_info["loading_time_s"] if i == 0 and j != 0 else 0
            model.add_edge(
                a,
                b,
                distance=snapshot["matrix"]["distances_m"][i][j],
                duration=snapshot["matrix"]["durations_s"][i][j] + loading,
            )
    stop = MaxRuntime(seconds) if iterations is None else MaxIterations(iterations)
    last = [0.0]

    def stopping(cost):
        if time.monotonic() - last[0] > 0.2:
            check()
            last[0] = time.monotonic()
        return stop(cost)

    result = model.solve(stopping, seed=seed, display=False, collect_stats=False)
    if not result.best.is_feasible():
        return {}, [o["id"] for o in orders]
    assignments = {}
    for route in result.best.routes():
        assignments[vehicle_windows[route.vehicle_type()][0]["id"]] = [
            [orders[index - 1]["id"] for index in trip.visits()] for trip in route.trips()
        ]
    served = {identity for waves in assignments.values() for ids in waves for identity in ids}
    return assignments, [o["id"] for o in orders if o["id"] not in served]
