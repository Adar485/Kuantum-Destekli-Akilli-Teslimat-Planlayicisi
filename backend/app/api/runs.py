from app.schemas.responses import FrontState, RunOut, Page, PatchOut, QuantumOut, FrontRun
import asyncio
import json
from uuid import UUID
from datetime import date
from fastapi import APIRouter, Depends, Request, Response, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.auth.dependencies import Principal, get_principal, authorize, ReadIdentity, get_read_identity
from app.database.session import get_db
from app.database.models import (
    OptimizationRun,
    RunEvent,
    CandidatePatch,
    QuantumExecution,
    AuthSession,
    Membership,
    User,
)
from app.database.base import utcnow
from app.domain.enums import Role, RunKind, RunStatus
from app.domain.errors import DomainError
from app.schemas.requests import RunCreate, FrontendRun, ExperimentRun
from app.services import runs, idempotency
from app.services.serialization import run_out, frontend_run, frontend_state, quantum_partition_summaries
from .pagination import paginate

router = APIRouter(tags=["Runs and frontend compatibility"])


@router.get("/frontend-state", response_model=FrontState, response_model_exclude_unset=True)
def state(date: date | None = None, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return frontend_state(db, p, date)


@router.post("/runs", response_model=RunOut, response_model_exclude_unset=True)
def create_run(
    body: RunCreate,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    return idempotency.execute(
        db,
        p,
        request,
        response,
        body.model_dump(mode="json"),
        lambda: run_out(runs.create_run(db, p, body)),
        202,
    )


@router.get("/runs", response_model=Page[RunOut], response_model_exclude_unset=True)
def list_runs(
    kind: RunKind | None = None,
    status: RunStatus | None = None,
    experiment_id: UUID | None = None,
    trigger_event_id: UUID | None = None,
    page: int = 1,
    page_size: int = 50,
    sort: str = "-created_at",
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    authorize(p, Role.ADMIN)
    conditions = [OptimizationRun.org_id == p.org_id, OptimizationRun.hidden_at.is_(None)]
    if kind:
        conditions.append(OptimizationRun.kind == kind)
    if status:
        conditions.append(OptimizationRun.status == status)
    if experiment_id:
        conditions.append(OptimizationRun.experiment_id == experiment_id)
    if trigger_event_id:
        conditions.append(OptimizationRun.trigger_event_id == trigger_event_id)
    return paginate(
        db, OptimizationRun, conditions, run_out, page, page_size, sort, {"created_at", "status", "kind"}
    )


@router.get("/runs/{identity}", response_model=RunOut, response_model_exclude_unset=True)
def get_run(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return run_out(runs.get_run(db, p, identity))


@router.post("/runs/{identity}/cancel", response_model=RunOut, response_model_exclude_unset=True)
def cancel_run(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    run = runs.get_run(db, p, identity)
    runs.cancel(db, p, run)
    db.commit()
    return run_out(run)


@router.get("/runs/{identity}/patches", response_model=list[PatchOut], response_model_exclude_unset=True)
def patches(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    run = runs.get_run(db, p, identity)
    rows = db.scalars(
        select(CandidatePatch)
        .where(CandidatePatch.org_id == p.org_id, CandidatePatch.run_id == run.id)
        .order_by(CandidatePatch.patch_index)
    ).all()
    return [
        {
            "id": r.id,
            "run_id": r.run_id,
            "patch_index": r.patch_index,
            "affected_vehicle_ids": r.affected_vehicle_ids,
            "covered_new_order_ids": r.covered_new_order_ids,
            "routes": r.routes,
            "delta_cost": float(r.delta_cost),
            "changed_assignments": r.changed_assignments,
            "is_feasible": r.is_feasible,
            "violations": r.violations,
            "generator": r.generator,
        }
        for r in rows
    ]


@router.get("/runs/{identity}/quantum", response_model=QuantumOut, response_model_exclude_unset=True)
def quantum(
    identity: str,
    counts_top: int = Query(default=32, ge=1, le=65536),
    include: str | None = None,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    run = runs.get_run(db, p, identity)
    row = db.scalar(
        select(QuantumExecution).where(QuantumExecution.org_id == p.org_id, QuantumExecution.run_id == run.id)
    )
    if not row:
        raise DomainError(404, "NO_QUANTUM_EXECUTION", "Bu çalıştırma için kuantum yürütme kaydı yok.")
    result = {
        key: getattr(row, key)
        for key in (
            "id",
            "run_id",
            "backend",
            "n_qubits",
            "p",
            "warm_start",
            "shots_per_eval",
            "final_shots",
            "optimizer",
            "n_evaluations",
            "best_energy",
            "bit_order",
            "prob_optimal",
            "raw_feasible_rate",
            "timing",
            "seed",
            "provider_job_id",
        )
    }
    result.update(
        {
            "optimal_params": {"gamma": row.optimal_params[: row.p], "beta": row.optimal_params[row.p :]},
            "qubo": row.qubo if include == "qubo" else None,
            "counts": dict(sorted(row.counts.items(), key=lambda item: item[1], reverse=True)[:counts_top]),
        }
    )
    parts = run.metrics.get("quantum_partitions", [])
    accounting_complete = bool(run.metrics.get("shot_accounting_complete", True))
    known_shots = int(run.metrics.get("total_shots", row.final_shots))
    result.update(
        execution_scope="LAST_PARTITION"
        if str(run.metrics.get("formulation", "")).startswith("DECOMPOSED_")
        else "SINGLE_PROBLEM",
        partition_count=len(parts) if parts else 1,
        partition_index=int(run.metrics.get("partition_index") or 1),
        representative_status=run.metrics.get("representative_status"),
        total_shots_all_partitions=known_shots if accounting_complete else None,
        known_shots_all_partitions=known_shots,
        shot_accounting_complete=accounting_complete,
        partition_summaries=quantum_partition_summaries(run.metrics),
    )
    result["counts_total_states"] = len(row.counts)
    result["counts_truncated"] = len(row.counts) > counts_top
    result["returned_shots"] = sum(result["counts"].values())
    return result


@router.post("/planning-runs", response_model=FrontRun, response_model_exclude_unset=True)
def frontend_create(
    body: FrontendRun,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    return idempotency.execute(
        db,
        p,
        request,
        response,
        body.model_dump(mode="json"),
        lambda: frontend_run(db, runs.create_run(db, p, body)),
        202,
    )


@router.get("/planning-runs/{identity}", response_model=FrontRun, response_model_exclude_unset=True)
def frontend_get(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return frontend_run(db, runs.get_run(db, p, identity))


@router.post("/planning-runs/{identity}/cancel", response_model=FrontRun, response_model_exclude_unset=True)
def frontend_cancel(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    run = runs.get_run(db, p, identity)
    runs.cancel(db, p, run)
    db.commit()
    return frontend_run(db, run)


@router.post("/experiments/runs", response_model=FrontRun, response_model_exclude_unset=True)
def experiment_run(
    body: ExperimentRun,
    request: Request,
    response: Response,
    p: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    return idempotency.execute(
        db,
        p,
        request,
        response,
        body.model_dump(mode="json"),
        lambda: frontend_run(db, runs.create_experiment_run(db, p, body)),
        202,
    )


@router.get("/experiments/runs/{identity}", response_model=FrontRun, response_model_exclude_unset=True)
def experiment_get(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return frontend_run(db, runs.get_run(db, p, identity, True))


@router.post(
    "/experiments/runs/{identity}/cancel", response_model=FrontRun, response_model_exclude_unset=True
)
def experiment_cancel(identity: str, p: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    run = runs.get_run(db, p, identity, True)
    runs.cancel(db, p, run)
    db.commit()
    return frontend_run(db, run)


@router.get("/planning-runs/{identity}/events")
@router.get("/experiments/runs/{identity}/events")
def stream(
    identity: str,
    request: Request,
    p: ReadIdentity = Depends(get_read_identity),
    db: Session = Depends(get_db),
):
    run = runs.get_run(db, p, identity, "/experiments/" in request.url.path)
    run_id, org_id, user_id, session_id = run.id, p.org_id, p.user_id, p.session_id
    try:
        last = int(request.headers.get("Last-Event-ID", "0"))
    except ValueError:
        last = 0
    database = request.app.state.database
    db.rollback()
    db.close()

    async def messages():
        previous = last
        for _ in range(3600):
            if await request.is_disconnected():
                return
            message = None
            with database.session_factory() as session:
                auth = session.get(AuthSession, session_id)
                user = session.get(User, user_id)
                member = session.scalar(
                    select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)
                )
                if (
                    not auth
                    or auth.revoked_at
                    or (auth.expires_at is not None and auth.expires_at <= utcnow())
                    or not user.is_active
                    or not member
                    or member.status != "active"
                ):
                    return
                current = session.scalar(
                    select(OptimizationRun).where(
                        OptimizationRun.org_id == org_id, OptimizationRun.id == run_id
                    )
                )
                if member.role != Role.ADMIN or not current:
                    return
                sequence = (
                    session.scalar(
                        select(func.max(RunEvent.sequence)).where(
                            RunEvent.org_id == org_id, RunEvent.run_id == run_id
                        )
                    )
                    or 0
                )
                if sequence > previous or previous == 0:
                    payload = frontend_run(session, current)
                    previous = sequence
                    message = (
                        "id: " + str(sequence) + "\ndata: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
                    )
                finished = current.status in {
                    RunStatus.COMPLETED,
                    RunStatus.FAILED,
                    RunStatus.CANCELLED,
                    RunStatus.STALE,
                }
            # Network backpressure must never keep the polling transaction open.
            if message is not None:
                yield message
            if finished:
                return
            yield ": heartbeat\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        messages(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
