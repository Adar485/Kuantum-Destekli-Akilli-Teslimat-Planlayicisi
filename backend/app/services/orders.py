import csv
import io
from sqlalchemy import select
from app.database.models import Order, Event
from app.database.base import utcnow
from app.domain.enums import OrderStatus
from app.domain.errors import DomainError
from app.schemas.requests import CanonicalOrder, FrontendOrder
from .common import point, local_datetime, bump, org_lock, audit, active


def normalize_order(body):
    if isinstance(body, FrontendOrder):
        return {
            "external_id": body.externalId.strip(),
            "customer_name": body.customer.strip(),
            "address_text": body.address.strip(),
            "district": body.district.strip(),
            "city": body.city.strip(),
            "location": point(body.lat, body.lng),
            "weight_g": round(body.weightKg * 1000),
            "volume_cm3": round(body.volumeM3 * 1000000),
            "service_time_s": body.serviceMinutes * 60,
            "window_start": local_datetime(body.date, body.windowStart),
            "window_end": local_datetime(body.date, body.windowEnd),
            "ready_at": None,
            "location_verified": body.locationVerified,
            "priority": body.priority,
        }
    values = body.model_dump(exclude_unset=True)
    if values.get("location"):
        values["location"] = point(**values["location"])
        values["location_verified"] = True
    return values


def create(db, principal, body, record_event=True):
    org_lock(db, principal.org_id)
    values = normalize_order(body)
    validate_district(values)
    if values["window_start"] >= values["window_end"]:
        raise DomainError(422, "VALIDATION_ERROR", "Teslimat saat aralığı geçersiz.")
    if db.scalar(
        select(Order.id).where(Order.org_id == principal.org_id, Order.external_id == values["external_id"])
    ):
        raise DomainError(409, "ORDER_EXISTS", "Sipariş numarası zaten kayıtlı.")
    order = Order(org_id=principal.org_id, status=OrderStatus.PENDING, **values)
    db.add(order)
    db.flush()
    db.refresh(order)
    bump(db, principal.org_id)
    audit(db, principal, "ORDER_CREATED", "orders", order.id)
    if record_event:
        plan = active(
            db,
            principal.org_id,
            order.window_start.astimezone(__import__("zoneinfo").ZoneInfo("Europe/Istanbul")).date(),
        )
        db.add(
            Event(
                org_id=principal.org_id,
                type="NEW_ORDER",
                payload={"order_id": order.id},
                occurred_at=utcnow(),
                base_plan_version_id=plan.id if plan else None,
                created_by=principal.user.id,
            )
        )
    return order


def update_order(db, principal, order, body):
    org_lock(db, principal.org_id)
    db.refresh(order)
    if order.status != OrderStatus.PENDING:
        raise DomainError(409, "ORDER_NOT_EDITABLE", "Yalnız plan bekleyen sipariş düzenlenebilir.")
    values = normalize_order(body)
    validate_district({"city": order.city, "district": order.district, **values})
    if values.get("external_id") and db.scalar(
        select(Order.id).where(
            Order.org_id == principal.org_id, Order.external_id == values["external_id"], Order.id != order.id
        )
    ):
        raise DomainError(409, "ORDER_EXISTS", "Sipariş numarası zaten kayıtlı.")
    start = values.get("window_start", order.window_start)
    end = values.get("window_end", order.window_end)
    ready = values.get("ready_at", order.ready_at)
    if start >= end or (ready and ready > end):
        raise DomainError(422, "VALIDATION_ERROR", "Teslimat saat aralığı geçersiz.")
    for key, value in values.items():
        setattr(order, key, value)
    bump(db, principal.org_id)
    audit(db, principal, "ORDER_UPDATED", "orders", order.id)
    db.flush()
    db.refresh(order)
    return order


def import_csv(data: bytes, existing):
    if len(data) > 2_000_000:
        raise DomainError(422, "CSV_TOO_LARGE", "CSV dosyası en fazla 2 MB olabilir.")
    try:
        text = data.decode("utf-8-sig")
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t")
        reader = csv.DictReader(io.StringIO(text), dialect=dialect)
        rows = list(reader)
    except (UnicodeError, csv.Error):
        raise DomainError(400, "CSV_UNREADABLE", "CSV dosyası UTF-8 biçiminde okunamadı.") from None
    if not rows or len(rows) > 500:
        raise DomainError(422, "CSV_HAS_ERRORS", "CSV dosyası 1–500 satır içermeli.")
    values = []
    errors = []
    seen = set(existing)
    for number, row in enumerate(rows, 2):
        try:
            if "externalId" in row:
                prepared = {
                    **row,
                    "lat": float(row["lat"]),
                    "lng": float(row["lng"]),
                    "weightKg": float(row["weightKg"]),
                    "volumeM3": float(row["volumeM3"]),
                    "serviceMinutes": int(row["serviceMinutes"]),
                    "locationVerified": False,
                    "priority": "normal",
                }
                body = FrontendOrder.model_validate(prepared)
                external = body.externalId
            else:
                prepared = dict(row)
                prepared["location"] = {"lat": float(prepared.pop("lat")), "lng": float(prepared.pop("lng"))}
                body = CanonicalOrder.model_validate(prepared)
                external = body.external_id
            if external in seen:
                raise ValueError("Yinelenen sipariş numarası.")
            seen.add(external)
            values.append(body)
        except Exception:
            errors.append(
                {
                    "line": number,
                    "code": "INVALID_ROW",
                    "message": "Alanları, zamanları ve sipariş numarasının tekilliğini kontrol edin.",
                }
            )
    return values, errors


def validate_district(values):
    import json
    from pathlib import Path
    city = values.get("city", "")
    if not city:  # Existing canonical integrations may omit province until their next address edit.
        return
    data = json.loads((Path(__file__).resolve().parents[1] / "data/turkey-districts.json").read_text(encoding="utf-8"))
    province = next((item for item in data if item["name"] == city), None)
    if not province or values.get("district") not in province["districts"]:
        raise DomainError(422, "INVALID_DISTRICT", "Seçilen il ve ilçe birbiriyle uyumlu olmalı.")
