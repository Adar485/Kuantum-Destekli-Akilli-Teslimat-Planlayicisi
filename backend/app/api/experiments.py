from app.schemas.responses import Page, DatasetOut, ExperimentOut
import copy
from uuid import UUID, uuid5, NAMESPACE_URL
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, research, planning
from app.database.session import get_db
from app.database.models import Dataset, Experiment, OptimizationRun, RunEvent, SystemSettings
from app.database.base import uid
from app.domain.enums import Role, RunKind, RunStatus, SolverMode, OrderStatus
from app.domain.errors import DomainError
from app.schemas.requests import DatasetCreate, ExperimentCreate, CanonicalOrder, CanonicalVehicle, DepotInput
from app.services import runs, idempotency
from app.services.common import org_lock, scoped, active
from app.optimization.patches import canonical_hash
from .pagination import paginate

router = APIRouter(tags=["Research datasets experiments"])


def dataset_out(row, detail=False):
    result = {
        "id": row.id,
        "name": row.name,
        "content_hash": row.content_hash,
        "created_at": row.created_at,
        "created_by": row.created_by,
    }
    if detail:
        result["snapshot"] = row.snapshot
    return result


@router.get("/datasets", response_model=Page[DatasetOut], response_model_exclude_unset=True)
def datasets(
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    research(p)
    return paginate(db, Dataset, [Dataset.org_id == p.org_id], dataset_out, page, page_size, sort)


@router.get("/datasets/{identity}", response_model=DatasetOut, response_model_exclude_unset=True)
def dataset(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    research(p)
    return dataset_out(scoped(db, Dataset, identity, p.org_id), True)


@router.post("/datasets", status_code=201, response_model=DatasetOut, response_model_exclude_unset=True)
def create_dataset(body: DatasetCreate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    research(p)
    org_lock(db, p.org_id)
    namespace = uid()
    try:
        raw = body.snapshot
        if set(raw) - {"plan_date", "now", "depot", "vehicles", "orders", "base_routes"}:
            raise ValueError()
        if not 1 <= len(raw["vehicles"]) <= 32 or not 1 <= len(raw["orders"]) <= 200:
            raise ValueError()
        depot_input = dict(raw["depot"])
        depot_input.pop("id", None)
        depot = DepotInput.model_validate(depot_input).model_dump(mode="json")
        depot["name"] = "Araştırma deposu"
        depot["address_text"] = ""
        mapping = {}
        vehicles = []
        orders = []

        def anonymous(identity):
            key = str(UUID(str(identity)))
            return mapping.setdefault(key, str(uuid5(NAMESPACE_URL, namespace + key)))

        for row in raw["vehicles"]:
            source = dict(row)
            old = source.pop("id")
            source.pop("driver_user_id", None)
            value = CanonicalVehicle.model_validate(source).model_dump(mode="json")
            value.update(
                {
                    "id": anonymous(old),
                    "code": "VEHICLE-" + str(len(vehicles) + 1),
                    "name": "Araç " + str(len(vehicles) + 1),
                    "driver_user_id": None,
                }
            )
            vehicles.append(value)
        for row in raw["orders"]:
            source = dict(row)
            old = source.pop("id")
            status = OrderStatus(source.pop("status", "PENDING"))
            source.pop("created_at", None)
            source.pop("updated_at", None)
            verified = source.pop("location_verified", True)
            loaded = source.pop("loaded_vehicle_id", None)
            value = CanonicalOrder.model_validate(source).model_dump(mode="json")
            value.pop("customer_name")
            value.pop("address_text")
            value.update(
                {
                    "id": anonymous(old),
                    "external_id": "ORDER-" + str(len(orders) + 1),
                    "status": status.value,
                    "location_verified": verified,
                    "loaded_vehicle_id": anonymous(loaded) if loaded else None,
                }
            )
            orders.append(value)
        base = copy.deepcopy(raw.get("base_routes", []))
        vehicle_ids = {v["id"] for v in vehicles}
        order_ids = {o["id"] for o in orders}
        for index, route in enumerate(base):
            route.pop("id", None)
            route.pop("plan_version_id", None)
            route["vehicle_id"] = anonymous(route["vehicle_id"])
            if route["vehicle_id"] not in vehicle_ids:
                raise ValueError()
            for stop in route["stops"]:
                stop.pop("id", None)
                stop.pop("route_id", None)
                stop.pop("order", None)
                if stop.get("order_id"):
                    stop["order_id"] = anonymous(stop["order_id"])
                    if stop["order_id"] not in order_ids:
                        raise ValueError()
            route.pop("geometry", None)
            from app.schemas.datasets import DatasetRoute

            base[index] = DatasetRoute.model_validate(route).model_dump(mode="json")
        if len(vehicle_ids) != len(vehicles) or len(order_ids) != len(orders):
            raise ValueError()
        if any(o["loaded_vehicle_id"] and o["loaded_vehicle_id"] not in vehicle_ids for o in orders):
            raise ValueError()
        from datetime import date, datetime

        day = str(date.fromisoformat(raw["plan_date"]))
        instant = datetime.fromisoformat(raw.get("now", day + "T08:00:00+03:00").replace("Z", "+00:00"))
        if instant.tzinfo is None:
            raise ValueError()
        source = {
            "plan_date": day,
            "now": instant.isoformat(),
            "kind": "REPLAN",
            "depot": depot,
            "vehicles": vehicles,
            "orders": orders,
            "base_routes": base,
            "event_ids": [],
            "delays": {},
            "broken_vehicles": [],
        }
        settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
        from app.services.serialization import settings_out

        if not settings:
            raise ValueError()
        source["settings"] = settings_out(settings)
    except Exception:
        raise DomainError(
            422, "DATASET_SCHEMA", "Veri kümesinin depo, araç, sipariş ve rota yapısını kontrol edin."
        ) from None
    row = Dataset(
        org_id=p.org_id,
        name=body.name,
        snapshot=source,
        content_hash=canonical_hash(source),
        created_by=p.user.id,
    )
    db.add(row)
    db.commit()
    return dataset_out(row)


def experiment_out(db, row, detail=True):
    result = {
        key: getattr(row, key)
        for key in (
            "id",
            "name",
            "trigger_event_id",
            "base_plan_version_id",
            "dataset_id",
            "candidate_pool_hash",
            "solver_modes",
            "status",
            "created_by",
            "created_at",
        )
    }
    if detail:
        result["runs"] = [
            {
                "id": r.id,
                "solver_mode": r.solver_mode.value,
                "quantum_config": r.quantum_config,
                "status": r.status.value,
                "outcome": r.outcome,
                "metrics": r.metrics,
            }
            for r in db.scalars(
                select(OptimizationRun)
                .where(OptimizationRun.org_id == row.org_id, OptimizationRun.experiment_id == row.id)
                .order_by(OptimizationRun.created_at)
            )
        ]
    return result


@router.post("/experiments", response_model=ExperimentOut, response_model_exclude_unset=True)
def create_experiment(
    body: ExperimentCreate,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    research(p)

    def operation():
        org = org_lock(db, p.org_id)
        runs.quota(db, p)
        settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
        if not settings:
            raise DomainError(422, "SETTINGS_REQUIRED", "Sistem ayarları gerekli.")
        if body.dataset_id:
            source = copy.deepcopy(scoped(db, Dataset, body.dataset_id, p.org_id).snapshot)
        else:
            planning(p)
            base = scoped(
                db,
                __import__("app.database.models", fromlist=["PlanVersion"]).PlanVersion,
                body.base_plan_version_id,
                p.org_id,
            )
            if active(db, p.org_id, base.plan_date) != base:
                raise DomainError(409, "VERSION_CONFLICT", "Temel plan aktif değil.")
            scoped(
                db,
                __import__("app.database.models", fromlist=["Event"]).Event,
                body.trigger_event_id,
                p.org_id,
            )
            source = runs.snapshot(db, p, base.plan_date, base, "REPLAN")
        experiment = Experiment(
            org_id=p.org_id,
            name=body.name,
            trigger_event_id=str(body.trigger_event_id) if body.trigger_event_id else None,
            base_plan_version_id=str(body.base_plan_version_id) if body.base_plan_version_id else None,
            dataset_id=str(body.dataset_id) if body.dataset_id else None,
            solver_modes=[str(s) for s in body.solver_modes],
            created_by=p.user.id,
            config={"change_budget": body.change_budget},
        )
        db.add(experiment)
        db.flush()
        ordering = [
            SolverMode.EXACT,
            SolverMode.QAOA,
            SolverMode.SIMULATED_ANNEALING,
            SolverMode.RANDOM_SAMPLING,
        ]
        for mode in ordering:
            if mode not in body.solver_modes:
                continue
            for seed in [11] if mode == SolverMode.EXACT else sorted(set(body.seeds)):
                configs = body.quantum_configs if mode == SolverMode.QAOA else [None]
                for config in configs:
                    if config:
                        config = config.model_copy(update={"seed": seed})
                        runs.validate_quantum(config, settings)
                    row = OptimizationRun(
                        org_id=p.org_id,
                        kind=RunKind.REPLAN,
                        solver_mode=mode,
                        status=RunStatus.QUEUED,
                        experiment_id=experiment.id,
                        dataset_id=experiment.dataset_id,
                        base_plan_version_id=experiment.base_plan_version_id,
                        trigger_event_id=experiment.trigger_event_id,
                        change_budget=body.change_budget,
                        quantum_config=config.model_dump(mode="json") if config else None,
                        created_by=p.user.id,
                        base_revision=org.revision,
                        snapshot=source,
                        snapshot_hash=canonical_hash(source),
                        config={
                            "date": source["plan_date"],
                            "purpose": "experiment",
                            "seconds": 60,
                            "max_qubits": settings.max_qubits,
                            "max_shots": settings.max_total_shots,
                            "seed": seed,
                        },
                    )
                    db.add(row)
                    db.flush()
                    db.add(
                        RunEvent(
                            org_id=p.org_id,
                            run_id=row.id,
                            status=RunStatus.QUEUED,
                            message="Karşılaştırma çalıştırması kuyruğa alındı.",
                        )
                    )
        return experiment_out(db, experiment)

    return idempotency.execute(db, p, request, response, body.model_dump(mode="json"), operation, 202, False)


@router.get("/experiments", response_model=Page[ExperimentOut], response_model_exclude_unset=True)
def experiments(
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    research(p)
    conditions = [Experiment.org_id == p.org_id]
    if p.role == Role.RESEARCHER and not p.membership.publish_permission:
        conditions.append(Experiment.dataset_id.is_not(None))
    return paginate(db, Experiment, conditions, lambda r: experiment_out(db, r, False), page, page_size, sort)


@router.get("/experiments/{identity}", response_model=ExperimentOut, response_model_exclude_unset=True)
def experiment(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    research(p)
    row = scoped(db, Experiment, identity, p.org_id)
    if p.role == Role.RESEARCHER and not row.dataset_id and not p.membership.publish_permission:
        raise DomainError(403, "FORBIDDEN", "Deneye erişiminiz yok.")
    return experiment_out(db, row)
