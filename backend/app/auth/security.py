import hashlib
import hmac
import secrets
from datetime import timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from itsdangerous import URLSafeTimedSerializer, BadSignature
from app.database.base import utcnow

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(value: str) -> str:
    return hasher.hash(value)


def verify_password(encoded: str | None, value: str) -> bool:
    try:
        return hasher.verify(encoded or DUMMY_HASH, value) and encoded is not None
    except (VerificationError, InvalidHashError):
        return False


def csrf(settings) -> str:
    return URLSafeTimedSerializer(settings.app_secret.get_secret_value(), salt="csrf").dumps(
        secrets.token_urlsafe(32)
    )


def valid_csrf(token: str, settings) -> bool:
    try:
        URLSafeTimedSerializer(settings.app_secret.get_secret_value(), salt="csrf").loads(
            token
        )
        return True
    except BadSignature:
        return False


def session_jwt(user_id, session_id, role, expires, settings, guest=False):
    return jwt.encode(
        {
            "sub": user_id,
            "jti": session_id,
            "role": str(role),
            "iat": utcnow(),
            **({"exp": expires} if expires is not None else {}),
            **({"guest": True} if guest else {}),
            "iss": "quantum-delivery",
            "aud": "quantum-delivery",
        },
        settings.app_secret.get_secret_value(),
        algorithm="HS256",
    )


def token_value(record, settings) -> str:
    payload = record.id + ":" + record.purpose + ":" + record.expires_at.astimezone(timezone.utc).isoformat()
    signature = hmac.new(
        settings.app_secret.get_secret_value().encode(), payload.encode(), hashlib.sha256
    ).hexdigest()
    return record.id + "." + signature


def token_expiry(purpose: str):
    return utcnow() + timedelta(minutes=30 if purpose == "reset" else 24 * 60)
