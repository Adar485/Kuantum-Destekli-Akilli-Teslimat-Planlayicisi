from dataclasses import dataclass
from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
import jwt
import hmac
from app.database.session import get_db
from app.database.models import User, Membership, AuthSession
from app.database.base import utcnow
from app.domain.enums import Role
from app.domain.errors import DomainError
from .security import digest


@dataclass
class Principal:
    user: User
    membership: Membership
    session: AuthSession

    @property
    def org_id(self):
        return self.membership.org_id

    @property
    def role(self):
        return self.membership.role


def get_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    settings = request.app.state.settings
    raw = request.cookies.get("qsdp_session", "")
    try:
        payload = jwt.decode(
            raw,
            settings.app_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer="quantum-delivery",
            audience="quantum-delivery",
            options={"require": ["sub", "jti", "exp", "iat"]},
        )
        session = db.get(AuthSession, payload["jti"])
        if (
            not session
            or session.user_id != payload["sub"]
            or session.revoked_at
            or session.expires_at <= utcnow()
            or not hmac.compare_digest(session.token_hash, digest(raw))
        ):
            raise ValueError()
        user = db.get(User, session.user_id)
        member = db.scalar(
            select(Membership).where(
                Membership.org_id == session.org_id, Membership.user_id == session.user_id
            )
        )
        if (
            not user
            or not user.is_active
            or not member
            or member.status != "active"
            or (user.email and not user.email_verified)
        ):
            raise ValueError()
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not hmac.compare_digest(
            session.csrf_hash, digest(request.cookies.get("qsdp_csrf", ""))
        ):
            raise DomainError(403, "CSRF_FAILED", "Oturum doğrulaması başarısız. Yeniden giriş yapın.")
        return Principal(user, member, session)
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise DomainError(401, "UNAUTHENTICATED", "Giriş yapmanız gerekiyor.") from None


def authorize(principal: Principal, *roles: Role):
    if principal.role not in roles:
        raise DomainError(403, "FORBIDDEN", "Bu işlem için yetkiniz yok.")


def planning(principal):
    authorize(principal, Role.ADMIN, Role.PLANNER)


def publishing(principal):
    if principal.role not in {Role.ADMIN, Role.PLANNER} and not (
        principal.role == Role.RESEARCHER and principal.membership.publish_permission
    ):
        raise DomainError(403, "FORBIDDEN", "Plan yayımlama yetkiniz yok.")


def research(principal):
    authorize(principal, Role.ADMIN, Role.RESEARCHER)
