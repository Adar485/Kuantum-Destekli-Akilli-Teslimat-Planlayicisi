import json
from collections import defaultdict
from sqlalchemy import select
from app.database.models import (
    Depot,
    SystemSettings,
    Vehicle,
    Order,
    PlanVersion,
    Event,
    OptimizationRun,
    RunEvent,
    Organization,
    User,
)
from app.domain.enums import OrderStatus, PlanStatus, Role, SolverMode
from .common import iso, today, LOCAL, active, local_datetime
from datetime import time, timedelta


def location(item):
    return {"lat": float(item.lat), "lng": float(item.lng)}


def order_out(order):
    return {
        "id": order.id,
        "external_id": order.external_id,
        "customer_name": order.customer_name,
        "address_text": order.address_text,
        "location": location(order),
        "weight_g": order.weight_g,
        "volume_cm3": order.volume_cm3,
        "service_time_s": order.service_time_s,
        "ready_at": iso(order.ready_at),
        "window_start": iso(order.window_start),
        "window_end": iso(order.window_end),
        "status": order.status.value,
        "created_at": iso(order.created_at),
        "updated_at": iso(order.updated_at),
    }


def depot_out(depot):
    return {
        "id": depot.id,
        "name": depot.name,
        "address_text": depot.address_text,
        "location": location(depot),
        "open_time": depot.open_time.strftime("%H:%M"),
        "close_time": depot.close_time.strftime("%H:%M"),
        "loading_time_s": depot.loading_time_s,
    }


def vehicle_out(vehicle):
    return {
        "id": vehicle.id,
        "code": vehicle.code,
        "name": vehicle.name,
        "capacity_weight_g": vehicle.capacity_weight_g,
        "capacity_volume_cm3": vehicle.capacity_volume_cm3,
        "cost_per_km": float(vehicle.cost_per_km),
        "fixed_cost": float(vehicle.fixed_cost),
        "shift_start": vehicle.shift_start.strftime("%H:%M"),
        "shift_end": vehicle.shift_end.strftime("%H:%M"),
        "driver_user_id": vehicle.driver_user_id,
        "is_active": vehicle.is_active,
    }


def settings_out(settings):
    return {
        key: (
            float(getattr(settings, key))
            if key in {"road_factor", "avg_speed_kmh"}
            else getattr(settings, key)
        )
        for key in (
            "id",
            "default_change_budget",
            "max_qubits",
            "max_total_shots",
            "osrm_enabled",
            "osrm_base_url",
            "road_factor",
            "avg_speed_kmh",
            "updated_by",
        )
    } | {"updated_at": iso(settings.updated_at)}


def stop_out(db, stop):
    order = db.get(Order, stop.order_id) if stop.order_id else None
    return {
        "id": stop.id,
        "route_id": stop.route_id,
        "sequence": stop.sequence,
        "stop_type": stop.stop_type,
        "order_id": stop.order_id,
        "location": location(stop),
        "arrival_at": iso(stop.arrival_at),
        "service_start_at": iso(stop.service_start_at),
        "departure_at": iso(stop.departure_at),
        "load_weight_after_g": stop.load_weight_after_g,
        "load_volume_after_cm3": stop.load_volume_after_cm3,
        "is_locked": stop.is_locked,
        "delivered_at": iso(stop.delivered_at),
        "order": order_out(order) if order else None,
    }


def route_out(db, route):
    return {
        "id": route.id,
        "plan_version_id": route.plan_version_id,
        "vehicle_id": route.vehicle_id,
        "wave_no": route.wave_no,
        "start_at": iso(route.start_at),
        "end_at": iso(route.end_at),
        "distance_m": route.distance_m,
        "duration_s": route.duration_s,
        "geometry": json.loads(route.geometry_json) if route.geometry_json else None,
        "load_weight_g": route.load_weight_g,
        "load_volume_cm3": route.load_volume_cm3,
        "stops": [stop_out(db, s) for s in route.stops],
    }


def plan_out(db, plan, detail=True):
    result = {
        key: getattr(plan, key)
        for key in (
            "id",
            "version_no",
            "status",
            "parent_version_id",
            "source_run_id",
            "plan_date",
            "total_distance_m",
            "total_duration_s",
            "changed_assignments",
            "created_by",
        )
    }
    result.update(
        {
            "status": plan.status.value,
            "plan_date": str(plan.plan_date),
            "total_cost": float(plan.total_cost),
            "created_at": iso(plan.created_at),
            "published_at": iso(plan.published_at),
            "base_revision": plan.base_revision,
        }
    )
    if detail:
        result["routes"] = [route_out(db, r) for r in plan.routes]
    return result


def event_out(event):
    return {
        key: getattr(event, key)
        for key in (
            "id",
            "type",
            "payload",
            "sequence",
            "base_plan_version_id",
            "handled_run_id",
            "created_by",
        )
    } | {"occurred_at": iso(event.occurred_at), "received_at": iso(event.received_at)}


def run_out(run):
    return {
        key: getattr(run, key)
        for key in (
            "id",
            "kind",
            "solver_mode",
            "status",
            "outcome",
            "base_plan_version_id",
            "result_plan_version_id",
            "trigger_event_id",
            "experiment_id",
            "change_budget",
            "quantum_config",
            "metrics",
            "timing",
            "error_code",
            "error_message",
            "created_by",
            "worker_id",
            "dataset_id",
            "snapshot_hash",
        )
    } | {
        "kind": run.kind.value,
        "solver_mode": run.solver_mode.value,
        "status": run.status.value,
        "created_at": iso(run.created_at),
        "started_at": iso(run.started_at),
        "finished_at": iso(run.finished_at),
        "heartbeat_at": iso(run.heartbeat_at),
    }


def frontend_order(order):
    return {
        "id": order.id,
        "externalId": order.external_id,
        "customer": order.customer_name,
        "address": order.address_text,
        "district": order.district or "Belirtilmedi",
        "lat": float(order.lat),
        "lng": float(order.lng),
        "weightKg": order.weight_g / 1000,
        "volumeM3": order.volume_cm3 / 1000000,
        "serviceMinutes": order.service_time_s / 60,
        "windowStart": order.window_start.astimezone(LOCAL).strftime("%H:%M"),
        "windowEnd": order.window_end.astimezone(LOCAL).strftime("%H:%M"),
        "date": str(order.window_start.astimezone(LOCAL).date()),
        "status": order.status.value.lower(),
        "locationVerified": order.location_verified,
        "packageLocation": order.loaded_vehicle_id or "depot",
        "priority": order.priority,
    }


def frontend_plan(plan, vehicle_id=None):
    if not plan:
        return {
            "version": 0,
            "baseVersion": 0,
            "createdAt": "1970-01-01T00:00:00Z",
            "routes": [],
            "validated": False,
            "source": "api",
            "changedAssignments": 0,
        }
    grouped = defaultdict(list)
    for route in sorted(plan.routes, key=lambda r: (r.wave_no, r.start_at)):
        if vehicle_id and route.vehicle_id != vehicle_id:
            continue
        grouped[route.vehicle_id].append(route)
    routes = []
    for vehicle, waves in grouped.items():
        stops = [
            {
                "orderId": s.order_id,
                "eta": s.service_start_at.astimezone(LOCAL).strftime("%H:%M"),
                "locked": s.is_locked,
            }
            for r in waves
            for s in r.stops
            if s.order_id
        ]
        routes.append(
            {
                "vehicleId": vehicle,
                "stops": stops,
                "distanceKm": sum(r.distance_m for r in waves) / 1000,
                "durationMinutes": sum(r.duration_s for r in waves) / 60,
            }
        )
        if all(r.geometry_json for r in waves):
            routes[-1]["geometry"] = [
                coordinate for r in waves for coordinate in json.loads(r.geometry_json)["coordinates"]
            ]
    return {
        "version": plan.version_no,
        "baseVersion": plan.base_revision,
        "createdAt": iso(plan.created_at),
        "routes": routes,
        "validated": True,
        "source": "api",
        "changedAssignments": plan.changed_assignments,
    }


def frontend_run(db, run):
    status = {
        "GENERATING_PATCHES": "SOLVING_CLASSICAL",
        "SOLVING": "SOLVING_QUANTUM" if run.solver_mode == SolverMode.QAOA else "SOLVING_CLASSICAL",
    }.get(run.status.value, run.status.value)
    config = run.config.get("frontend") or {
        "purpose": "experiment" if run.dataset_id or run.experiment_id else "planning",
        "mode": "classical" if run.solver_mode != SolverMode.QAOA else "qaoa_statevector",
        "changeBudget": run.change_budget or 0,
        "seconds": 60,
        "qubits": 16,
        "shots": 45056,
        "p": (run.quantum_config or {}).get("p", 2),
        "warmStart": (run.quantum_config or {}).get("warm_start", False),
        "date": run.config.get("date", str(today())),
    }
    events = db.scalars(
        select(RunEvent)
        .where(RunEvent.org_id == run.org_id, RunEvent.run_id == run.id)
        .order_by(RunEvent.sequence)
    ).all()
    result = {
        "id": run.id,
        "status": status,
        "mode": config["mode"],
        "baseVersion": run.base_revision,
        "createdAt": iso(run.created_at),
        "config": config,
        "events": [
            {
                "status": {
                    "GENERATING_PATCHES": "SOLVING_CLASSICAL",
                    "SOLVING": "SOLVING_QUANTUM"
                    if run.solver_mode == SolverMode.QAOA
                    else "SOLVING_CLASSICAL",
                }.get(e.status.value, e.status.value),
                "at": iso(e.created_at),
                "message": e.message,
            }
            for e in events
        ],
        "diagnostics": [run.error_message] if run.error_message else ([run.outcome] if run.outcome else []),
        "elapsedSeconds": float(run.timing.get("total_ms", 0)) / 1000,
        "metrics": run.metrics,
    }
    if run.result_plan_version_id:
        result["result"] = frontend_plan(db.get(PlanVersion, run.result_plan_version_id))
    return result


def frontend_state(db, principal, day=None):
    day = day or today()
    org_id = principal.org_id
    depot = db.scalar(select(Depot).where(Depot.org_id == org_id))
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == org_id))
    org = db.get(Organization, org_id)
    vehicles = list(db.scalars(select(Vehicle).where(Vehicle.org_id == org_id)).all())
    start = local_datetime(day, time(0))
    orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.org_id == org_id,
                Order.window_start >= start,
                Order.window_start < start + timedelta(days=1),
            )
            .order_by(Order.created_at.desc())
        ).all()
    )
    plan = active(db, org_id, day)
    draft = db.scalar(
        select(PlanVersion)
        .where(
            PlanVersion.org_id == org_id, PlanVersion.plan_date == day, PlanVersion.status == PlanStatus.DRAFT
        )
        .order_by(PlanVersion.created_at.desc())
    )
    runs = list(
        db.scalars(
            select(OptimizationRun)
            .where(OptimizationRun.org_id == org_id)
            .order_by(OptimizationRun.created_at.desc())
            .limit(100)
        )
    )
    events = list(
        db.scalars(select(Event).where(Event.org_id == org_id).order_by(Event.sequence.desc()).limit(40))
    )
    driver_id = None
    if principal.role == Role.DRIVER:
        vehicles = [v for v in vehicles if v.driver_user_id == principal.user.id]
        driver_id = vehicles[0].id if vehicles else "unassigned"
        order_ids = {
            s.order_id
            for r in (plan.routes if plan else [])
            if r.vehicle_id == driver_id
            for s in r.stops
            if s.order_id
        }
        orders = [o for o in orders if o.id in order_ids]
        draft = None
        runs = []
        events = [e for e in events if e.payload.get("vehicle_id") == driver_id]
    current_route_ids = set()
    if plan:
        for vid in {r.vehicle_id for r in plan.routes}:
            current = next(
                (
                    r
                    for r in sorted(plan.routes, key=lambda r: r.wave_no)
                    if r.vehicle_id == vid
                    and any(
                        s.order_id
                        and db.get(Order, s.order_id).status
                        not in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}
                        for s in r.stops
                    )
                ),
                None,
            )
            if current:
                current_route_ids.add(current.id)
    anonymous = principal.role == Role.RESEARCHER and not principal.membership.publish_permission
    if anonymous:
        orders = []
        vehicles = []
        plan = None
        draft = None
        events = []
        runs = [r for r in runs if r.dataset_id]
    return {
        "schemaVersion": 1,
        "revision": org.revision,
        "orders": [frontend_order(o) for o in orders],
        "vehicles": [
            {
                "id": v.id,
                "plate": v.code,
                "name": v.name,
                "driver": db.get(User, v.driver_user_id).full_name
                if v.driver_user_id
                else v.driver_name or "Atanmamış",
                "capacityKg": v.capacity_weight_g / 1000,
                "capacityM3": v.capacity_volume_cm3 / 1000000,
                "shiftStart": v.shift_start.strftime("%H:%M"),
                "shiftEnd": v.shift_end.strftime("%H:%M"),
                "available": v.is_active,
                "color": v.color,
            }
            for v in vehicles
        ],
        "plan": frontend_plan(plan, driver_id),
        "draft": frontend_plan(draft) if draft else None,
        "runs": [frontend_run(db, r) for r in runs],
        "activity": [
            {
                "id": e.id,
                "title": {
                    "NEW_ORDER": "Yeni sipariş",
                    "CANCEL_ORDER": "Sipariş iptal edildi",
                    "VEHICLE_DELAY": "Gecikme bildirildi",
                    "VEHICLE_DEPARTED": "Araç yola çıktı",
                    "ORDER_DELIVERED": "Teslimat tamamlandı",
                    "PLAN_REQUESTED": "Planlama talebi",
                }.get(e.type, "Operasyon güncellendi"),
                "detail": "Olay sıra no: " + str(e.sequence),
                "at": iso(e.occurred_at),
                "type": "warning" if e.type == "VEHICLE_DELAY" else "info",
                **({"vehicleId": e.payload["vehicle_id"]} if e.payload.get("vehicle_id") else {}),
                **(
                    {"eventType": e.type, "planVersion": e.payload["plan_version"]}
                    if e.type == "VEHICLE_DEPARTED" and e.payload.get("route_id") in current_route_ids
                    else {}
                ),
            }
            for e in events
        ],
        "settings": {
            "organization": org.name,
            "depotName": depot.name if depot and not anonymous else "",
            "depotAddress": depot.address_text if depot and not anonymous else "",
            "depotLat": float(depot.lat) if depot and not anonymous else 0,
            "depotLng": float(depot.lng) if depot and not anonymous else 0,
            "defaultBudget": settings.default_change_budget if settings else 2,
            "defaultMode": settings.default_mode if settings else "classical",
            "notifications": settings.notifications if settings else True,
        },
    }
