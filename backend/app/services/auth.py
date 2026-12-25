from datetime import timedelta
from sqlalchemy import select, func, update
from app.database.models import (
    User,
    Membership,
    AuthSession,
    ActionToken,
    MailOutbox,
    LoginAttempt,
    Organization,
    Vehicle,
)
from app.database.base import uid, utcnow
from app.auth.security import (
    digest,
    verify_password,
    csrf,
    session_jwt,
    token_value,
    token_expiry,
)
from app.domain.errors import DomainError
from .common import iso


def user_front(db, user, member):
    org = db.get(Organization, member.org_id)
    vehicle = db.scalar(
        select(Vehicle).where(Vehicle.org_id == member.org_id, Vehicle.driver_user_id == user.id)
    )
    result = {
        "id": user.id,
        "name": user.full_name,
        "email": user.email or "",
        "role": member.role.value.lower(),
        "status": member.status,
        "orgId": member.org_id,
        "orgName": org.name,
    }
    if vehicle:
        result["vehicleId"] = vehicle.id
    return result


def user_canonical(db, user, member):
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "email": user.email,
        "role": member.role.value,
        "is_active": user.is_active and member.status == "active",
        "created_at": iso(user.created_at),
        "last_login_at": iso(user.last_login_at),
        "org_id": member.org_id,
        "org_name": db.get(Organization, member.org_id).name,
        "status": member.status,
        "vehicle_id": db.scalar(
            select(Vehicle.id).where(Vehicle.org_id == member.org_id, Vehicle.driver_user_id == user.id)
        ),
    }


def issue_token(db, user, purpose, settings, org_id=None):
    token = ActionToken(
        id=uid(),
        user_id=user.id,
        org_id=org_id,
        purpose=purpose,
        expires_at=token_expiry(purpose),
        token_hash="",
    )
    token.token_hash = digest(token_value(token, settings))
    db.add(token)
    db.flush()
    db.add(MailOutbox(token_id=token.id))
    return token


def rate_limit(db, identity, limit=5):
    key = digest(identity)
    count = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.key_hash == key,
            LoginAttempt.succeeded.is_(False),
            LoginAttempt.created_at > utcnow() - timedelta(minutes=5),
        )
    )
    if count >= limit:
        raise DomainError(
            429, "TOO_MANY_LOGIN_ATTEMPTS", "Çok fazla deneme yapıldı. Beş dakika sonra yeniden deneyin."
        )
    return key


def login(db, body, settings, response):
    identity = (str(body.email) if body.email else body.username).strip().lower()
    key = rate_limit(db, "login:" + identity)
    user = db.scalar(
        select(User).where((User.email == identity) if body.email else (User.username == identity))
    )
    valid = verify_password(user.password_hash if user else None, body.password)
    member = (
        db.scalar(
            select(Membership)
            .where(Membership.user_id == user.id, Membership.status == "active")
            .order_by(Membership.created_at)
        )
        if user
        else None
    )
    allowed = valid and user and user.is_active and member
    db.add(LoginAttempt(key_hash=key, succeeded=bool(allowed)))
    db.commit()
    if not allowed:
        raise DomainError(
            401, "INVALID_CREDENTIALS", "E-posta veya şifre hatalı; hesap onayınızı da kontrol edin."
        )
    expiry = None
    session_id = uid()
    csrf_token = csrf(settings)
    raw = session_jwt(user.id, session_id, member.role, expiry, settings)
    session = AuthSession(
        id=session_id,
        user_id=user.id,
        org_id=member.org_id,
        token_hash=digest(raw),
        csrf_hash=digest(csrf_token),
        expires_at=expiry,
    )
    db.add(session)
    user.last_login_at = utcnow()
    db.commit()
    response.set_cookie(
        "qsdp_session",
        raw,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
    )
    response.set_cookie(
        "qsdp_csrf",
        csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    return user, member, session, csrf_token


def guest_view(front):
    """What a guest sees about the account it borrows: no personal details."""
    return {**front, "name": "Misafir", "email": "", "guest": True}


def guest_login(db, settings, response):
    """Read-only session on the configured guest account; write requests are refused per session."""
    email = (settings.guest_user_email or "").strip().lower()
    if not email:
        raise DomainError(404, "GUEST_LOGIN_DISABLED", "Misafir girişi bu kurulumda kapalı.")
    user = db.scalar(select(User).where(User.email == email))
    member = (
        db.scalar(
            select(Membership)
            .where(Membership.user_id == user.id, Membership.status == "active")
            .order_by(Membership.created_at)
        )
        if user
        else None
    )
    if not user or not user.is_active or not member:
        raise DomainError(503, "GUEST_LOGIN_UNAVAILABLE", "Misafir hesabı kullanılamıyor. Yöneticiye başvurun.")
    expiry = utcnow() + timedelta(hours=settings.guest_session_hours)
    session_id = uid()
    csrf_token = csrf(settings)
    raw = session_jwt(user.id, session_id, member.role, expiry, settings, guest=True)
    session = AuthSession(
        id=session_id,
        user_id=user.id,
        org_id=member.org_id,
        token_hash=digest(raw),
        csrf_hash=digest(csrf_token),
        expires_at=expiry,
    )
    db.add(session)
    db.commit()
    response.set_cookie(
        "qsdp_session", raw, httponly=True, secure=settings.cookie_secure, samesite="strict", path="/api"
    )
    response.set_cookie(
        "qsdp_csrf", csrf_token, httponly=False, secure=settings.cookie_secure, samesite="strict", path="/"
    )
    return user, member, session, csrf_token


def consume_token(db, raw, purposes, settings):
    identity = raw.split(".", 1)[0]
    try:
        from uuid import UUID

        identity = str(UUID(identity))
    except ValueError:
        raise DomainError(400, "INVALID_TOKEN", "Bağlantı geçersiz veya süresi dolmuş.") from None
    token = db.scalar(select(ActionToken).where(ActionToken.id == identity).with_for_update())
    if (
        not token
        or token.purpose not in purposes
        or token.used_at
        or token.expires_at <= utcnow()
        or token.token_hash != digest(raw)
    ):
        raise DomainError(400, "INVALID_TOKEN", "Bağlantı geçersiz veya süresi dolmuş.")
    return token


def revoke_sessions(db, user_id):
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
