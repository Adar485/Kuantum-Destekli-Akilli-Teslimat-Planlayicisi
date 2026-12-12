"""Organization-scoped signup requests; verification never activates membership."""

from sqlalchemy import select, update
from app.database.models import (
    Organization,
    User,
    Membership,
    RegistrationRequest,
    Vehicle,
    ActionToken,
    AuthSession,
)
from app.database.base import uid, utcnow
from app.domain.enums import Role
from app.domain.errors import DomainError
from app.auth.security import password_hash, verify_password
from app.services.auth import issue_token
from app.services.common import org_lock, scoped, audit, bump


def organizations(db):
    return db.scalars(
        select(Organization)
        .join(Membership, Membership.org_id == Organization.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.role == Role.ADMIN, Membership.status == "active", User.is_active.is_(True))
        .distinct()
        .order_by(Organization.name, Organization.id)
    ).all()


def register(db, body, settings):
    available = organizations(db)
    org = (
        next((o for o in available if o.id == str(body.org_id)), None)
        if body.org_id
        else (available[0] if len(available) == 1 else None)
    )
    if not org:
        raise DomainError(422, "ORGANIZATION_REQUIRED", "Başvuracağınız işletmeyi seçin.")
    # Serializes duplicate signup/invite/approval requests within the organization.
    org_lock(db, org.id)
    email = str(body.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user:
        # Never change another person's account or submit requests without ownership.
        if not verify_password(user.password_hash, body.password):
            return
        if db.scalar(select(Membership.id).where(Membership.org_id == org.id, Membership.user_id == user.id)):
            return
        if db.scalar(
            select(RegistrationRequest.id).where(
                RegistrationRequest.org_id == org.id, RegistrationRequest.user_id == user.id
            )
        ):
            return
    else:
        user = User(
            username="user-" + uid().replace("-", "")[:24],
            email=email,
            full_name=body.name.strip(),
            password_hash=password_hash(body.password),
            role=Role(body.requested_role.upper()),
            is_active=False,
            email_verified=False,
        )
        db.add(user)
        db.flush()
    db.add(
        RegistrationRequest(
            org_id=org.id,
            user_id=user.id,
            requested_role=Role(body.requested_role.upper()),
            status="pending" if user.email_verified else "pending_email",
        )
    )
    if not user.email_verified:
        issue_token(db, user, "verify", settings, org.id)


def verified(db, user):
    db.execute(
        update(RegistrationRequest)
        .where(RegistrationRequest.user_id == user.id, RegistrationRequest.status == "pending_email")
        .values(status="pending")
    )


def output(db, row):
    user = db.get(User, row.user_id)
    return {
        "id": row.id,
        "org_id": row.org_id,
        "user_id": row.user_id,
        "full_name": user.full_name,
        "email": user.email,
        "requested_role": row.requested_role,
        "status": row.status,
        "resolved_role": row.resolved_role,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
        "reviewed_by": row.reviewed_by,
        "rejection_reason": row.rejection_reason,
    }


def pending(db, p, identity):
    org_lock(db, p.org_id)
    row = scoped(db, RegistrationRequest, identity, p.org_id)
    db.refresh(row, with_for_update=True)
    if row.status != "pending":
        raise DomainError(409, "REQUEST_NOT_PENDING", "Başvuru yönetici kararı beklemiyor.")
    user = db.scalar(select(User).where(User.id == row.user_id).with_for_update())
    if not user.email_verified:
        raise DomainError(409, "REQUEST_NOT_PENDING", "Başvuru onay beklemiyor veya e-posta doğrulanmamış.")
    member = db.scalar(
        select(Membership)
        .where(Membership.org_id == p.org_id, Membership.user_id == user.id)
        .with_for_update()
    )
    if member and member.status == "active":
        raise DomainError(409, "ALREADY_MEMBER", "Kullanıcı zaten işletmenin etkin üyesi.")
    return row, user, member


def invalidate_invites(db, user_id, org_id):
    db.execute(
        update(ActionToken)
        .where(
            ActionToken.user_id == user_id,
            ActionToken.org_id == org_id,
            ActionToken.purpose == "invite",
            ActionToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.org_id == org_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def approve(db, p, identity, body):
    row, user, member = pending(db, p, identity)
    if not user.password_hash:
        raise DomainError(409, "PASSWORD_REQUIRED", "Başvuru sahibinin kayıt şifresi bulunmuyor.")
    role = Role(str(body.role).upper()) if body.role else row.requested_role
    if body.vehicle_id and role != Role.DRIVER:
        raise DomainError(422, "VEHICLE_NOT_ALLOWED", "Araç yalnız sürücü hesabına atanabilir.")
    vehicle = scoped(db, Vehicle, str(body.vehicle_id), p.org_id) if body.vehicle_id else None
    if vehicle and vehicle.deleted_at:
        raise DomainError(404, "NOT_FOUND", "Araç bulunamadı.")
    if vehicle and vehicle.driver_user_id not in {None, user.id}:
        raise DomainError(409, "VEHICLE_ASSIGNED", "Araç başka bir sürücüye atanmış.")
    previous = db.scalar(select(Vehicle).where(Vehicle.org_id == p.org_id, Vehicle.driver_user_id == user.id))
    if previous and (role != Role.DRIVER or (vehicle and previous.id != vehicle.id)):
        previous.driver_user_id = None
        db.flush()
    if member:
        member.role = role
        member.status = "active"
    else:
        member = Membership(org_id=p.org_id, user_id=user.id, role=role, status="active")
        db.add(member)
    user.is_active = True
    user.role = role
    db.flush()  # The vehicle guard requires the DRIVER membership to exist first.
    if vehicle:
        vehicle.driver_user_id = user.id
    row.status, row.resolved_role = "approved", role.value
    row.reviewed_by, row.reviewed_at = p.user.id, utcnow()
    invalidate_invites(db, user.id, p.org_id)
    bump(db, p.org_id)
    audit(db, p, "REGISTRATION_APPROVED", "registration_requests", row.id, {"role": role.value})
    return row


def reject(db, p, identity, body):
    row, user, member = pending(db, p, identity)
    if member:
        member.status = "disabled"
    row.status = "rejected"
    row.rejection_reason = body.reason.strip() or None if body.reason else None
    row.reviewed_by, row.reviewed_at = p.user.id, utcnow()
    invalidate_invites(db, user.id, p.org_id)
    # Reject only this organization's request; do not disable another organization's user.
    if not db.scalar(
        select(Membership.id).where(Membership.user_id == user.id, Membership.status == "active")
    ):
        user.is_active = False
    bump(db, p.org_id)
    audit(db, p, "REGISTRATION_REJECTED", "registration_requests", row.id, {"reason": row.rejection_reason})
    return row
