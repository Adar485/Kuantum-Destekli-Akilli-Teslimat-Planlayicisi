"""Independent full-plan validation: coverage, time, capacities, locked work and package ownership."""

from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Europe/Istanbul")


def dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value


def at(snapshot, clock):
    return datetime.combine(
        datetime.fromisoformat(snapshot["plan_date"]).date(),
        __import__("datetime").time.fromisoformat(str(clock)),
        tzinfo=LOCAL,
    )


def stamp(value):
    return value.isoformat()


def replan_time(snapshot):
    now = dt(snapshot.get("now")) if snapshot.get("kind") == "REPLAN" else None
    if now is not None and now.astimezone(LOCAL).date().isoformat() == snapshot["plan_date"]:
        return now
    return None


def vehicle_available_at(snapshot, vehicle):
    opening = max(at(snapshot, vehicle["shift_start"]), at(snapshot, snapshot["depot"]["open_time"]))
    now = replan_time(snapshot)
    return max(opening, now) if now is not None else opening


def assignment_map(routes):
    return {s["order_id"]: r["vehicle_id"] for r in routes for s in r["stops"] if s.get("order_id")}


def plan_cost(snapshot, routes):
    vehicles = {v["id"]: v for v in snapshot["vehicles"]}
    used = {r["vehicle_id"] for r in routes}
    return round(
        sum(r["distance_m"] / 1000 * float(vehicles[r["vehicle_id"]].get("cost_per_km", 1)) for r in routes)
        + sum(float(vehicles[v].get("fixed_cost", 0)) for v in used),
        2,
    )


def build_routes(snapshot, assignments):
    orders = {o["id"]: o for o in snapshot["orders"]}
    indices = {o["id"]: i + 1 for i, o in enumerate(snapshot["orders"])}
    vehicles = {v["id"]: v for v in snapshot["vehicles"]}
    depot = snapshot["depot"]
    matrix = snapshot["matrix"]
    base = {(r["vehicle_id"], r["wave_no"]): r for r in snapshot.get("base_routes", [])}
    replan = snapshot.get("kind") == "REPLAN"
    now = replan_time(snapshot)
    routes = []
    for vehicle_id, waves in assignments.items():
        vehicle = vehicles[vehicle_id]
        available = vehicle_available_at(snapshot, vehicle)
        delay = timedelta(seconds=snapshot.get("delays", {}).get(vehicle_id, 0))
        for wave_no, identities in enumerate(waves, 1):
            identities = [i for i in identities if orders[i]["status"] != "CANCELLED"]
            if not identities:
                continue
            previous = base.get((vehicle_id, wave_no))
            by_order = {s["order_id"]: s for s in previous["stops"] if s.get("order_id")} if previous else {}
            started = previous and any(
                orders[i].get("loaded_vehicle_id") == vehicle_id or orders[i]["status"] == "DELIVERED"
                for i in identities
                if i in by_order
            )
            ready = max(
                [dt(orders[i]["ready_at"]) for i in identities if orders[i].get("ready_at")] + [available]
            )
            start = dt(previous["start_at"]) if started else ready
            cursor = start + timedelta(seconds=depot["loading_time_s"])
            weight = sum(orders[i]["weight_g"] for i in identities)
            volume = sum(orders[i]["volume_cm3"] for i in identities)
            stops = [
                {
                    "stop_type": "DEPOT_START",
                    "order_id": None,
                    "sequence": 0,
                    "location": depot["location"],
                    "arrival_at": stamp(start),
                    "service_start_at": stamp(start),
                    "departure_at": stamp(cursor),
                    "load_weight_after_g": weight,
                    "load_volume_after_cm3": volume,
                    "is_locked": False,
                    "delivered_at": None,
                }
            ]
            current = 0
            distance = 0
            resumed = False
            for position, identity in enumerate(identities, 1):
                order = orders[identity]
                index = indices[identity]
                old = by_order.get(identity)
                if old and order["status"] == "DELIVERED":
                    stop = dict(old)
                    stop.pop("id", None)
                    stop.pop("route_id", None)
                    stop.pop("order", None)
                    stop["sequence"] = position
                    # Preserve the committed schedule and the actual delivery independently.
                    cursor = max(
                        dt(stop["departure_at"]), dt(stop.get("delivered_at") or stop["departure_at"])
                    )
                else:
                    if replan and not resumed:
                        cursor = (max(cursor, now) if now is not None else cursor) + delay
                        delay = timedelta()
                        resumed = True
                    arrival = cursor + timedelta(seconds=matrix["durations_s"][current][index])
                    service = max(arrival, dt(order["window_start"]))
                    cursor = service + timedelta(seconds=order["service_time_s"])
                    stop = {
                        "stop_type": "DELIVERY",
                        "order_id": identity,
                        "sequence": position,
                        "location": order["location"],
                        "arrival_at": stamp(arrival),
                        "service_start_at": stamp(service),
                        "departure_at": stamp(cursor),
                        "is_locked": bool(old and old["is_locked"]),
                        "delivered_at": old.get("delivered_at") if old else None,
                    }
                distance += matrix["distances_m"][current][index]
                current = index
                weight -= order["weight_g"]
                volume -= order["volume_cm3"]
                stop["load_weight_after_g"] = weight
                stop["load_volume_after_cm3"] = volume
                stops.append(stop)
            distance += matrix["distances_m"][current][0]
            cursor += timedelta(seconds=matrix["durations_s"][current][0])
            stops.append(
                {
                    "stop_type": "DEPOT_RETURN",
                    "order_id": None,
                    "sequence": len(stops),
                    "location": depot["location"],
                    "arrival_at": stamp(cursor),
                    "service_start_at": stamp(cursor),
                    "departure_at": stamp(cursor),
                    "load_weight_after_g": 0,
                    "load_volume_after_cm3": 0,
                    "is_locked": False,
                    "delivered_at": None,
                }
            )
            routes.append(
                {
                    "vehicle_id": vehicle_id,
                    "wave_no": wave_no,
                    "start_at": stamp(start),
                    "end_at": stamp(cursor),
                    "distance_m": distance,
                    "duration_s": max(0, round((cursor - start).total_seconds())),
                    "load_weight_g": sum(orders[i]["weight_g"] for i in identities),
                    "load_volume_cm3": sum(orders[i]["volume_cm3"] for i in identities),
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [[s["location"]["lng"], s["location"]["lat"]] for s in stops],
                    },
                    "stops": stops,
                }
            )
            available = max(available, cursor)
    return routes


def validate(snapshot, routes, deferred=(), budget=None):
    orders = {o["id"]: o for o in snapshot["orders"]}
    vehicles = {v["id"]: v for v in snapshot["vehicles"]}
    indices = {o["id"]: i + 1 for i, o in enumerate(snapshot["orders"])}
    matrix = snapshot["matrix"]
    issues = []

    def fail(code, vehicle=None, order=None):
        issues.append({"code": code, "vehicle_id": vehicle, "order_id": order, "message": code})

    counts = Counter(s["order_id"] for r in routes for s in r["stops"] if s.get("order_id"))
    deferred = set(deferred)
    for identity, order in orders.items():
        if order["status"] in {"CANCELLED", "UNSERVICEABLE"}:
            if counts[identity]:
                fail("CANCELLED_ORDER_PRESENT", order=identity)
        elif identity in deferred:
            if order["status"] in {"LOADED", "DELIVERED"} or counts[identity]:
                fail("INVALID_DEFERRAL", order=identity)
        elif counts[identity] != 1:
            fail("ORDER_COVERAGE", order=identity)
    for identity in counts:
        if identity not in orders:
            fail("UNKNOWN_ORDER", order=identity)
    grouped = {}
    for route in routes:
        vid = route["vehicle_id"]
        vehicle = vehicles.get(vid)
        if not vehicle:
            fail("UNKNOWN_VEHICLE", vid)
            continue
        if not vehicle["is_active"]:
            fail("INACTIVE_VEHICLE", vid)
        if route["wave_no"] < 1:
            fail("INVALID_WAVE", vid)
        grouped.setdefault(vid, []).append(route)
        delivery = [s for s in route["stops"] if s.get("order_id") in orders]
        if route["load_weight_g"] != sum(orders[s["order_id"]]["weight_g"] for s in delivery) or route[
            "load_volume_cm3"
        ] != sum(orders[s["order_id"]]["volume_cm3"] for s in delivery):
            fail("LOAD_MISMATCH", vid)
        if route["load_weight_g"] > vehicle["capacity_weight_g"]:
            fail("CAPACITY_WEIGHT", vid)
        if route["load_volume_cm3"] > vehicle["capacity_volume_cm3"]:
            fail("CAPACITY_VOLUME", vid)
        if dt(route["start_at"]) < max(
            at(snapshot, vehicle["shift_start"]), at(snapshot, snapshot["depot"]["open_time"])
        ) or dt(route["end_at"]) > min(
            at(snapshot, vehicle["shift_end"]), at(snapshot, snapshot["depot"]["close_time"])
        ):
            fail("SHIFT_WINDOW", vid)
        if (
            not route["stops"]
            or route["stops"][0]["stop_type"] != "DEPOT_START"
            or route["stops"][-1]["stop_type"] != "DEPOT_RETURN"
        ):
            fail("DEPOT_BOUNDARY", vid)
            continue
        if dt(route["start_at"]) != dt(route["stops"][0]["arrival_at"]) or dt(route["end_at"]) != dt(
            route["stops"][-1]["departure_at"]
        ):
            fail("ROUTE_TIME_BOUNDARY", vid)
        if route["duration_s"] != round((dt(route["end_at"]) - dt(route["start_at"])).total_seconds()):
            fail("DURATION_MISMATCH", vid)
        if any(route["stops"][index]["location"] != snapshot["depot"]["location"] for index in (0, -1)):
            fail("DEPOT_LOCATION", vid)
        if (
            dt(route["stops"][0]["departure_at"]) - dt(route["stops"][0]["arrival_at"])
        ).total_seconds() < snapshot["depot"]["loading_time_s"]:
            fail("LOADING_TIME", vid)
        current = 0
        distance = 0
        weight = route["load_weight_g"]
        volume = route["load_volume_cm3"]
        last_departure = None
        for sequence, stop in enumerate(route["stops"]):
            identity = stop.get("order_id")
            index = indices.get(identity, 0)
            arrival = dt(stop["arrival_at"])
            service = dt(stop["service_start_at"])
            departure = dt(stop["departure_at"])
            if stop["sequence"] != sequence or not arrival <= service <= departure:
                fail("STOP_TIME_ORDER", vid, identity)
            if (
                last_departure is not None
                and not stop.get("delivered_at")
                and arrival < last_departure + timedelta(seconds=matrix["durations_s"][current][index])
            ):
                fail("TRAVEL_TIME", vid, identity)
            distance += matrix["distances_m"][current][index]
            current = index
            last_departure = departure
            if identity in orders:
                order = orders[identity]
                if stop["stop_type"] != "DELIVERY" or stop["location"] != order["location"]:
                    fail("DELIVERY_LOCATION", vid, identity)
                weight -= order["weight_g"]
                volume -= order["volume_cm3"]
                if not dt(order["window_start"]) <= service <= dt(order["window_end"]):
                    fail("TIME_WINDOW", vid, identity)
                if (
                    not stop.get("delivered_at")
                    and (departure - service).total_seconds() < order["service_time_s"]
                ):
                    fail("SERVICE_TIME", vid, identity)
                if order.get("ready_at") and dt(order["ready_at"]) > dt(route["stops"][0]["departure_at"]):
                    fail("PACKAGE_NOT_READY", vid, identity)
                if order.get("loaded_vehicle_id") and order["loaded_vehicle_id"] != vid:
                    fail("PACKAGE_VEHICLE", vid, identity)
                if order["status"] == "CANCELLED":
                    fail("CANCELLED_ORDER_PRESENT", vid, identity)
            if stop["load_weight_after_g"] != weight or stop["load_volume_after_cm3"] != volume:
                fail("LOAD_AFTER", vid, identity)
        if distance != route["distance_m"]:
            fail("DISTANCE_MISMATCH", vid)
    for vid, waves in grouped.items():
        ordered = sorted(waves, key=lambda r: r["wave_no"])
        if len({r["wave_no"] for r in ordered}) != len(ordered):
            fail("DUPLICATE_WAVE", vid)
        for before, after in zip(ordered, ordered[1:]):
            if dt(before["end_at"]) > dt(after["start_at"]):
                fail("WAVE_OVERLAP", vid)
    new_assign = assignment_map(routes)
    old_assign = assignment_map(snapshot.get("base_routes", []))
    for old in snapshot.get("base_routes", []):
        replacement = next(
            (r for r in routes if r["vehicle_id"] == old["vehicle_id"] and r["wave_no"] == old["wave_no"]),
            None,
        )
        old_delivery = [
            s
            for s in old["stops"]
            if s.get("order_id") and orders.get(s["order_id"], {}).get("status") != "CANCELLED"
        ]
        candidate_delivery = [s for s in replacement["stops"] if s.get("order_id")] if replacement else []
        if any(orders.get(s["order_id"], {}).get("loaded_vehicle_id") for s in old_delivery):
            original_ids = {s["order_id"] for s in old_delivery}
            if any(s["order_id"] not in original_ids for s in candidate_delivery):
                fail("PACKAGE_NOT_LOADED", old["vehicle_id"])
        for i, stop in enumerate(old_delivery):
            identity = stop["order_id"]
            if stop["is_locked"] or orders.get(identity, {}).get("status") in {"LOADED", "DELIVERED"}:
                if i >= len(candidate_delivery) or candidate_delivery[i]["order_id"] != identity:
                    fail("LOCKED_STOP_MOVED", old["vehicle_id"], identity)
            if stop.get("delivered_at"):
                found = next((s for s in candidate_delivery if s["order_id"] == identity), None)
                if not found or found.get("delivered_at") != stop["delivered_at"]:
                    fail("DELIVERED_CHANGED", old["vehicle_id"], identity)
    changes = sum(
        old_assign[i] != new_assign.get(i)
        for i in old_assign
        if i in orders and orders[i]["status"] not in {"CANCELLED", "DELIVERED", "LOADED"}
    )
    if budget is not None and changes > budget:
        fail("CHANGE_BUDGET")
    return issues, changes


def assignments_from_routes(routes):
    grouped = {}
    for route in sorted(routes, key=lambda r: r["wave_no"]):
        waves = grouped.setdefault(route["vehicle_id"], [])
        while len(waves) < route["wave_no"]:
            waves.append([])
        waves[route["wave_no"] - 1] = [s["order_id"] for s in route["stops"] if s.get("order_id")]
    return grouped
