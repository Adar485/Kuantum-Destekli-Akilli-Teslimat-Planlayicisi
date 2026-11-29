from datetime import datetime, timezone
from uuid import UUID
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database.models import Organization, AuditLog, PlanVersion
from app.domain.enums import PlanStatus
from app.domain.errors import DomainError

LOCAL = ZoneInfo("Europe/Istanbul")


def iso(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if value else None


def point(lat, lng):
    return "SRID=4326;POINT(" + str(round(float(lng), 6)) + " " + str(round(float(lat), 6)) + ")"


def today():
    return datetime.now(LOCAL).date()


def local_datetime(day, clock):
    return datetime.combine(day, clock, tzinfo=LOCAL).astimezone(timezone.utc)


def scoped(db: Session, model, identity, org_id, lock=False):
    try:
        identity = str(UUID(str(identity)))
    except ValueError:
        raise DomainError(404, "NOT_FOUND", "Kayıt bulunamadı.") from None
    query = select(model).where(model.id == identity, model.org_id == org_id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    item = db.scalar(query)
    if not item:
        raise DomainError(404, "NOT_FOUND", "Kayıt bulunamadı.")
    return item


def org_lock(db, org_id):
    return db.scalar(
        select(Organization)
        .where(Organization.id == org_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def bump(db, org_id):
    org = org_lock(db, org_id)
    org.revision += 1
    return org.revision


def audit(db, principal, action, entity=None, entity_id=None, details=None):
    db.add(
        AuditLog(
            org_id=principal.org_id,
            user_id=principal.user.id,
            action=action,
            entity_type=entity,
            entity_id=entity_id,
            details=details or {},
        )
    )


def active(db, org_id, day=None):
    return db.scalar(
        select(PlanVersion).where(
            PlanVersion.org_id == org_id,
            PlanVersion.status == PlanStatus.PUBLISHED,
            PlanVersion.plan_date == (day or today()),
        )
    )


def plan_lookup(db, identity, org_id, lock=False):
    if str(identity).isdigit():
        q = select(PlanVersion).where(PlanVersion.org_id == org_id, PlanVersion.version_no == int(identity))
        if lock:
            q = q.with_for_update()
        plan = db.scalar(q)
        if not plan:
            raise DomainError(404, "NOT_FOUND", "Plan bulunamadı.")
        return plan
    return scoped(db, PlanVersion, identity, org_id, lock)
