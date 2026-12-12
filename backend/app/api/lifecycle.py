"""User-requested deletion preserves immutable planning/research references."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, planning
from app.database.session import get_db
from app.database.base import utcnow
from app.database.models import Order, Vehicle, Route, PlanVersion, OptimizationRun
from app.domain.enums import OrderStatus, PlanStatus, TERMINAL
from app.domain.errors import DomainError
from app.schemas.requests import CanonicalEvent
from app.schemas.responses import MessageOut
from app.services.common import org_lock, scoped, audit, bump, today
from app.services.events import record

router = APIRouter(tags=["Deletion"])


@router.delete("/orders/{identity}", response_model=MessageOut)
def delete_order(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    planning(p)
    org_lock(db, p.org_id)
    order = scoped(db, Order, identity, p.org_id, True)
    if order.status != OrderStatus.CANCELLED:
        record(
            db, p, CanonicalEvent(type="CANCEL_ORDER", payload={"order_id": order.id}, occurred_at=utcnow())
        )
    audit(db, p, "ORDER_DELETED", "orders", order.id)
    db.commit()
    return {"status": "deleted"}


@router.delete("/vehicles/{identity}", response_model=MessageOut)
def delete_vehicle(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    planning(p)
    org_lock(db, p.org_id)
    vehicle = scoped(db, Vehicle, identity, p.org_id, True)
    if vehicle.deleted_at:
        return {"status": "deleted"}
    assigned = db.scalar(
        select(Route.id)
        .join(PlanVersion, Route.plan_version_id == PlanVersion.id)
        .where(
            Route.org_id == p.org_id,
            Route.vehicle_id == vehicle.id,
            PlanVersion.status == PlanStatus.PUBLISHED,
            PlanVersion.plan_date >= today(),
        )
        .limit(1)
    )
    loaded = db.scalar(
        select(Order.id)
        .where(
            Order.org_id == p.org_id,
            Order.loaded_vehicle_id == vehicle.id,
            Order.status == OrderStatus.LOADED,
        )
        .limit(1)
    )
    if assigned or loaded:
        raise DomainError(
            409,
            "VEHICLE_IN_USE",
            "Aktif planı veya üzerinde teslim edilmemiş paket olan araç silinemez. Önce bu aracı içermeyen bir plan yayımlayın.",
        )
    drafts = (
        db.scalars(
            select(PlanVersion)
            .join(Route, Route.plan_version_id == PlanVersion.id)
            .where(
                PlanVersion.org_id == p.org_id,
                PlanVersion.status == PlanStatus.DRAFT,
                Route.org_id == p.org_id,
                Route.vehicle_id == vehicle.id,
            )
        )
        .unique()
        .all()
    )
    for draft in drafts:
        draft.status = PlanStatus.REJECTED
        audit(db, p, "DRAFT_REJECTED_VEHICLE_DELETED", "plan_versions", draft.id)
    vehicle.deleted_at = utcnow()
    vehicle.is_active = False
    vehicle.driver_user_id = None
    bump(db, p.org_id)
    audit(db, p, "VEHICLE_DELETED", "vehicles", vehicle.id)
    db.commit()
    return {"status": "deleted"}


@router.delete("/runs/{identity}", response_model=MessageOut)
def delete_run(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    planning(p)
    org_lock(db, p.org_id)
    run = scoped(db, OptimizationRun, identity, p.org_id, True)
    if run.status not in TERMINAL:
        raise DomainError(
            409, "RUN_STILL_ACTIVE", "Devam eden işi silmeden önce iptal edin ve sonlanmasını bekleyin."
        )
    run.hidden_at = utcnow()
    audit(db, p, "RUN_DELETED", "optimization_runs", run.id)
    db.commit()
    return {"status": "deleted"}
