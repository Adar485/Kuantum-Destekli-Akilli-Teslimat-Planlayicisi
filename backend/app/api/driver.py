from app.schemas.responses import DriverRouteOut, StopOut, EventOut
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, authorize
from app.database.session import get_db
from app.database.models import Vehicle, RouteStop
from app.domain.enums import Role
from app.domain.errors import DomainError
from app.schemas.requests import Delivered, DriverDelay, CanonicalEvent
from app.services.common import active, scoped
from app.services.serialization import route_out, stop_out, event_out
from app.services import events
from app.database.base import utcnow

router = APIRouter(prefix="/driver", tags=["Driver"])


def assigned(db, p):
    authorize(p, Role.DRIVER)
    vehicle = db.scalar(
        select(Vehicle).where(Vehicle.org_id == p.org_id, Vehicle.driver_user_id == p.user.id)
    )
    if not vehicle:
        raise DomainError(404, "NO_ROUTE_TODAY", "Hesabınıza atanmış araç yok.")
    return vehicle


@router.get("/route", response_model=DriverRouteOut, response_model_exclude_unset=True)
def route(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    vehicle = assigned(db, p)
    plan = active(db, p.org_id)
    if not plan:
        raise DomainError(404, "NO_ROUTE_TODAY", "Bugün yayımlanmış rota yok.")
    routes = [route_out(db, r) for r in plan.routes if r.vehicle_id == vehicle.id]
    if not routes:
        raise DomainError(404, "NO_ROUTE_TODAY", "Bugün atanmış rota yok.")
    return {
        "vehicle_id": vehicle.id,
        "plan_version_id": plan.id,
        "version_no": plan.version_no,
        "plan_date": plan.plan_date,
        "routes": routes,
    }


@router.post("/stops/{identity}/delivered", response_model=StopOut, response_model_exclude_unset=True)
def delivered(
    identity: str,
    body: Delivered = Delivered(),
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    assigned(db, p)
    stop = scoped(db, RouteStop, identity, p.org_id)
    stop = events.deliver(db, p, stop, body.delivered_at)
    db.commit()
    return stop_out(db, stop)


@router.post("/delay", status_code=201, response_model=EventOut, response_model_exclude_unset=True)
def delay(body: DriverDelay, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    vehicle = assigned(db, p)
    event = events.record(
        db,
        p,
        CanonicalEvent(
            type="VEHICLE_DELAY",
            payload={
                "vehicle_id": vehicle.id,
                "delay_s": body.delay_s,
                "reason": body.reason,
                "location": body.location.model_dump() if body.location else None,
            },
            occurred_at=utcnow(),
        ),
        driver_scoped=True,
    )
    db.commit()
    return event_out(event)
