from uuid import UUID
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal
from app.database.session import get_db
from app.domain.enums import SolverMode
from app.domain.errors import DomainError
from app.services import route_report, runs

router = APIRouter(tags=["Reports"])


@router.get("/route-report.pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def route_report_pdf(
    classical_run_id: UUID = Query(description="Tamamlanmış klasik (PyVRP vb.) çalıştırma"),
    quantum_run_id: UUID = Query(description="Tamamlanmış kuantum (QAOA) çalıştırma"),
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    classical = runs.get_run(db, p, str(classical_run_id))
    quantum = runs.get_run(db, p, str(quantum_run_id))
    if classical.solver_mode == SolverMode.QAOA:
        raise DomainError(422, "NOT_CLASSICAL_RUN", "Birinci çalıştırma klasik bir çözücüye ait olmalı.")
    if quantum.solver_mode != SolverMode.QAOA:
        raise DomainError(422, "NOT_QUANTUM_RUN", "İkinci çalıştırma kuantum (QAOA) olmalı.")
    sections = [
        route_report.collect(db, classical, "Klasik çözüm"),
        route_report.collect(db, quantum, "Kuantum çözüm"),
    ]
    day = (classical.snapshot or {}).get("plan_date", "")
    pdf = route_report.render_pdf(day, sections)
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="rota-raporu-{day}.pdf"',
            "Cache-Control": "no-store",
        },
    )
