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
    guest: bool = False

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
            options={"require": ["sub", "jti", "iat"]},
        )
        session = db.get(AuthSession, payload["jti"])
        if (
            not session
            or session.user_id != payload["sub"]
            or session.revoked_at
            or (session.expires_at is not None and (session.expires_at <= utcnow() or "exp" not in payload))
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
        ):
            raise ValueError()
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not hmac.compare_digest(
            session.csrf_hash, digest(request.cookies.get("qsdp_csrf", ""))
        ):
            raise DomainError(403, "CSRF_FAILED", "Oturum doğrulaması başarısız. Yeniden giriş yapın.")
        guest = payload.get("guest") is True
        if guest and request.method not in {"GET", "HEAD", "OPTIONS"} and not request.url.path.endswith("/auth/logout"):
            raise DomainError(
                403, "GUEST_READ_ONLY", "Misafir olarak yalnızca görüntüleme yapabilirsiniz. Değişiklik için giriş yapın."
            )
        return Principal(user, member, session, guest)
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        raise DomainError(401, "UNAUTHENTICATED", "Giriş yapmanız gerekiyor.") from None


@dataclass(frozen=True)
class ReadIdentity:
    """Loaded scalars only: no ORM objects may reopen a DB connection during network I/O."""

    user_id: str
    org_id: str
    session_id: str
    role: Role


def get_read_identity(request: Request) -> ReadIdentity:
    # Open, authenticate and close inside one worker invocation. Returning an open
    # session through multiple sync dependencies can also starve the thread pool.
    with request.app.state.database.session_factory() as db:
        p = get_principal(request, db)
        return ReadIdentity(user_id=p.user.id, org_id=p.org_id, session_id=p.session.id, role=p.role)


def not_guest(principal: Principal):
    if principal.guest:
        raise DomainError(403, "GUEST_FORBIDDEN", "Misafir oturumunda bu bilgiler gösterilmez.")


def authorize(principal: Principal, *roles: Role):
    if principal.role not in roles:
        raise DomainError(403, "FORBIDDEN", "Bu işlem için yetkiniz yok.")


def planning(principal):
    authorize(principal, Role.ADMIN)


def publishing(principal):
    authorize(principal, Role.ADMIN)


def research(principal):
    authorize(principal, Role.ADMIN)
