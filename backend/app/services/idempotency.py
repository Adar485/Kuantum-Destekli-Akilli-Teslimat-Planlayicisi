import hashlib
import json
from datetime import timedelta
from uuid import UUID
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, text
from app.database.models import IdempotencyRecord
from app.database.base import utcnow
from app.domain.errors import DomainError


def execute(db, principal, request, response, body, operation, status=201, required=True):
    key = request.headers.get("Idempotency-Key")
    if not key:
        if required:
            raise DomainError(400, "IDEMPOTENCY_KEY_REQUIRED", "İstek kimliği gerekli.")
        result = operation()
        db.commit()
        response.status_code = status
        return result
    try:
        key = str(UUID(key))
    except ValueError:
        raise DomainError(400, "MALFORMED_REQUEST", "İstek kimliği UUID olmalı.") from None
    path = request.method + " " + request.url.path
    lock_key = principal.org_id + ":" + principal.user.id + ":" + path + ":" + key
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": lock_key})
    payload = json.dumps(jsonable_encoder(body), sort_keys=True, separators=(",", ":"))
    body_hash = hashlib.sha256(payload.encode()).hexdigest()
    previous = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.org_id == principal.org_id,
            IdempotencyRecord.user_id == principal.user.id,
            IdempotencyRecord.path == path,
            IdempotencyRecord.key == key,
        )
    )
    if previous and previous.expires_at > utcnow():
        if previous.body_hash != body_hash:
            raise DomainError(
                422, "IDEMPOTENCY_KEY_MISMATCH", "Aynı istek kimliği farklı içerikle kullanılamaz."
            )
        response.status_code = previous.status_code
        response.headers["Idempotent-Replayed"] = "true"
        return previous.response
    if previous:
        db.delete(previous)
        db.flush()
    result = jsonable_encoder(operation())
    db.add(
        IdempotencyRecord(
            org_id=principal.org_id,
            user_id=principal.user.id,
            key=key,
            path=path,
            body_hash=body_hash,
            response=result,
            status_code=status,
            expires_at=utcnow() + timedelta(hours=24),
        )
    )
    db.commit()
    response.status_code = status
    return result
