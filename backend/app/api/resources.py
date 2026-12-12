from app.schemas.responses import DepotOut, SettingsOut, MessageOut, VehicleStateOut, Page, VehicleOut
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import (
    Depot,
    Vehicle,
    VehicleState,
    SystemSettings,
    Membership,
    Route,
    PlanVersion,
)
from app.auth.dependencies import Principal, get_principal, authorize, planning
from app.domain.enums import Role, PlanStatus
from app.domain.errors import DomainError
from app.schemas.requests import (
    DepotInput,
    CanonicalSettings,
    FrontendSettings,
    CanonicalVehicle,
    FrontendVehicle,
    VehiclePatch,
)
from app.services.common import point, org_lock, bump, audit, scoped, today
from app.services.serialization import depot_out, vehicle_out, settings_out, location
from .pagination import paginate

router = APIRouter(tags=["Depot settings fleet"])


@router.get("/depot", response_model=DepotOut, response_model_exclude_unset=True)
def get_depot(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    authorize(p, Role.ADMIN, Role.DRIVER)
    depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
    if not depot:
        raise DomainError(404, "NOT_FOUND", "Önce depo bilgilerini kaydedin.")
    return depot_out(depot)


@router.put("/depot", response_model=DepotOut, response_model_exclude_unset=True)
def put_depot(body: DepotInput, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    authorize(p, Role.ADMIN)
    org_lock(db, p.org_id)
    depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
    if not depot:
        depot = Depot(org_id=p.org_id)
        db.add(depot)
    for key, value in body.model_dump(exclude={"location"}).items():
        setattr(depot, key, value)
    depot.location = point(body.location.lat, body.location.lng)
    bump(db, p.org_id)
    audit(db, p, "DEPOT_UPDATED")
    db.commit()
    db.refresh(depot)
    return depot_out(depot)


@router.get("/settings", response_model=SettingsOut, response_model_exclude_unset=True)
def get_settings(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not settings:
        raise DomainError(404, "NOT_FOUND", "Sistem ayarları bulunamadı.")
    return settings_out(settings)


@router.put("/settings", response_model=SettingsOut, response_model_exclude_unset=True)
def put_settings(
    body: CanonicalSettings,
    request: Request,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    if body.osrm_base_url.rstrip("/") not in {
        url.rstrip("/") for url in request.app.state.settings.allowed_osrm_urls
    }:
        raise DomainError(422, "OSRM_URL_NOT_ALLOWED", "OSRM adresini önce sunucu izin listesine ekleyin.")
    org_lock(db, p.org_id)
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not settings:
        settings = SystemSettings(org_id=p.org_id)
        db.add(settings)
    for key, value in body.model_dump().items():
        setattr(settings, key, value)
    settings.updated_by = p.user.id
    bump(db, p.org_id)
    audit(db, p, "SETTINGS_UPDATED")
    db.commit()
    return settings_out(settings)


@router.patch("/settings", response_model=MessageOut, response_model_exclude_unset=True)
def frontend_settings(
    body: FrontendSettings, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    authorize(p, Role.ADMIN)
    org = org_lock(db, p.org_id)
    org.name = body.organization.strip()
    depot = db.scalar(select(Depot).where(Depot.org_id == p.org_id))
    if not depot:
        depot = Depot(org_id=p.org_id)
        db.add(depot)
    depot.name = body.depotName.strip()
    depot.address_text = body.depotAddress.strip()
    depot.location = point(body.depotLat, body.depotLng)
    settings = db.scalar(select(SystemSettings).where(SystemSettings.org_id == p.org_id))
    if not settings:
        settings = SystemSettings(org_id=p.org_id)
        db.add(settings)
    settings.default_change_budget = body.defaultBudget
    settings.default_mode = body.defaultMode
    settings.notifications = body.notifications
    settings.updated_by = p.user.id
    bump(db, p.org_id)
    audit(db, p, "SETTINGS_UPDATED")
    db.commit()
    return {"status": "saved"}


@router.get("/vehicles/states", response_model=list[VehicleStateOut], response_model_exclude_unset=True)
def vehicle_states(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    planning(p)
    states = db.scalars(
        select(VehicleState)
        .where(VehicleState.org_id == p.org_id)
        .distinct(VehicleState.vehicle_id)
        .order_by(VehicleState.vehicle_id, VehicleState.recorded_at.desc())
    ).all()
    return [
        {
            "id": s.id,
            "vehicle_id": s.vehicle_id,
            "recorded_at": s.recorded_at,
            "location": location(s),
            "status": s.status,
            "delay_s": s.delay_s,
            "current_route_id": s.current_route_id,
            "next_stop_sequence": s.next_stop_sequence,
        }
        for s in states
    ]


@router.get("/vehicles", response_model=Page[VehicleOut], response_model_exclude_unset=True)
def vehicles(
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    conditions = [Vehicle.org_id == p.org_id, Vehicle.deleted_at.is_(None)]
    if is_active is not None:
        conditions.append(Vehicle.is_active == is_active)
    return paginate(
        db, Vehicle, conditions, vehicle_out, page, page_size, sort, {"id", "created_at", "code", "name"}
    )


def save_vehicle(db, p, body, vehicle=None):
    org_lock(db, p.org_id)
    if vehicle:
        db.refresh(vehicle)
        if vehicle.deleted_at:
            raise DomainError(404, "NOT_FOUND", "Araç bulunamadı.")
    if isinstance(body, FrontendVehicle):
        values = {
            "code": body.plate.strip(),
            "name": body.name.strip(),
            "driver_name": body.driver.strip(),
            "capacity_weight_g": round(body.capacityKg * 1000),
            "capacity_volume_cm3": round(body.capacityM3 * 1000000),
            "shift_start": body.shiftStart,
            "shift_end": body.shiftEnd,
            "is_active": body.available,
            "color": body.color,
        }
    else:
        values = body.model_dump(exclude_unset=True)
    if values.get("driver_user_id"):
        values["driver_user_id"] = str(values["driver_user_id"])
        member = db.scalar(
            select(Membership).where(
                Membership.org_id == p.org_id,
                Membership.user_id == values["driver_user_id"],
                Membership.role == Role.DRIVER,
                Membership.status == "active",
            )
        )
        if not member:
            raise DomainError(422, "DRIVER_REQUIRED", "Etkin ve işletmeye bağlı bir sürücü seçin.")
    if vehicle and values.get("is_active") is False:
        if db.scalar(
            select(Route.id)
            .join(
                PlanVersion, (PlanVersion.id == Route.plan_version_id) & (PlanVersion.org_id == Route.org_id)
            )
            .where(
                Route.org_id == p.org_id,
                Route.vehicle_id == vehicle.id,
                PlanVersion.status == PlanStatus.PUBLISHED,
                PlanVersion.plan_date == today(),
            )
        ):
            raise DomainError(409, "VEHICLE_HAS_ROUTE", "Aktif rotası olan araç kapatılamaz.")
    if not vehicle:
        vehicle = Vehicle(org_id=p.org_id)
        db.add(vehicle)
    start = values.get("shift_start", vehicle.shift_start)
    end = values.get("shift_end", vehicle.shift_end)
    if start and end and start >= end:
        raise DomainError(422, "VALIDATION_ERROR", "Vardiya başlangıcı bitişten önce olmalı.")
    for key, value in values.items():
        setattr(vehicle, key, value)
    bump(db, p.org_id)
    db.flush()
    audit(db, p, "VEHICLE_UPDATED", "vehicles", vehicle.id)
    db.commit()
    return vehicle_out(vehicle)


@router.post("/vehicles", status_code=201, response_model=VehicleOut, response_model_exclude_unset=True)
def create_vehicle(
    body: CanonicalVehicle | FrontendVehicle,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    return save_vehicle(db, p, body)


@router.patch("/vehicles/{identity}", response_model=VehicleOut, response_model_exclude_unset=True)
def patch_vehicle(
    identity: str,
    body: VehiclePatch | FrontendVehicle,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    return save_vehicle(db, p, body, scoped(db, Vehicle, identity, p.org_id))
