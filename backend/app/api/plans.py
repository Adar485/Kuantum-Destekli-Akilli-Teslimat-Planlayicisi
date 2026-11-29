from app.schemas.responses import PlanOut, Page
from datetime import date
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, planning, publishing
from app.database.session import get_db
from app.database.models import PlanVersion
from app.domain.enums import PlanStatus
from app.domain.errors import DomainError
from app.schemas.requests import Publish, Reject, MoveStop
from app.services import plans
from app.services.common import active, plan_lookup
from app.services.serialization import plan_out
from .pagination import paginate

router = APIRouter(tags=["Plans"])


@router.get("/plans/active", response_model=PlanOut, response_model_exclude_unset=True)
def active_plan(
    plan_date: date | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    publishing(p)
    plan = active(db, p.org_id, plan_date)
    if not plan:
        raise DomainError(404, "NO_ACTIVE_PLAN", "Yayımlanmış plan bulunamadı.")
    return plan_out(db, plan)


@router.get("/plan-versions", response_model=Page[PlanOut], response_model_exclude_unset=True)
def plan_versions(
    status: PlanStatus | None = None,
    plan_date: date | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    publishing(p)
    conditions = [PlanVersion.org_id == p.org_id]
    if status:
        conditions.append(PlanVersion.status == status)
    if plan_date:
        conditions.append(PlanVersion.plan_date == plan_date)
    return paginate(
        db,
        PlanVersion,
        conditions,
        lambda row: plan_out(db, row, False),
        page,
        page_size,
        sort,
        {"created_at", "version_no", "plan_date", "status"},
    )


@router.get("/plan-versions/{identity}", response_model=PlanOut, response_model_exclude_unset=True)
def plan_version(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    publishing(p)
    return plan_out(db, plan_lookup(db, identity, p.org_id))


@router.post("/plan-versions/{identity}/publish", response_model=PlanOut, response_model_exclude_unset=True)
def publish(
    identity: str,
    body: Publish,
    if_match: str | None = Header(default=None),
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    publishing(p)
    return plan_out(db, plans.publish(db, p, identity, body, if_match))


@router.post("/plan-versions/{identity}/reject", response_model=PlanOut, response_model_exclude_unset=True)
def reject(
    identity: str,
    body: Reject = Reject(),
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    return plan_out(db, plans.reject(db, p, identity, body.reason))


@router.patch(
    "/plan-versions/{identity}/route-stops", response_model=PlanOut, response_model_exclude_unset=True
)
def reorder(
    identity: str,
    body: MoveStop,
    if_match: str | None = Header(default=None),
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    return plan_out(db, plans.move_stop(db, p, identity, body, if_match))
