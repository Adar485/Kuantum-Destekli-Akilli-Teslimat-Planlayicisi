from app.schemas.responses import CsrfOut, UserOut, SessionOut, MessageOut, FrontUser
from datetime import timedelta
import hmac
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.database.models import User, Membership, LoginAttempt, AuthSession, ActionToken
from app.database.base import utcnow
from app.domain.errors import DomainError
from app.schemas.requests import (
    Login,
    Registration,
    EmailRequest,
    ResetPassword,
    TokenRequest,
    ProfilePatch,
    ChangePassword,
)
from app.auth.dependencies import Principal, get_principal
from app.auth.security import csrf, valid_csrf, digest, password_hash, session_jwt, verify_password
from app.services import auth as service
from app.services import registrations
from app.schemas.responses import RegistrationOrganizationOut
from app.services.common import iso, audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def front(db, p):
    user = service.user_front(db, p.user, p.membership)
    return service.guest_view(user) if p.guest else user


def session_result(db, p, csrf_token):
    return {
        "user": front(db, p),
        "expiresAt": iso(p.session.expires_at),
        "csrfToken": csrf_token,
    }


def cookie(response, token, settings):
    response.set_cookie(
        "qsdp_csrf",
        token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


@router.get("/csrf", response_model=CsrfOut, response_model_exclude_unset=True)
def get_csrf(request: Request, response: Response):
    settings = request.app.state.settings
    value = request.cookies.get("qsdp_csrf", "")
    if not valid_csrf(value, settings):
        value = csrf(settings)
    cookie(response, value, settings)
    return {"csrfToken": value}


@router.post("/login", response_model=UserOut | SessionOut, response_model_exclude_unset=True)
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    user, member, session, token = service.login(db, body, request.app.state.settings, response)
    if body.username:
        return service.user_canonical(db, user, member)
    return {
        "user": service.user_front(db, user, member),
        "expiresAt": iso(session.expires_at),
        "csrfToken": token,
    }


@router.post("/guest", response_model=SessionOut, response_model_exclude_unset=True)
def guest_login(request: Request, response: Response, db: Session = Depends(get_db)):
    user, member, session, token = service.guest_login(db, request.app.state.settings, response)
    return {
        "user": service.guest_view(service.user_front(db, user, member)),
        "expiresAt": iso(session.expires_at),
        "csrfToken": token,
    }


@router.get("/me", response_model=UserOut, response_model_exclude_unset=True)
def me(p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    user = service.user_canonical(db, p.user, p.membership)
    return {**user, "full_name": "Misafir", "email": None} if p.guest else user


@router.get("/session", response_model=SessionOut, response_model_exclude_unset=True)
def session(
    request: Request, response: Response, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    value = request.cookies.get("qsdp_csrf", "")
    if not valid_csrf(value, request.app.state.settings) or not hmac.compare_digest(
        digest(value), p.session.csrf_hash
    ):
        value = csrf(request.app.state.settings)
        p.session.csrf_hash = digest(value)
        db.commit()
        cookie(response, value, request.app.state.settings)
    return session_result(db, p, value)


@router.post("/logout", status_code=204)
def logout(response: Response, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    p.session.revoked_at = utcnow()
    audit(db, p, "LOGOUT")
    db.commit()
    response.delete_cookie("qsdp_session", path="/api")
    response.delete_cookie("qsdp_csrf", path="/")


@router.post("/refresh", response_model=MessageOut, response_model_exclude_unset=True)
def refresh(
    request: Request, response: Response, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    settings = request.app.state.settings
    p.session.expires_at = None
    raw = session_jwt(p.user.id, p.session.id, p.role, p.session.expires_at, settings)
    p.session.token_hash = digest(raw)
    db.commit()
    response.set_cookie(
        "qsdp_session",
        raw,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/api",
    )
    cookie(response, request.cookies["qsdp_csrf"], settings)
    return {"status": "renewed"}


@router.patch("/profile", response_model=FrontUser, response_model_exclude_unset=True)
def profile(body: ProfilePatch, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    p.user.full_name = body.name.strip()
    audit(db, p, "PROFILE_UPDATED", "users", p.user.id)
    db.commit()
    return service.user_front(db, p.user, p.membership)


@router.get("/registration-organizations", response_model=list[RegistrationOrganizationOut])
def registration_organizations(db: Session = Depends(get_db)):
    return [{"id": org.id, "name": org.name} for org in registrations.organizations(db)]


@router.post("/register", status_code=202, response_model=MessageOut, response_model_exclude_unset=True)
def register(body: Registration, request: Request, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    key = service.rate_limit(db, "register:" + email, 5)
    db.add(LoginAttempt(key_hash=key, succeeded=False))
    registrations.register(db, body, request.app.state.settings)
    db.commit()
    return {
        "status": "pending_approval",
        "message": "Hesabınız oluşturuldu. Yönetici onayından sonra giriş yapabilirsiniz.",
    }


@router.post("/verify-email", response_model=MessageOut, response_model_exclude_unset=True)
def verify_email(body: TokenRequest, request: Request, db: Session = Depends(get_db)):
    token = service.consume_token(db, body.token, {"verify"}, request.app.state.settings)
    user = db.get(User, token.user_id)
    user.email_verified = True
    registrations.verified(db, user)
    token.used_at = utcnow()
    db.commit()
    return {
        "status": "verified",
        "message": "E-posta doğrulandı. Başvurunuz yöneticinin onayına sunuldu; onaylandıktan sonra kayıt şifrenizle giriş yapabilirsiniz.",
    }


@router.post(
    "/forgot-password", status_code=202, response_model=MessageOut, response_model_exclude_unset=True
)
def forgot(body: EmailRequest, request: Request, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    key = service.rate_limit(db, "forgot:" + email, 5)
    db.add(LoginAttempt(key_hash=key, succeeded=False))
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user:
        service.issue_token(db, user, "reset", request.app.state.settings)
    db.commit()
    return {
        "status": "accepted",
        "message": "Bu adresle etkin bir hesap varsa sıfırlama bağlantısı gönderilecektir.",
    }


@router.post("/reset-password", response_model=MessageOut, response_model_exclude_unset=True)
def reset_password(body: ResetPassword, request: Request, db: Session = Depends(get_db)):
    token = service.consume_token(db, body.token, {"reset", "invite"}, request.app.state.settings)
    user = db.get(User, token.user_id)
    if token.purpose == "invite":
        member = db.scalar(
            select(Membership)
            .where(Membership.user_id == user.id, Membership.org_id == token.org_id)
            .with_for_update()
        )
        if not member or member.status == "disabled":
            raise DomainError(403, "USER_INACTIVE", "Hesap daveti etkin değil.")
        member.status = "active"
        user.email_verified = True
        user.is_active = True
    elif not user.is_active:
        raise DomainError(403, "USER_INACTIVE", "Hesap etkin değil.")
    user.password_hash = password_hash(body.new_password)
    token.used_at = utcnow()
    service.revoke_sessions(db, user.id)
    db.commit()
    return {"status": "updated"}


@router.post("/change-password", response_model=MessageOut)
def change_password(
    body: ChangePassword, p: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    user = db.scalar(select(User).where(User.id == p.user.id).with_for_update())
    identity = digest("password-change:" + user.id)
    failures = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.key_hash == identity,
            LoginAttempt.succeeded.is_(False),
            LoginAttempt.created_at > utcnow() - timedelta(minutes=5),
        )
    )
    if failures >= 5:
        raise DomainError(
            429, "PASSWORD_CHANGE_RATE_LIMIT", "Çok fazla deneme yapıldı. 5 dakika sonra tekrar deneyin."
        )
    if not verify_password(user.password_hash, body.current_password):
        db.add(LoginAttempt(key_hash=identity, succeeded=False))
        db.commit()
        raise DomainError(400, "INVALID_CURRENT_PASSWORD", "Mevcut şifreniz doğru değil.")
    if body.current_password == body.new_password:
        raise DomainError(422, "PASSWORD_UNCHANGED", "Yeni şifreniz mevcut şifrenizden farklı olmalı.")
    user.password_hash = password_hash(body.new_password)
    db.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user.id, AuthSession.id != p.session.id, AuthSession.revoked_at.is_(None)
        )
        .values(revoked_at=utcnow())
    )
    db.execute(
        update(ActionToken)
        .where(ActionToken.user_id == user.id, ActionToken.used_at.is_(None))
        .values(used_at=utcnow())
    )
    audit(db, p, "PASSWORD_CHANGED", "users", user.id)
    db.commit()
    return {"status": "password_changed"}
