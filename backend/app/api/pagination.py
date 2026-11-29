from sqlalchemy import select, func
from app.domain.errors import DomainError


def paginate(db, model, conditions, serializer, page=1, page_size=50, sort="-created_at", allowed=None):
    if page < 1 or not 1 <= page_size <= 200:
        raise DomainError(422, "VALIDATION_ERROR", "Sayfalama sınırları geçersiz.")
    name = sort.lstrip("-")
    allowed = allowed or {"created_at", "id"}
    if name not in allowed:
        raise DomainError(422, "VALIDATION_ERROR", "Sıralama alanı geçersiz.")
    column = getattr(model, name)
    total = db.scalar(select(func.count()).select_from(model).where(*conditions))
    records = db.scalars(
        select(model)
        .where(*conditions)
        .order_by(column.desc() if sort.startswith("-") else column, model.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [serializer(row) for row in records],
        "total": total,
        "page": page,
        "page_size": page_size,
    }
