from app.schemas.responses import Page, UserOut
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import User, Membership, Vehicle
from app.database.base import uid
from app.auth.dependencies import Principal, get_principal, authorize
from app.auth.security import password_hash
from app.domain.enums import Role
from app.domain.errors import DomainError
from app.schemas.requests import UserCreate, UserPatch, UserInvitation
from app.services.auth import user_canonical, issue_token, revoke_sessions
from app.services.common import org_lock, scoped, audit, bump
from typing import Literal
from app.database.models import RegistrationRequest
from app.schemas.requests import RegistrationApproval, RegistrationRejection
from app.schemas.responses import RegistrationRequestOut
from app.services import registrations
from app.api.pagination import paginate

router = APIRouter(tags=["Users"])


@router.get("/registration-requests", response_model=Page[RegistrationRequestOut])
def registration_requests(
    status: Literal["pending", "approved", "rejected"] = "pending",
    page: int = 1,
    page_size: int = 50,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    return paginate(
        db,
        RegistrationRequest,
        [
            RegistrationRequest.org_id == p.org_id,
            RegistrationRequest.status == status,
            RegistrationRequest.user_id.in_(select(User.id).where(User.email_verified.is_(True))),
        ],
        lambda row: registrations.output(db, row),
        page,
        page_size,
        "-created_at",
        {"created_at"},
    )


@router.post("/registration-requests/{identity}/approve", response_model=RegistrationRequestOut)
def approve_registration(
    identity: str,
    body: RegistrationApproval,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    row = registrations.approve(db, p, identity, body)
    db.commit()
    return registrations.output(db, row)


@router.post("/registration-requests/{identity}/reject", response_model=RegistrationRequestOut)
def reject_registration(
    identity: str,
    body: RegistrationRejection,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    row = registrations.reject(db, p, identity, body)
    db.commit()
    return registrations.output(db, row)


@router.get("/users", response_model=Page[UserOut], response_model_exclude_unset=True)
def users(
    role: Role | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    if (
        not 1 <= page_size <= 200
        or page < 1
        or sort not in {"created_at", "-created_at", "username", "-username"}
    ):
        raise DomainError(422, "VALIDATION_ERROR", "Sayfalama veya sıralama geçersiz.")
    query = (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.org_id == p.org_id)
    )
    if role:
        query = query.where(Membership.role == role)
    if is_active is not None:
        query = query.where(Membership.status == ("active" if is_active else "disabled"))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    col = User.username if sort.lstrip("-") == "username" else User.created_at
    rows = db.execute(
        query.order_by(col.desc() if sort.startswith("-") else col)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [user_canonical(db, u, m) for u, m in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/users", status_code=201, response_model=UserOut, response_model_exclude_unset=True)
def create_user(body: UserCreate, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    authorize(p, Role.ADMIN)
    org_lock(db, p.org_id)
    if db.scalar(
        select(User.id).where(
            (User.username == body.username)
            | (User.email == str(body.email).lower() if body.email else False)
        )
    ):
        raise DomainError(409, "USERNAME_TAKEN", "Kullanıcı adı veya e-posta zaten kayıtlı.")
    user = User(
        username=body.username,
        email=str(body.email).lower() if body.email else None,
        full_name=body.full_name,
        password_hash=password_hash(body.password),
        role=body.role,
        is_active=body.is_active,
        email_verified=True,
    )
    db.add(user)
    db.flush()
    member = Membership(
        user_id=user.id,
        org_id=p.org_id,
        role=body.role,
        status="active" if body.is_active else "disabled",
    )
    db.add(member)
    audit(db, p, "USER_CREATED", "users", user.id)
    db.commit()
    return user_canonical(db, user, member)


@router.post("/users/invitations", status_code=201, response_model=UserOut, response_model_exclude_unset=True)
def invite(
    body: UserInvitation,
    request: Request,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    org_lock(db, p.org_id)
    if body.orgId and body.orgId != p.org_id:
        raise DomainError(403, "FORBIDDEN", "İşletme kapsamı geçersiz.")
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if user and db.scalar(
        select(Membership.id).where(Membership.org_id == p.org_id, Membership.user_id == user.id)
    ):
        raise DomainError(409, "EMAIL_TAKEN", "Bu hesap zaten işletmeye kayıtlı.")
    if not user:
        user = User(
            username="user-" + uid().replace("-", "")[:24],
            email=str(body.email).lower(),
            full_name=body.name,
            password_hash=None,
            role=Role(body.role.upper()),
            is_active=False,
            email_verified=False,
        )
        db.add(user)
        db.flush()
    member = Membership(
        user_id=user.id,
        org_id=p.org_id,
        role=Role(body.role.upper()),
        status="disabled" if body.status == "disabled" else "invited",
    )
    db.add(member)
    db.flush()
    if member.role == Role.DRIVER and body.vehicleId:
        vehicle = scoped(db, Vehicle, body.vehicleId, p.org_id)
        if vehicle.deleted_at:
            raise DomainError(404, "NOT_FOUND", "Araç bulunamadı.")
        if vehicle.driver_user_id:
            raise DomainError(409, "VEHICLE_ASSIGNED", "Araç başka bir sürücüye atanmış.")
        vehicle.driver_user_id = user.id
    if member.status != "disabled":
        issue_token(db, user, "invite", request.app.state.settings, p.org_id)
    audit(db, p, "USER_INVITED", "users", user.id)
    db.commit()
    return user_canonical(db, user, member)


@router.patch("/users/{identity}", response_model=UserOut, response_model_exclude_unset=True)
def patch_user(
    identity: str, body: UserPatch, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    authorize(p, Role.ADMIN)
    org_lock(db, p.org_id)
    from uuid import UUID

    try:
        identity = str(UUID(identity))
    except ValueError:
        raise DomainError(404, "NOT_FOUND", "Kullanıcı bulunamadı.") from None
    member = db.scalar(
        select(Membership)
        .where(Membership.user_id == identity, Membership.org_id == p.org_id)
        .with_for_update()
    )
    if not member:
        raise DomainError(404, "NOT_FOUND", "Kullanıcı bulunamadı.")
    if body.orgId and body.orgId != p.org_id:
        raise DomainError(403, "FORBIDDEN", "İşletme kapsamı geçersiz.")
    old_role = member.role
    user = db.get(User, member.user_id)
    role = Role(str(body.role).upper()) if body.role else member.role
    status = body.status or (
        ("active" if body.is_active else "disabled") if body.is_active is not None else member.status
    )
    if member.role == Role.ADMIN and member.status == "active" and (role != Role.ADMIN or status != "active"):
        if not db.scalar(
            select(Membership.id).where(
                Membership.org_id == p.org_id,
                Membership.role == Role.ADMIN,
                Membership.status == "active",
                Membership.id != member.id,
            )
        ):
            raise DomainError(409, "LAST_ADMIN", "Son aktif yönetici kapatılamaz veya rolü değiştirilemez.")
    if body.email and str(body.email).lower() != user.email:
        raise DomainError(
            422,
            "EMAIL_CHANGE_NOT_SUPPORTED",
            "E-posta değişikliği için yeniden doğrulama gerekir; mevcut adresi koruyun.",
        )
    if status == "active" and (not user.password_hash or (user.email and not user.email_verified)):
        raise DomainError(
            409,
            "VERIFICATION_REQUIRED",
            "Kullanıcı önce e-posta doğrulamasını ve davet kabulünü tamamlamalı.",
        )
    vehicle = db.scalar(select(Vehicle).where(Vehicle.org_id == p.org_id, Vehicle.driver_user_id == user.id))
    if role != Role.DRIVER and vehicle:
        vehicle.driver_user_id = None
    if role == Role.DRIVER and "vehicleId" in body.model_fields_set:
        if not body.vehicleId:
            raise DomainError(422, "VEHICLE_REQUIRED", "Sürücü için araç seçin.")
        target = scoped(db, Vehicle, body.vehicleId, p.org_id)
        if target.deleted_at:
            raise DomainError(404, "NOT_FOUND", "Araç bulunamadı.")
        if target.driver_user_id and target.driver_user_id != user.id:
            raise DomainError(409, "VEHICLE_ASSIGNED", "Araç başka bir sürücüye atanmış.")
        if vehicle and vehicle.id != target.id:
            vehicle.driver_user_id = None
            db.flush()
        target.driver_user_id = user.id
    member.role = role
    member.status = status
    if status == "active":
        user.is_active = True
    if body.full_name or body.name:
        user.full_name = body.full_name or body.name
    if body.password:
        user.password_hash = password_hash(body.password)
        revoke_sessions(db, user.id)
    if status != "active" or role != old_role:
        revoke_sessions(db, user.id)
    bump(db, p.org_id)
    audit(db, p, "USER_UPDATED", "users", user.id)
    db.commit()
    return user_canonical(db, user, member)
