import copy
from datetime import time, timedelta
from sqlalchemy import select, func, or_, and_
from app.database.models import (
    Experiment,
    Depot,
    SystemSettings,
    Order,
    Vehicle,
    Event,
    OptimizationRun,
    RunEvent,
    Dataset,
    PlanVersion,
)
from app.database.base import utcnow
from app.domain.enums import OrderStatus, Role, RunKind, RunStatus, SolverMode, PlanStatus
from app.domain.errors import DomainError
from app.auth.dependencies import planning, research
from app.schemas.requests import FrontendRun, QuantumConfig
from .common import org_lock, active, scoped, iso, today, audit, local_datetime
from .serialization import order_out, vehicle_out, depot_out, settings_out, route_out
from app.optimization.patches import canonical_hash
from app.optimization.distribution_start import distribution_start_at, start_time_message
from .planned_release import release_planned


def snapshot(
    db,
    p,
    day,
    base=None,
    kind="INITIAL_PLAN",
    *,
    vehicle_ids=None,
    order_ids=None,
    distribution_start=None,
):
    depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not depot or not settings:
        raise DomainError(422, "DEPOT_REQUIRED", "Önce depo ve planlama ayarlarını kaydedin.")
    start = local_datetime(day, time(0))
    end = start + timedelta(days=1)
    has_selection = vehicle_ids is not None or order_ids is not None
    base_routes = base.routes if base else []
    base_order_ids = {stop.order_id for route in base_routes for stop in route.stops if stop.order_id}
    day_orders = and_(Order.window_start >= start, Order.window_start < end)
    orders = db.scalars(
        select(Order)
        .where(
            Order.org_id == p.org_id,
            or_(day_orders, Order.id.in_(base_order_ids)) if has_selection and base else day_orders,
        )
        .order_by(Order.id)
    ).all()
    vehicles = db.scalars(
        select(Vehicle)
        .where(Vehicle.org_id == p.org_id, Vehicle.is_active.is_(True), Vehicle.deleted_at.is_(None))
        .order_by(Vehicle.id)
    ).all()
    if has_selection:
        terminal = {OrderStatus.CANCELLED, OrderStatus.DELIVERED, OrderStatus.UNSERVICEABLE}
        eligible_orders = {o.id for o in orders if o.status not in terminal and start <= o.window_start < end}
        if order_ids is not None:
            selected_orders = {str(identity) for identity in order_ids}
            if not selected_orders <= eligible_orders:
                raise DomainError(
                    422,
                    "ORDER_SELECTION_INVALID",
                    "Seçilen siparişlerden bazıları bu tarihte planlanamıyor.",
                )
        else:
            selected_orders = eligible_orders
        protected_ids = set()
        for route in base_routes:
            delivery = [s for s in route.stops if s.order_id]
            last_locked = max((i for i, s in enumerate(delivery) if s.is_locked), default=-1)
            protected_ids.update(s.order_id for s in delivery[:last_locked + 1])
        protected_ids.update(o.id for o in orders if o.status in {OrderStatus.LOADED, OrderStatus.DELIVERED})
        orders = [
            o
            for o in orders
            if o.id in selected_orders
            or o.id in protected_ids
        ]
        eligible_vehicles = {v.id for v in vehicles}
        required_vehicles = {r.vehicle_id for r in base_routes if any(s.order_id in protected_ids for s in r.stops)} | {
            o.loaded_vehicle_id for o in orders if o.loaded_vehicle_id
        }
        if not required_vehicles <= eligible_vehicles:
            raise DomainError(
                409,
                "BASE_VEHICLE_UNAVAILABLE",
                "Mevcut rotada veya yüklü siparişte kullanılan bir araç artık planlamaya açık değil.",
            )
        if vehicle_ids is not None:
            selected_vehicles = {str(identity) for identity in vehicle_ids}
            if not selected_vehicles <= eligible_vehicles:
                raise DomainError(422, "VEHICLE_SELECTION_INVALID", "Seçilen araçlardan bazıları kullanılamıyor.")
            vehicles = [v for v in vehicles if v.id in selected_vehicles or v.id in required_vehicles]
    if not vehicles or not orders:
        raise DomainError(
            422,
            "PLANNING_DATA_REQUIRED",
            "Planlama için sipariş ve kullanılabilir araç gerekli.",
        )
    if any(not o.location_verified for o in orders if o.status.value not in {"CANCELLED", "UNSERVICEABLE"}):
        raise DomainError(422, "LOCATION_NOT_VERIFIED", "Sipariş koordinatlarını önce doğrulayın.")
    base_event = Event.base_plan_version_id == base.id if base else False
    order_event = Event.payload["order_id"].astext.in_([o.id for o in orders])
    day_request = and_(Event.occurred_at >= start, Event.occurred_at < end, Event.type == "PLAN_REQUESTED")
    if has_selection:
        event_scope = or_(
            order_event,
            and_(
                base_event,
                Event.payload["order_id"].astext.is_(None),
                Event.payload["vehicle_id"].astext.in_([v.id for v in vehicles]),
            ),
            and_(Event.type == "PLAN_REQUESTED", base_event),
            and_(day_request, Event.base_plan_version_id.is_(None)),
        )
    else:
        event_scope = or_(base_event, order_event, day_request)
    events = db.scalars(
        select(Event)
        .where(
            Event.org_id == p.org_id,
            Event.handled_run_id.is_(None),
            event_scope,
        )
        .order_by(Event.sequence)
    ).all()
    delays = {}
    broken = set()
    for event in events:
        if event.type == "VEHICLE_DELAY":
            vid = event.payload["vehicle_id"]
            delays[vid] = delays.get(vid, 0) + int(event.payload["delay_s"])
            broken.add(vid)
        elif event.type == "CANCEL_ORDER" and base:
            for route in base_routes:
                if any(s.order_id == event.payload["order_id"] for s in route.stops):
                    broken.add(route.vehicle_id)
    routes = [route_out(db, r) for r in base_routes]
    selection_changed = False
    if has_selection and base:
        kept_orders = {o.id for o in orders}
        kept_vehicles = {v.id for v in vehicles}
        selection_changed = not base_order_ids <= kept_orders or any(r.vehicle_id not in kept_vehicles for r in base_routes)
        routes = [r for r in routes if r["vehicle_id"] in kept_vehicles]
        for route in routes:
            route["stops"] = [s for s in route["stops"] if not s["order_id"] or s["order_id"] in kept_orders]
        routes = [r for r in routes if any(s["order_id"] for s in r["stops"])]
    if has_selection and base:
        # PLANNED orders stay reusable: release them so they are planned again like new orders.
        routes, released = release_planned(routes, orders)
        selection_changed = selection_changed or released
    for route in routes:
        for stop in route["stops"]:
            stop.pop("order", None)
    source = {
        "plan_date": str(day),
        "now": iso(utcnow()),
        "distribution_start": iso(distribution_start) if distribution_start else None,
        "kind": kind,
        "depot": depot_out(depot),
        "settings": settings_out(settings),
        "vehicles": [vehicle_out(v) for v in vehicles],
        "orders": [
            {
                key: value
                for key, value in order_out(o).items()
                if key not in {"customer_name", "address_text", "created_at", "updated_at"}
            }
            | {"loaded_vehicle_id": o.loaded_vehicle_id}
            for o in orders
            if o.status.value != "UNSERVICEABLE"
        ],
        "base_routes": routes,
        "event_ids": [e.id for e in events],
        "delays": delays,
        "broken_vehicles": sorted(broken),
        "selection_changed": selection_changed,
    }
    if vehicle_ids is not None:
        source["selected_vehicle_ids"] = [v.id for v in vehicles]
    return source


def quota(db, p):
    count = db.scalar(
        select(func.count())
        .select_from(OptimizationRun)
        .where(
            OptimizationRun.org_id == p.org_id,
            OptimizationRun.created_by == p.user.id,
            OptimizationRun.status.in_(
                [
                    s
                    for s in RunStatus
                    if s
                    not in {
                        RunStatus.COMPLETED,
                        RunStatus.FAILED,
                        RunStatus.STALE,
                        RunStatus.CANCELLED,
                    }
                ]
            ),
        )
    )
    if count >= 3:
        raise DomainError(
            429,
            "RUN_QUOTA_EXCEEDED",
            "Önce devam eden çalıştırmaları tamamlayın veya iptal edin.",
        )


def validate_quantum(config, settings, compute=None):
    if not config:
        return
    if config.backend == "qpu":
        from app.config import get_settings
        from importlib.util import find_spec

        server = get_settings()
        if (
            not server.enable_qpu
            or not server.ibm_quantum_token
            or not server.ibm_quantum_backend
            or not find_spec("qiskit_ibm_runtime")
        ):
            raise DomainError(
                503,
                "QPU_NOT_ENABLED",
                "Gerçek cihaz yapılandırılmamış. Aer simülatörünü seçin.",
            )
    cap = min(
        settings.max_total_shots,
        compute.max_total_shots if compute else settings.max_total_shots,
    )
    required = config.final_shots + (
        config.shots * config.maxiter * config.restarts if config.backend != "statevector" else 0
    )
    if required > cap:
        raise DomainError(
            422,
            "SHOT_BUDGET_EXCEEDED",
            "Kuantum ayarları toplam atış sınırını aşıyor.",
            {"required": required, "maximum": cap},
        )


def create_run(db, p, body, frontend=False):
    planning(p)
    org = org_lock(db, p.org_id)
    quota(db, p)
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not settings:
        raise DomainError(422, "SETTINGS_REQUIRED", "Önce işletme ayarlarını kaydedin.")
    front = None
    if isinstance(body, FrontendRun):
        day = body.date
        base = active(db, p.org_id, day)
        if body.stability.reference_plan_version != body.base_plan_version:
            raise DomainError(422, "BASE_VERSION_MISMATCH", "Temel plan sürümleri eşleşmiyor.")
        if body.base_plan_version != (
            base.version_no if base else 0
        ) or body.snapshot_id != "revision-" + str(org.revision):
            raise DomainError(
                409,
                "VERSION_CONFLICT",
                "Veriler güncellendi. Çalışma alanını yenileyin.",
            )
        kind = RunKind.REPLAN if base else RunKind.INITIAL_PLAN
        mode = SolverMode.EXACT if base else SolverMode.PYVRP
        config = None
        if body.solver_mode != "classical":
            mode = SolverMode.QAOA
            backend = {
                "qaoa_statevector": "statevector",
                "qaoa_noisy_simulator": "noisy",
                "qpu": "qpu",
            }[body.solver_mode]
            maximum = min(settings.max_total_shots, body.compute_budget.max_total_shots)
            evals = min(30, (maximum - 4096) // 1024)
            if backend != "statevector" and evals < 8:
                raise DomainError(
                    422,
                    "SHOT_BUDGET_EXCEEDED",
                    "Atış bütçesi en az sekiz değerlendirme ve son örneklemeyi karşılamalı.",
                )
            config = QuantumConfig(
                backend=backend,
                p=body.qaoa.p,
                warm_start=body.qaoa.warm_start,
                maxiter=max(8, evals),
            )
            validate_quantum(config, settings, body.compute_budget)
        budget = body.stability.max_changed_existing_assignments
        front = {
            "purpose": "planning",
            "mode": body.solver_mode,
            "changeBudget": budget,
            "seconds": body.compute_budget.wall_clock_seconds,
            "qubits": min(settings.max_qubits, body.compute_budget.max_logical_qubits),
            "shots": min(settings.max_total_shots, body.compute_budget.max_total_shots),
            "p": body.qaoa.p,
            "warmStart": body.qaoa.warm_start,
            "date": str(day),
            "distributionStartTime": body.distribution_start_time.strftime("%H:%M"),
        }
    else:
        kind = body.kind
        mode = body.solver_mode
        config = body.quantum_config
        budget = body.change_budget if body.change_budget is not None else settings.default_change_budget
        base = (
            scoped(db, PlanVersion, body.base_plan_version_id, p.org_id)
            if body.base_plan_version_id
            else None
        )
        day = base.plan_date if base else today()
        if base and base.status != PlanStatus.PUBLISHED:
            raise DomainError(409, "VERSION_CONFLICT", "Temel plan artık aktif değil.")
        trigger = scoped(db, Event, body.trigger_event_id, p.org_id) if body.trigger_event_id else None
        validate_quantum(config, settings)
    start_at = (
        distribution_start_at(day, body.distribution_start_time) if body.distribution_start_time else None
    )
    if kind == RunKind.INITIAL_PLAN and active(db, p.org_id, day):
        raise DomainError(
            409,
            "ACTIVE_PLAN_EXISTS",
            "Bu gün için aktif plan var. Yeniden planlama kullanın.",
        )
    has_selection = body.vehicle_ids is not None or body.order_ids is not None
    source = snapshot(
        db,
        p,
        day,
        base,
        kind.value,
        vehicle_ids=body.vehicle_ids,
        order_ids=body.order_ids,
        distribution_start=start_at,
    )
    if start_at is not None:
        message, late_ids = start_time_message(source["orders"], start_at)
        if message:
            raise DomainError(422, "DISTRIBUTION_START_TOO_LATE", message, {"order_external_ids": late_ids})
    if front is not None:
        trigger_query = select(Event).where(Event.org_id == p.org_id, Event.handled_run_id.is_(None))
        if has_selection:
            trigger_query = trigger_query.where(Event.id.in_(source["event_ids"]))
        trigger = db.scalar(trigger_query.order_by(Event.sequence.desc()).limit(1))
        if base and not trigger:
            trigger = Event(
                org_id=p.org_id,
                type="PLAN_REQUESTED",
                payload={},
                occurred_at=utcnow(),
                base_plan_version_id=base.id,
                created_by=p.user.id,
            )
            db.add(trigger)
            db.flush()
            source["event_ids"].append(trigger.id)
    elif has_selection and trigger and trigger.id not in source["event_ids"]:
        raise DomainError(422, "TRIGGER_OUT_OF_SCOPE", "Planlama olayı seçilen araç ve siparişlere ait değil.")
    if kind == RunKind.INITIAL_PLAN and mode == SolverMode.QAOA:
        from app.optimization.initial_planning import preflight_initial

        try:
            preflight_initial(source, front["qubits"] if front else settings.max_qubits)
        except ValueError as exc:
            code = str(exc)
            message = (
                "Siparişlerden en az biri hiçbir aktif aracın ağırlık/hacim kapasitesine sığmıyor."
                if code == "INITIAL_ORDER_CAPACITY"
                else "İlk kuantum planı için sipariş, aktif araç ve en az bir mantıksal kübit gerekli."
            )
            raise DomainError(422, code, message)
    run = OptimizationRun(
        org_id=p.org_id,
        kind=kind,
        solver_mode=mode,
        status=RunStatus.QUEUED,
        base_plan_version_id=base.id if base else None,
        trigger_event_id=trigger.id if trigger else None,
        change_budget=budget,
        quantum_config=config.model_dump(mode="json") if config else None,
        created_by=p.user.id,
        base_revision=org.revision,
        snapshot=source,
        snapshot_hash=canonical_hash(source),
        config={
            "date": str(day),
            "frontend": front,
            "seconds": front["seconds"] if front else (0 if mode == SolverMode.QAOA else 60),
            "max_qubits": front["qubits"] if front else settings.max_qubits,
            "max_shots": front["shots"] if front else settings.max_total_shots,
        },
    )
    db.add(run)
    db.flush()
    db.add(
        RunEvent(
            org_id=p.org_id,
            run_id=run.id,
            status=RunStatus.QUEUED,
            message="Çalıştırma kuyruğa alındı.",
        )
    )
    audit(db, p, "RUN_CREATED", "optimization_runs", run.id)
    return run


def get_run(db, p, identity, experiment_only=False):
    run = scoped(db, OptimizationRun, identity, p.org_id)
    if run.hidden_at:
        raise DomainError(404, "NOT_FOUND", "Çalıştırma bulunamadı.")
    if p.role != Role.ADMIN:
        raise DomainError(403, "FORBIDDEN", "Çalıştırmaya erişiminiz yok.")
    if experiment_only and not (run.dataset_id or run.experiment_id):
        raise DomainError(404, "NOT_FOUND", "Deney çalıştırması bulunamadı.")
    return run


def cancel(db, p, run):
    if p.role != Role.ADMIN:
        raise DomainError(403, "FORBIDDEN", "Çalıştırma iptal yetkiniz yok.")
    org_lock(db, p.org_id)
    db.refresh(run)
    if run.status not in {
        RunStatus.QUEUED,
        RunStatus.PREPARING,
        RunStatus.GENERATING_PATCHES,
        RunStatus.BUILDING_QUBO,
        RunStatus.SOLVING,
    }:
        raise DomainError(409, "RUN_NOT_CANCELLABLE", "Bu aşamadaki iş iptal edilemez.")
    run.status = RunStatus.CANCELLED
    run.finished_at = utcnow()
    db.add(
        RunEvent(
            org_id=p.org_id,
            run_id=run.id,
            status=RunStatus.CANCELLED,
            message="Kullanıcı iptal etti.",
        )
    )
    audit(db, p, "RUN_CANCELLED", "optimization_runs", run.id)
    if run.experiment_id:
        db.flush()
        experiment = db.scalar(select(Experiment).where(Experiment.id == run.experiment_id).with_for_update())
        statuses = list(
            db.scalars(
                select(OptimizationRun.status).where(OptimizationRun.experiment_id == run.experiment_id)
            )
        )
        if all(
            status
            in {
                RunStatus.COMPLETED,
                RunStatus.CANCELLED,
                RunStatus.STALE,
                RunStatus.FAILED,
            }
            for status in statuses
        ):
            experiment.status = "FAILED"


def create_experiment_run(db, p, body):
    research(p)
    org = org_lock(db, p.org_id)
    quota(db, p)
    dataset = scoped(db, Dataset, body.dataset_id, p.org_id)
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not settings:
        raise DomainError(422, "SETTINGS_REQUIRED", "Sistem ayarları bulunamadı.")
    config = None
    mode = SolverMode.EXACT
    if body.solver_mode != "classical":
        mode = SolverMode.QAOA
        backend = {
            "qaoa_statevector": "statevector",
            "qaoa_noisy_simulator": "noisy",
            "qpu": "qpu",
        }[body.solver_mode]
        evals = min(30, (body.compute_budget.max_total_shots - 4096) // 1024)
        config = QuantumConfig(
            backend=backend,
            p=body.qaoa.p,
            warm_start=body.qaoa.warm_start,
            maxiter=max(8, evals),
        )
        validate_quantum(config, settings, body.compute_budget)
    source = copy.deepcopy(dataset.snapshot)
    front = {
        "purpose": "experiment",
        "datasetId": dataset.id,
        "mode": body.solver_mode,
        "changeBudget": settings.default_change_budget,
        "seconds": body.compute_budget.wall_clock_seconds,
        "qubits": min(settings.max_qubits, body.compute_budget.max_logical_qubits),
        "shots": min(settings.max_total_shots, body.compute_budget.max_total_shots),
        "p": body.qaoa.p,
        "warmStart": body.qaoa.warm_start,
        "date": source["plan_date"],
    }
    run = OptimizationRun(
        org_id=p.org_id,
        kind=RunKind.REPLAN,
        solver_mode=mode,
        status=RunStatus.QUEUED,
        dataset_id=dataset.id,
        change_budget=settings.default_change_budget,
        quantum_config=config.model_dump(mode="json") if config else None,
        created_by=p.user.id,
        base_revision=org.revision,
        snapshot=source,
        snapshot_hash=dataset.content_hash,
        config={
            "date": source["plan_date"],
            "frontend": front,
            "seconds": front["seconds"],
            "max_qubits": front["qubits"],
            "max_shots": front["shots"],
        },
    )
    db.add(run)
    db.flush()
    db.add(
        RunEvent(
            org_id=p.org_id,
            run_id=run.id,
            status=RunStatus.QUEUED,
            message="Deney kuyruğa alındı.",
        )
    )
    return run
