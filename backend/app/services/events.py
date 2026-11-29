from sqlalchemy import select
from app.database.models import Event, Order, Vehicle, VehicleState, Route, Depot, PlanVersion
from app.database.base import utcnow
from app.domain.enums import OrderStatus, Role
from app.domain.errors import DomainError
from app.auth.dependencies import planning
from app.schemas.requests import CanonicalEvent, CanonicalOrder
from .common import org_lock, scoped, active, point, bump, audit, today
from . import orders


def own_vehicle(db, p, identity):
    vehicle = scoped(db, Vehicle, identity, p.org_id)
    if p.role == Role.DRIVER and vehicle.driver_user_id != p.user.id:
        raise DomainError(404, "NOT_FOUND", "Araç bulunamadı.")
    return vehicle


def vehicle_route(db, p, vehicle_id):
    plan = active(db, p.org_id)
    if not plan:
        raise DomainError(404, "NO_ACTIVE_PLAN", "Yayımlanmış plan bulunamadı.")
    routes = [r for r in plan.routes if r.vehicle_id == vehicle_id]
    for route in sorted(routes, key=lambda r: r.wave_no):
        if any(
            s.order_id
            and db.get(Order, s.order_id).status not in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}
            for s in route.stops
        ):
            return plan, route
    raise DomainError(409, "NO_ROUTE_TODAY", "Tamamlanmamış rota bulunamadı.")


def deliver(db, p, stop, delivered_at=None):
    org_lock(db, p.org_id)
    db.refresh(stop)
    route = scoped(db, Route, stop.route_id, p.org_id)
    own_vehicle(db, p, route.vehicle_id)
    if stop.delivered_at:
        return stop
    plan = scoped(db, PlanVersion, route.plan_version_id, p.org_id)
    from app.domain.enums import PlanStatus

    if plan.status != PlanStatus.PUBLISHED or plan.plan_date != today():
        raise DomainError(409, "INVALID_STATE", "Teslimat yalnız bugünkü yayımlanmış rotada yapılabilir.")
    next_stop = next(
        (
            s
            for s in route.stops
            if s.order_id
            and db.get(Order, s.order_id).status not in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}
        ),
        None,
    )
    if not next_stop or next_stop.id != stop.id:
        raise DomainError(409, "STOP_OUT_OF_ORDER", "Önce sıradaki teslimatı tamamlayın.")
    order = scoped(db, Order, stop.order_id, p.org_id)
    if order.status not in {OrderStatus.PLANNED, OrderStatus.LOADED}:
        raise DomainError(409, "INVALID_STATE", "Sipariş teslimata açık değil.")
    at = delivered_at or utcnow()
    if at.tzinfo is None or at > utcnow() + __import__("datetime").timedelta(minutes=5):
        raise DomainError(422, "VALIDATION_ERROR", "Teslimat zamanı geçersiz.")
    stop.delivered_at = at
    stop.is_locked = True
    order.status = OrderStatus.DELIVERED
    previous = db.scalar(
        select(VehicleState)
        .where(VehicleState.org_id == p.org_id, VehicleState.vehicle_id == route.vehicle_id)
        .order_by(VehicleState.recorded_at.desc())
    )
    db.add(
        VehicleState(
            org_id=p.org_id,
            vehicle_id=route.vehicle_id,
            location=point(stop.lat, stop.lng),
            recorded_at=at,
            status="EN_ROUTE",
            delay_s=previous.delay_s if previous else 0,
            current_route_id=route.id,
            next_stop_sequence=next(
                (
                    s.sequence
                    for s in route.stops
                    if s.sequence > stop.sequence and s.order_id and not s.delivered_at
                ),
                route.stops[-1].sequence,
            ),
        )
    )
    db.add(
        Event(
            org_id=p.org_id,
            type="ORDER_DELIVERED",
            payload={"order_id": order.id, "vehicle_id": route.vehicle_id},
            occurred_at=at,
            base_plan_version_id=plan.id,
            created_by=p.user.id,
        )
    )
    bump(db, p.org_id)
    audit(db, p, "STOP_DELIVERED", "route_stops", stop.id)
    return stop


def record(db, p, body, driver_scoped=False):
    org_lock(db, p.org_id)
    if isinstance(body, CanonicalEvent):
        if not driver_scoped:
            planning(p)
        kind = body.type
        payload = dict(body.payload)
        at = body.occurred_at
        if body.base_plan_version_id:
            base = scoped(db, PlanVersion, body.base_plan_version_id, p.org_id)
        else:
            base = active(db, p.org_id)
        client_id = None
    else:
        kind = {"ORDER_CANCELLED": "CANCEL_ORDER", "VEHICLE_DELAYED": "VEHICLE_DELAY"}.get(
            body.type, body.type
        )
        payload = {"order_id": str(body.order_id)} if body.order_id else {"vehicle_id": str(body.vehicle_id)}
        if body.delay_minutes is not None:
            payload["delay_s"] = body.delay_minutes * 60
        at = body.occurred_at or utcnow()
        base = active(db, p.org_id)
        client_id = body.event_id
        existing = db.scalar(
            select(Event).where(Event.org_id == p.org_id, Event.client_event_id == client_id)
        )
        if existing:
            return existing
    if kind == "NEW_ORDER":
        order = orders.create(db, p, CanonicalOrder.model_validate(payload["order"]), False)
        payload = {"order_id": order.id}
    elif kind == "CANCEL_ORDER":
        planning(p)
        order = scoped(db, Order, payload["order_id"], p.org_id, True)
        if order.status in {OrderStatus.LOADED, OrderStatus.DELIVERED}:
            raise DomainError(
                409, "ORDER_NOT_CANCELLABLE", "Yüklenmiş veya teslim edilmiş sipariş iptal edilemez."
            )
        payload["previous_status"] = order.status.value
        order.status = OrderStatus.CANCELLED
    elif kind == "ORDER_DELIVERED":
        if p.role not in {Role.ADMIN, Role.DRIVER}:
            raise DomainError(403, "FORBIDDEN", "Teslimat yetkiniz yok.")
        order = scoped(db, Order, payload["order_id"], p.org_id)
        if not base:
            raise DomainError(404, "NO_ACTIVE_PLAN", "Yayımlanmış plan bulunamadı.")
        stop = next((s for r in base.routes for s in r.stops if s.order_id == order.id), None)
        if not stop:
            raise DomainError(404, "NOT_FOUND", "Teslimat durağı bulunamadı.")
        deliver(db, p, stop, at)
        db.flush()
        return db.scalar(
            select(Event)
            .where(
                Event.org_id == p.org_id,
                Event.type == "ORDER_DELIVERED",
                Event.payload["order_id"].astext == order.id,
            )
            .order_by(Event.created_at.desc())
        )
    elif kind in {"VEHICLE_DELAY", "VEHICLE_DEPARTED"}:
        if p.role not in {Role.ADMIN, Role.PLANNER, Role.DRIVER}:
            raise DomainError(403, "FORBIDDEN", "Araç bildirimi yetkiniz yok.")
        vehicle = own_vehicle(db, p, payload["vehicle_id"])
        plan, route = vehicle_route(db, p, vehicle.id)
        depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
        previous = db.scalar(
            select(VehicleState)
            .where(VehicleState.org_id == p.org_id, VehicleState.vehicle_id == vehicle.id)
            .order_by(VehicleState.recorded_at.desc())
        )
        coordinates = payload.get("location") or (
            {"lat": previous.lat, "lng": previous.lng} if previous else {"lat": depot.lat, "lng": depot.lng}
        )
        if kind == "VEHICLE_DELAY":
            delay = int(payload.get("delay_s", 0))
            if not 60 <= delay <= 14400:
                raise DomainError(422, "VALIDATION_ERROR", "Gecikme 1–240 dakika arasında olmalı.")
        else:
            if p.role == Role.PLANNER:
                raise DomainError(403, "FORBIDDEN", "Yola çıkış sürücü tarafından bildirilir.")
            if db.scalar(
                select(Event.id).where(
                    Event.org_id == p.org_id, Event.type == kind, Event.payload["route_id"].astext == route.id
                )
            ):
                raise DomainError(409, "ALREADY_DEPARTED", "Bu dalga için yola çıkış zaten bildirildi.")
            for stop in route.stops:
                if stop.order_id:
                    order = db.get(Order, stop.order_id)
                    if order.ready_at and order.ready_at > at:
                        raise DomainError(
                            409, "ORDER_NOT_READY", "Rotadaki tüm paketler henüz yüklemeye hazır değil."
                        )
                    if order.status == OrderStatus.PLANNED:
                        order.status = OrderStatus.LOADED
                        order.loaded_vehicle_id = vehicle.id
                        stop.is_locked = True
            delay = 0
        state = VehicleState(
            org_id=p.org_id,
            vehicle_id=vehicle.id,
            location=point(**coordinates),
            status="DELAYED" if kind == "VEHICLE_DELAY" else "EN_ROUTE",
            delay_s=(previous.delay_s if previous else 0) + delay,
            current_route_id=route.id,
            next_stop_sequence=next(
                (s.sequence for s in route.stops if s.order_id and not s.delivered_at), None
            ),
        )
        db.add(state)
        db.flush()
        payload = {
            **payload,
            "vehicle_state_id": state.id,
            "route_id": route.id,
            "plan_version": plan.version_no,
            "wave_no": route.wave_no,
        }
        base = plan
    event = Event(
        org_id=p.org_id,
        type=kind,
        payload=payload,
        occurred_at=at,
        base_plan_version_id=base.id if base else None,
        client_event_id=client_id,
        created_by=p.user.id,
    )
    db.add(event)
    bump(db, p.org_id)
    db.flush()
    audit(db, p, "EVENT_CREATED", "events", event.id, {"type": kind})
    return event
