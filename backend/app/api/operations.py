from app.schemas.responses import Page, OrderOut, ImportOut, EventOut
from datetime import datetime
from fastapi import APIRouter, Depends, Request, Response, UploadFile, File, Query
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, planning
from app.database.session import get_db
from app.database.models import Order, Event
from app.domain.enums import OrderStatus
from app.domain.errors import DomainError
from app.schemas.requests import (
    CanonicalOrder,
    FrontendOrder,
    OrderPatch,
    ImportOrders,
    CanonicalEvent,
    FrontendEvent,
)
from app.services import orders, events, idempotency
from app.services.serialization import order_out, event_out
from app.services.common import scoped
from .pagination import paginate

router = APIRouter(tags=["Orders events imports"])


@router.get("/orders", response_model=Page[OrderOut], response_model_exclude_unset=True)
def list_orders(
    status: list[OrderStatus] | None = Query(default=None),
    q: str | None = None,
    window_from: datetime | None = None,
    window_to: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    conditions = [Order.org_id == p.org_id, Order.status != OrderStatus.CANCELLED]
    if status:
        conditions.append(Order.status.in_(status))
    if q:
        conditions.append(
            Order.external_id.ilike("%" + q + "%")
            | Order.customer_name.ilike("%" + q + "%")
            | Order.address_text.ilike("%" + q + "%")
        )
    if window_from:
        conditions.append(Order.window_start >= window_from)
    if window_to:
        conditions.append(Order.window_end <= window_to)
    return paginate(
        db,
        Order,
        conditions,
        order_out,
        page,
        page_size,
        sort,
        {"created_at", "external_id", "window_start", "status"},
    )


@router.post("/orders", response_model=OrderOut, response_model_exclude_unset=True)
def create_order(
    body: CanonicalOrder | FrontendOrder,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    return idempotency.execute(
        db, p, request, response, body.model_dump(mode="json"), lambda: order_out(orders.create(db, p, body))
    )


@router.get("/orders/{identity}", response_model=OrderOut, response_model_exclude_unset=True)
def get_order(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    planning(p)
    order = scoped(db, Order, identity, p.org_id)
    if order.status == OrderStatus.CANCELLED:
        raise DomainError(404, "NOT_FOUND", "Sipariş bulunamadı.")
    return order_out(order)


@router.patch("/orders/{identity}", response_model=OrderOut, response_model_exclude_unset=True)
def patch_order(
    identity: str,
    body: OrderPatch | FrontendOrder,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    order = orders.update_order(db, p, scoped(db, Order, identity, p.org_id), body)
    db.commit()
    return order_out(order)


@router.post("/order-imports", response_model=ImportOut, response_model_exclude_unset=True)
def json_import(
    body: ImportOrders,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)

    def operation():
        records = [order_out(orders.create(db, p, row)) for row in body.orders]
        return {"imported": len(records), "orders": records}

    return idempotency.execute(db, p, request, response, body.model_dump(mode="json"), operation)


@router.post("/orders/import", response_model=ImportOut, response_model_exclude_unset=True)
def csv_import(
    request: Request,
    response: Response,
    file: UploadFile = File(...),
    dry_run: bool = False,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    data = file.file.read(2_000_001)
    existing = db.scalars(select(Order.external_id).where(Order.org_id == p.org_id)).all()
    values, errors = orders.import_csv(data, existing)
    preview = {"total": len(values) + len(errors), "valid_rows": len(values), "errors": errors}
    if dry_run:
        return preview
    if errors:
        raise DomainError(422, "CSV_HAS_ERRORS", "CSV dosyasındaki hataları düzeltin.", preview)

    def operation():
        records = [order_out(orders.create(db, p, row)) for row in values]
        return {"imported": len(records), "orders": records}

    return idempotency.execute(
        db, p, request, response, {"sha256": __import__("hashlib").sha256(data).hexdigest()}, operation
    )


@router.get("/events", response_model=Page[EventOut], response_model_exclude_unset=True)
def list_events(
    type: str | None = None,
    handled: bool | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    planning(p)
    conditions = [Event.org_id == p.org_id]
    if type:
        conditions.append(Event.type == type)
    if handled is not None:
        conditions.append(Event.handled_run_id.is_not(None) if handled else Event.handled_run_id.is_(None))
    return paginate(
        db, Event, conditions, event_out, page, page_size, sort, {"created_at", "occurred_at", "sequence"}
    )


@router.post("/events", response_model=EventOut, response_model_exclude_unset=True)
def create_event(
    body: CanonicalEvent | FrontendEvent,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    return idempotency.execute(
        db, p, request, response, body.model_dump(mode="json"), lambda: event_out(events.record(db, p, body))
    )
