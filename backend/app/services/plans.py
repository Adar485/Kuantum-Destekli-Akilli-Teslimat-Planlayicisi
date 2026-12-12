from sqlalchemy import select
from app.database.models import PlanVersion, Route, RouteStop, Order, OptimizationRun, Event
from app.database.base import utcnow
from app.domain.enums import PlanStatus, OrderStatus
from app.domain.errors import DomainError
from app.optimization.validation import validate, plan_cost, assignments_from_routes, build_routes, dt
from .common import org_lock, scoped, plan_lookup, active, point, bump, audit
from .geometry import line_wkt


def save_draft(db, run, snapshot, routes, changes):
    plan = PlanVersion(
        org_id=run.org_id,
        parent_version_id=run.base_plan_version_id,
        source_run_id=run.id,
        plan_date=__import__("datetime").date.fromisoformat(snapshot["plan_date"]),
        base_revision=run.base_revision,
        total_distance_m=sum(r["distance_m"] for r in routes),
        total_duration_s=sum(r["duration_s"] for r in routes),
        total_cost=plan_cost(snapshot, routes),
        changed_assignments=changes,
        created_by=run.created_by,
        status=PlanStatus.DRAFT,
    )
    db.add(plan)
    db.flush()
    for values in routes:
        route = Route(
            org_id=run.org_id,
            plan_version_id=plan.id,
            vehicle_id=values["vehicle_id"],
            wave_no=values["wave_no"],
            start_at=dt(values["start_at"]),
            end_at=dt(values["end_at"]),
            distance_m=values["distance_m"],
            duration_s=values["duration_s"],
            load_weight_g=values["load_weight_g"],
            load_volume_cm3=values["load_volume_cm3"],
            geometry=line_wkt(values.get("road_geometry")),
        )
        db.add(route)
        db.flush()
        for s in values["stops"]:
            db.add(
                RouteStop(
                    org_id=run.org_id,
                    route_id=route.id,
                    sequence=s["sequence"],
                    stop_type=s["stop_type"],
                    order_id=s["order_id"],
                    location=point(**s["location"]),
                    arrival_at=dt(s["arrival_at"]),
                    service_start_at=dt(s["service_start_at"]),
                    departure_at=dt(s["departure_at"]),
                    load_weight_after_g=s["load_weight_after_g"],
                    load_volume_after_cm3=s["load_volume_after_cm3"],
                    is_locked=s["is_locked"],
                    delivered_at=dt(s["delivered_at"]) if s.get("delivered_at") else None,
                )
            )
    run.result_plan_version_id = plan.id
    return plan


def publish(db, p, identity, body, if_match=None):
    org = org_lock(db, p.org_id)
    plan = plan_lookup(db, identity, p.org_id, True)
    if plan.status != PlanStatus.DRAFT:
        raise DomainError(409, "INVALID_STATE", "Yalnız taslak plan yayımlanabilir.")
    current = active(db, p.org_id, plan.plan_date)
    if if_match is not None:
        if str(org.revision) != if_match.strip('"'):
            raise DomainError(409, "VERSION_CONFLICT", "Veriler güncellendi. Yeni planlama oluşturun.")
    if body.expected_active_version is not None:
        expected = str(body.expected_active_version)
        actual = str(current.version_no if current else 0)
        if expected not in {actual, current.id if current else "0"}:
            raise DomainError(409, "VERSION_CONFLICT", "Aktif plan sürümü değişti.")
    elif if_match is None:
        raise DomainError(400, "VERSION_REQUIRED", "Beklenen sürüm veya If-Match başlığı gerekli.")
    if plan.base_revision != org.revision:
        raise DomainError(409, "VERSION_CONFLICT", "Taslağın kaynak verileri değişti.")
    if plan.parent_version_id != (current.id if current else None):
        raise DomainError(409, "VERSION_CONFLICT", "Taslağın temel planı artık aktif değil.")
    run = scoped(db, OptimizationRun, plan.source_run_id, p.org_id)
    if run.dataset_id or run.experiment_id:
        raise DomainError(
            403, "EXPERIMENT_NOT_PUBLISHABLE", "Araştırma çalıştırması canlı plana yayımlanamaz."
        )
    from .serialization import route_out

    routes = [route_out(db, r) for r in plan.routes]
    issues, _ = validate(run.snapshot, routes, run.metrics.get("deferred_order_ids", []), run.change_budget)
    if issues:
        raise DomainError(422, "PLAN_INVALID", "Plan kısıtları sağlanmıyor.", {"violations": issues})
    if current:
        current.status = PlanStatus.SUPERSEDED
        db.flush()
    plan.status = PlanStatus.PUBLISHED
    plan.published_at = utcnow()
    deferred = set(run.metrics.get("deferred_order_ids", []))
    assigned = {s.order_id for r in plan.routes for s in r.stops if s.order_id}
    previous_ids = {s.order_id for r in current.routes for s in r.stops if s.order_id} if current else set()
    for order in db.scalars(select(Order).where(Order.org_id == p.org_id, Order.id.in_(previous_ids - assigned - deferred))):
        if order.status == OrderStatus.PLANNED:
            order.status = OrderStatus.PENDING
    for order in db.scalars(select(Order).where(Order.org_id == p.org_id, Order.id.in_(assigned | deferred))):
        if order.status not in {OrderStatus.DELIVERED, OrderStatus.LOADED, OrderStatus.CANCELLED}:
            order.status = OrderStatus.DEFERRED if order.id in deferred else OrderStatus.PLANNED
    event_ids = run.snapshot.get("event_ids", [])
    for event in db.scalars(select(Event).where(Event.org_id == p.org_id, Event.id.in_(event_ids))):
        event.handled_run_id = run.id
    bump(db, p.org_id)
    audit(db, p, "PLAN_PUBLISHED", "plan_versions", plan.id, {"version": plan.version_no})
    db.commit()
    return plan


def reject(db, p, identity, reason=None):
    org_lock(db, p.org_id)
    plan = plan_lookup(db, identity, p.org_id, True)
    if plan.status != PlanStatus.DRAFT:
        raise DomainError(409, "INVALID_STATE", "Yalnız taslak plan reddedilebilir.")
    plan.status = PlanStatus.REJECTED
    audit(db, p, "PLAN_REJECTED", "plan_versions", plan.id)
    db.commit()
    return plan


def move_stop(db, p, identity, body, if_match):
    org = org_lock(db, p.org_id)
    plan = plan_lookup(db, identity, p.org_id, True)
    if plan.status != PlanStatus.DRAFT or plan.base_revision != org.revision or if_match != str(org.revision):
        raise DomainError(409, "VERSION_CONFLICT", "Taslak veya veri sürümü değişti.")
    run = scoped(db, OptimizationRun, plan.source_run_id, p.org_id)
    from .serialization import route_out

    routes = [route_out(db, r) for r in plan.routes]
    assignments = assignments_from_routes(routes)
    vid = str(body.vehicle_id)
    if vid not in assignments:
        raise DomainError(404, "NOT_FOUND", "Araç rotası bulunamadı.")
    flattened = [
        (w, i, identity) for w, wave in enumerate(assignments[vid]) for i, identity in enumerate(wave)
    ]
    if max(body.from_index, body.to_index) >= len(flattened):
        raise DomainError(422, "VALIDATION_ERROR", "Durak indeksi geçersiz.")
    wa, ia, a = flattened[body.from_index]
    wb, ib, b = flattened[body.to_index]
    if wa != wb:
        raise DomainError(422, "WAVE_BOUNDARY", "Duraklar dalgalar arasında bu işlemle taşınamaz.")
    assignments[vid][wa][ia], assignments[vid][wb][ib] = b, a
    proposal = build_routes(run.snapshot, assignments)
    issues, changes = validate(
        run.snapshot, proposal, run.metrics.get("deferred_order_ids", []), run.change_budget
    )
    if issues:
        raise DomainError(
            422, "PLAN_INVALID", "Yeni sıra plan kısıtlarını ihlal ediyor.", {"violations": issues}
        )
    # Keep version identity, replace only this draft's component records.
    plan.routes.clear()
    db.flush()
    for r in proposal:
        route = Route(
            org_id=p.org_id,
            plan_version_id=plan.id,
            vehicle_id=r["vehicle_id"],
            wave_no=r["wave_no"],
            start_at=dt(r["start_at"]),
            end_at=dt(r["end_at"]),
            distance_m=r["distance_m"],
            duration_s=r["duration_s"],
            load_weight_g=r["load_weight_g"],
            load_volume_cm3=r["load_volume_cm3"],
        )
        plan.routes.append(route)
        db.flush()
        for s in r["stops"]:
            route.stops.append(
                RouteStop(
                    org_id=p.org_id,
                    sequence=s["sequence"],
                    stop_type=s["stop_type"],
                    order_id=s["order_id"],
                    location=point(**s["location"]),
                    arrival_at=dt(s["arrival_at"]),
                    service_start_at=dt(s["service_start_at"]),
                    departure_at=dt(s["departure_at"]),
                    load_weight_after_g=s["load_weight_after_g"],
                    load_volume_after_cm3=s["load_volume_after_cm3"],
                    is_locked=s["is_locked"],
                    delivered_at=dt(s["delivered_at"]) if s.get("delivered_at") else None,
                )
            )
    plan.total_distance_m = sum(r["distance_m"] for r in proposal)
    plan.total_duration_s = sum(r["duration_s"] for r in proposal)
    plan.total_cost = plan_cost(run.snapshot, proposal)
    plan.changed_assignments = changes
    audit(db, p, "DRAFT_REORDERED", "plan_versions", plan.id)
    db.commit()
    return plan
