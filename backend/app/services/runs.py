import copy
from datetime import timedelta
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
from app.domain.enums import Role, RunKind, RunStatus, SolverMode, PlanStatus
from app.domain.errors import DomainError
from app.auth.dependencies import planning, research
from app.schemas.requests import FrontendRun, QuantumConfig
from .common import org_lock, active, scoped, iso, today, audit, local_datetime
from .serialization import order_out, vehicle_out, depot_out, settings_out, route_out
from app.optimization.patches import canonical_hash


def snapshot(db, p, day, base=None, kind="INITIAL_PLAN"):
    depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not depot or not settings:
        raise DomainError(422, "DEPOT_REQUIRED", "Önce depo ve planlama ayarlarını kaydedin.")
    start = local_datetime(day, __import__("datetime").time(0))
    end = start + timedelta(days=1)
    orders = db.scalars(
        select(Order)
        .where(Order.org_id == p.org_id, Order.window_start >= start, Order.window_start < end)
        .order_by(Order.id)
    ).all()
    vehicles = db.scalars(
        select(Vehicle).where(Vehicle.org_id == p.org_id, Vehicle.is_active.is_(True)).order_by(Vehicle.id)
    ).all()
    if not vehicles or not orders:
        raise DomainError(
            422, "PLANNING_DATA_REQUIRED", "Planlama için sipariş ve kullanılabilir araç gerekli."
        )
    if any(not o.location_verified for o in orders if o.status.value not in {"CANCELLED", "UNSERVICEABLE"}):
        raise DomainError(422, "LOCATION_NOT_VERIFIED", "Sipariş koordinatlarını önce doğrulayın.")
    events = db.scalars(
        select(Event)
        .where(
            Event.org_id == p.org_id,
            Event.handled_run_id.is_(None),
            or_(
                Event.base_plan_version_id == base.id if base else False,
                Event.payload["order_id"].astext.in_([o.id for o in orders]),
                and_(Event.occurred_at >= start, Event.occurred_at < end, Event.type == "PLAN_REQUESTED"),
            ),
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
            for route in base.routes:
                if any(s.order_id == event.payload["order_id"] for s in route.stops):
                    broken.add(route.vehicle_id)
    routes = [route_out(db, r) for r in base.routes] if base else []
    for route in routes:
        for stop in route["stops"]:
            stop.pop("order", None)
    return {
        "plan_date": str(day),
        "now": iso(utcnow()),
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
    }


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
                    if s not in {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.STALE, RunStatus.CANCELLED}
                ]
            ),
        )
    )
    if count >= 3:
        raise DomainError(
            429, "RUN_QUOTA_EXCEEDED", "Önce devam eden çalıştırmaları tamamlayın veya iptal edin."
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
                503, "QPU_NOT_ENABLED", "Gerçek cihaz yapılandırılmamış. Aer simülatörünü seçin."
            )
    cap = min(settings.max_total_shots, compute.max_total_shots if compute else settings.max_total_shots)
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
            raise DomainError(409, "VERSION_CONFLICT", "Veriler güncellendi. Çalışma alanını yenileyin.")
        kind = RunKind.REPLAN if base else RunKind.INITIAL_PLAN
        mode = SolverMode.EXACT if base else SolverMode.PYVRP
        config = None
        if body.solver_mode != "classical":
            if not base:
                raise DomainError(
                    422, "INITIAL_PLAN_CLASSICAL", "Önce klasik başlangıç planını oluşturup yayımlayın."
                )
            mode = SolverMode.QAOA
            backend = {"qaoa_statevector": "statevector", "qaoa_noisy_simulator": "noisy", "qpu": "qpu"}[
                body.solver_mode
            ]
            maximum = min(settings.max_total_shots, body.compute_budget.max_total_shots)
            evals = min(30, (maximum - 4096) // 1024)
            if backend != "statevector" and evals < 8:
                raise DomainError(
                    422,
                    "SHOT_BUDGET_EXCEEDED",
                    "Atış bütçesi en az sekiz değerlendirme ve son örneklemeyi karşılamalı.",
                )
            config = QuantumConfig(
                backend=backend, p=body.qaoa.p, warm_start=body.qaoa.warm_start, maxiter=max(8, evals)
            )
            validate_quantum(config, settings, body.compute_budget)
        budget = body.stability.max_changed_existing_assignments
        trigger = db.scalar(
            select(Event)
            .where(Event.org_id == p.org_id, Event.handled_run_id.is_(None))
            .order_by(Event.sequence.desc())
        )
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
    if kind == RunKind.INITIAL_PLAN and active(db, p.org_id, day):
        raise DomainError(409, "ACTIVE_PLAN_EXISTS", "Bu gün için aktif plan var. Yeniden planlama kullanın.")
    source = snapshot(db, p, day, base, kind.value)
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
            "seconds": front["seconds"] if front else 60,
            "max_qubits": front["qubits"] if front else settings.max_qubits,
            "max_shots": front["shots"] if front else settings.max_total_shots,
        },
    )
    db.add(run)
    db.flush()
    db.add(
        RunEvent(
            org_id=p.org_id, run_id=run.id, status=RunStatus.QUEUED, message="Çalıştırma kuyruğa alındı."
        )
    )
    audit(db, p, "RUN_CREATED", "optimization_runs", run.id)
    return run


def get_run(db, p, identity, experiment_only=False):
    run = scoped(db, OptimizationRun, identity, p.org_id)
    if p.role == Role.RESEARCHER:
        if not run.dataset_id and not p.membership.publish_permission:
            raise DomainError(403, "FORBIDDEN", "Bu çalıştırmaya erişiminiz yok.")
    elif p.role not in {Role.ADMIN, Role.PLANNER}:
        raise DomainError(403, "FORBIDDEN", "Çalıştırmaya erişiminiz yok.")
    if experiment_only and not (run.dataset_id or run.experiment_id):
        raise DomainError(404, "NOT_FOUND", "Deney çalıştırması bulunamadı.")
    return run


def cancel(db, p, run):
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
    if p.role == Role.RESEARCHER and not (run.dataset_id or run.experiment_id):
        raise DomainError(403, "FORBIDDEN", "Canlı iş iptal yetkiniz yok.")
    run.status = RunStatus.CANCELLED
    run.finished_at = utcnow()
    db.add(
        RunEvent(org_id=p.org_id, run_id=run.id, status=RunStatus.CANCELLED, message="Kullanıcı iptal etti.")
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
            status in {RunStatus.COMPLETED, RunStatus.CANCELLED, RunStatus.STALE, RunStatus.FAILED}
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
        backend = {"qaoa_statevector": "statevector", "qaoa_noisy_simulator": "noisy", "qpu": "qpu"}[
            body.solver_mode
        ]
        evals = min(30, (body.compute_budget.max_total_shots - 4096) // 1024)
        config = QuantumConfig(
            backend=backend, p=body.qaoa.p, warm_start=body.qaoa.warm_start, maxiter=max(8, evals)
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
    db.add(RunEvent(org_id=p.org_id, run_id=run.id, status=RunStatus.QUEUED, message="Deney kuyruğa alındı."))
    return run
