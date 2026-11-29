"""PostgreSQL-backed worker: run independently with python -m app.worker."""

import argparse
import copy
import logging
import os
import socket
import threading
import time
from datetime import timedelta
from sqlalchemy import select, exists, or_
from sqlalchemy.orm import aliased
from app.config import get_settings
from app.database.session import Database, make_engine
from app.database.base import utcnow
from app.database.models import (
    OptimizationRun,
    RunEvent,
    Organization,
    PatchPool,
    CandidatePatch,
    QuantumExecution,
    Experiment,
)
from app.domain.enums import RunStatus, RunKind, SolverMode, TERMINAL, can_transition
from app.optimization.routing import pyvrp_assign
from app.optimization.validation import build_routes, validate
from app.optimization.patches import generate_pool, apply_selection, canonical_hash
from app.optimization.qubo import build_qubo
from app.optimization.solvers import classical
from app.services.matrices import matrix_for
from app.services.plans import save_draft

log = logging.getLogger(__name__)


class Stopped(Exception):
    pass


class BudgetExceeded(Exception):
    pass


class Worker:
    def __init__(self, database, worker_id=None):
        self.database = database
        self.id = worker_id or socket.gethostname() + ":" + str(os.getpid())

    def claim(self):
        with self.database.transaction() as db:
            lost = db.scalars(
                select(OptimizationRun)
                .where(
                    OptimizationRun.status.not_in(list(TERMINAL)),
                    OptimizationRun.status != RunStatus.QUEUED,
                    OptimizationRun.heartbeat_at < utcnow() - timedelta(seconds=60),
                )
                .with_for_update(skip_locked=True)
            ).all()
            for run in lost:
                run.status = RunStatus.FAILED
                run.error_code = "FAILED_WORKER_LOST"
                run.error_message = "İşçi bağlantısı kesildi."
                run.finished_at = utcnow()
                db.add(
                    RunEvent(org_id=run.org_id, run_id=run.id, status=run.status, message=run.error_message)
                )
            dependency = aliased(OptimizationRun)
            waiting_for_quantum = exists(
                select(dependency.id).where(
                    dependency.experiment_id == OptimizationRun.experiment_id,
                    dependency.solver_mode == SolverMode.QAOA,
                    dependency.status.not_in(list(TERMINAL)),
                )
            )
            run = db.scalar(
                select(OptimizationRun)
                .where(
                    OptimizationRun.status == RunStatus.QUEUED,
                    or_(
                        OptimizationRun.experiment_id.is_(None),
                        OptimizationRun.solver_mode.not_in(
                            [SolverMode.SIMULATED_ANNEALING, SolverMode.RANDOM_SAMPLING]
                        ),
                        ~waiting_for_quantum,
                    ),
                )
                .order_by(OptimizationRun.created_at)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if not run:
                return None
            run.status = RunStatus.PREPARING
            run.started_at = utcnow()
            run.heartbeat_at = utcnow()
            run.worker_id = self.id
            db.add(
                RunEvent(
                    org_id=run.org_id,
                    run_id=run.id,
                    status=run.status,
                    message="Kaynak veriler ve mesafe matrisi hazırlanıyor.",
                )
            )
            return run.id

    def phase(self, identity, status, message):
        with self.database.transaction() as db:
            run = db.scalar(select(OptimizationRun).where(OptimizationRun.id == identity).with_for_update())
            if not can_transition(run.status, status):
                raise Stopped()
            run.status = status
            run.heartbeat_at = utcnow()
            db.add(RunEvent(org_id=run.org_id, run_id=identity, status=status, message=message))

    def execute(self, identity):
        started = time.monotonic()
        done = threading.Event()

        def heartbeat():
            while not done.wait(5):
                try:
                    with self.database.transaction() as db:
                        run = db.get(OptimizationRun, identity)
                        if run.status in TERMINAL:
                            return
                        run.heartbeat_at = utcnow()
                except Exception:
                    log.exception("Worker heartbeat failed")

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        try:
            with self.database.transaction() as db:
                run = db.get(OptimizationRun, identity)
                source = copy.deepcopy(run.snapshot)
                config = copy.deepcopy(run.config)
                org_id = run.org_id
                mode = run.solver_mode
                kind = run.kind
                budget = run.change_budget or 0
                quantum = copy.deepcopy(run.quantum_config)
                experiment_id = run.experiment_id
            deadline = started + config.get("seconds", 60)

            def check():
                with self.database.transaction() as db:
                    state = db.get(OptimizationRun, identity)
                    if state.status in TERMINAL or state.worker_id != self.id:
                        raise Stopped()
                if time.monotonic() > deadline:
                    raise BudgetExceeded()

            source["matrix"] = matrix_for(self.database, org_id, source)
            check()
            with self.database.transaction() as db:
                run = db.get(OptimizationRun, identity)
                run.snapshot = source
                run.snapshot_hash = canonical_hash(source)
            metrics = {
                "matrix_provider": source["matrix"]["provider"],
                "snapshot_hash": canonical_hash(source),
            }
            result = None
            pool = None
            routes = []
            deferred = []
            changes = 0
            outcome = "NO_FEASIBLE_SELECTION"
            if kind == RunKind.INITIAL_PLAN:
                self.phase(
                    identity,
                    RunStatus.SOLVING,
                    "PyVRP ile kapasite ve zaman pencereli başlangıç planı çözülüyor.",
                )
                assignments, deferred = pyvrp_assign(
                    source, min(5, max(0.1, deadline - time.monotonic() - 1)), check=check
                )
                routes = build_routes(source, assignments)
                outcome = "ORDERS_DEFERRED" if deferred else "IMPROVED"
                if not routes:
                    outcome = "NO_FEASIBLE_SELECTION"
            else:
                self.phase(
                    identity,
                    RunStatus.GENERATING_PATCHES,
                    "Fiziksel yük ve değişiklik bütçesine uygun adaylar üretiliyor.",
                )
                if experiment_id:
                    with self.database.transaction() as db:
                        experiment = db.scalar(
                            select(Experiment).where(Experiment.id == experiment_id).with_for_update()
                        )
                        experiment.status = "RUNNING"
                        shared = db.scalar(select(PatchPool).where(PatchPool.experiment_id == experiment_id))
                        if shared:
                            pool = copy.deepcopy(shared.payload)
                        else:
                            pool = generate_pool(source, budget, config.get("max_qubits", 16), check)
                            db.add(
                                PatchPool(
                                    org_id=org_id,
                                    experiment_id=experiment_id,
                                    content_hash=pool.get("hash", canonical_hash(pool)),
                                    snapshot_hash=canonical_hash(source),
                                    payload=pool,
                                )
                            )
                        experiment.candidate_pool_hash = pool.get("hash", canonical_hash(pool))
                else:
                    pool = generate_pool(source, budget, config.get("max_qubits", 16), check)
                with self.database.transaction() as db:
                    for index, patch in enumerate(pool["patches"]):
                        db.add(
                            CandidatePatch(
                                org_id=org_id,
                                run_id=identity,
                                patch_index=index,
                                **{
                                    key: patch[key]
                                    for key in (
                                        "affected_vehicle_ids",
                                        "covered_new_order_ids",
                                        "routes",
                                        "delta_cost",
                                        "changed_assignments",
                                        "is_feasible",
                                        "violations",
                                        "generator",
                                    )
                                },
                            )
                        )
                self.phase(
                    identity,
                    RunStatus.BUILDING_QUBO,
                    "Kapsama, çatışma ve bütçe koşulları QUBO modeline dönüştürülüyor.",
                )
                model = build_qubo(pool, config.get("max_qubits", 16))
                metrics.update(
                    {
                        "pool_hash": pool.get("hash"),
                        "candidate_count": len(pool["patches"]),
                        "logical_qubits": model.n,
                        "qubo": model.artifact(),
                    }
                )
                self.phase(identity, RunStatus.SOLVING, "Seçilen yöntem aday havuzunu çözüyor.")
                remaining = max(0.05, deadline - time.monotonic() - 0.1)
                if model.n == 0:
                    result = {"bits": [], "counts": {}, "objective": 0}
                elif mode == SolverMode.QAOA:
                    from app.optimization.qaoa import solve_qaoa

                    provider = None
                    if quantum["backend"] == "qpu":
                        from app.optimization.ibm import IBMRunner

                        provider = IBMRunner(get_settings(), check)
                    result = solve_qaoa(
                        model, quantum, config.get("max_shots", 45056), remaining, check, provider
                    )
                    if provider:
                        result["quantum"]["provider_job_id"] = (
                            provider.job_ids[-1] if provider.job_ids else None
                        )
                        result["metrics"]["provider_job_ids"] = provider.job_ids
                        result["metrics"].update(
                            {
                                "circuit_depth": provider.circuit_depth,
                                "two_qubit_gate_count": provider.two_qubit_gate_count,
                                "allocated_qubits": provider.allocated_qubits,
                            }
                        )
                        result["quantum"]["timing"]["transpile_ms"] += provider.transpile_ms
                else:
                    shots = config.get("max_shots", 45056)
                    # Match the actual QAOA sampling effort for completed same-seed controls.
                    if experiment_id:
                        with self.database.transaction() as db:
                            reference = db.scalar(
                                select(OptimizationRun)
                                .where(
                                    OptimizationRun.experiment_id == experiment_id,
                                    OptimizationRun.solver_mode == SolverMode.QAOA,
                                    OptimizationRun.status == RunStatus.COMPLETED,
                                    OptimizationRun.config["seed"].as_integer() == config.get("seed", 11),
                                )
                                .order_by(OptimizationRun.created_at)
                                .limit(1)
                            )
                            if reference:
                                shots = reference.metrics.get("total_shots", shots)
                                metrics["sampling_reference_run_id"] = reference.id
                    metrics["requested_samples"] = shots
                    result = classical(model, mode.value, shots, config.get("seed", 11), remaining, check)
                metrics.update(result.get("metrics", {}))
                metrics["sample_count"] = sum(result.get("counts", {}).values())
                if result.get("quantum"):
                    metrics.update(
                        {
                            key: result["quantum"][key]
                            for key in ("raw_feasible_rate", "prob_optimal", "n_evaluations", "best_energy")
                        }
                    )
                elif mode != SolverMode.EXACT and metrics["sample_count"]:
                    metrics["raw_feasible_rate"] = (
                        sum(
                            count
                            for key, count in result["counts"].items()
                            if model.feasible(list(map(int, key)))
                        )
                        / metrics["sample_count"]
                    )
                if result["bits"] is not None:
                    routes, deferred = apply_selection(source, pool, result["bits"])
                    metrics["selected_bits"] = result["bits"]
                    metrics["objective"] = result["objective"]
                    baseline = pool["rho"] * len(pool["new_orders"])
                    outcome = (
                        "IMPROVED"
                        if pool["broken_vehicles"] or result["objective"] < baseline - 1e-8
                        else "NO_IMPROVEMENT"
                    )
                    if deferred:
                        outcome = "ORDERS_DEFERRED"
            with self.database.transaction() as db:
                observed = db.scalar(
                    select(OptimizationRun).where(OptimizationRun.id == identity).with_for_update()
                )
                if observed.status in TERMINAL:
                    raise Stopped()
                observed.metrics = metrics
                if result and result.get("quantum"):
                    db.add(QuantumExecution(org_id=org_id, run_id=identity, **result["quantum"]))
            self.phase(
                identity,
                RunStatus.VALIDATING,
                "Çözüm, rota ve fiziksel teslimat kısıtları bağımsız olarak doğrulanıyor.",
            )
            if outcome != "NO_FEASIBLE_SELECTION":
                issues, changes = validate(source, routes, deferred, budget)
                if issues:
                    raise ValueError("VALIDATION_FAILED: " + str(issues[:5]))
            metrics["deferred_order_ids"] = deferred
            metrics["changed_assignments"] = changes
            if source["matrix"]["provider"] == "OSRM":
                from app.services.geometry import road_geometry

                for route in routes:
                    if deadline - time.monotonic() < 1:
                        break
                    route["road_geometry"] = road_geometry(source, route, min(2, deadline - time.monotonic()))
            check()
            with self.database.transaction() as db:
                # Same lock order as publishing and API mutations.
                organization = db.scalar(
                    select(Organization).where(Organization.id == org_id).with_for_update()
                )
                run = db.scalar(
                    select(OptimizationRun).where(OptimizationRun.id == identity).with_for_update()
                )
                if run.status in TERMINAL:
                    raise Stopped()
                if (
                    not run.experiment_id
                    and not run.dataset_id
                    and organization.revision != run.base_revision
                ):
                    run.status = RunStatus.STALE
                    run.finished_at = utcnow()
                    db.add(
                        RunEvent(
                            org_id=org_id,
                            run_id=identity,
                            status=run.status,
                            message="Kaynak veriler değişti; sonuç yayına açılmadı.",
                        )
                    )
                    return
                run.metrics = metrics
                run.timing = {
                    "worker_ms": (time.monotonic() - started) * 1000,
                    "total_ms": (utcnow() - run.created_at).total_seconds() * 1000,
                    "queue_ms": (run.started_at - run.created_at).total_seconds() * 1000,
                }
                if (
                    routes
                    and outcome in {"IMPROVED", "ORDERS_DEFERRED"}
                    and not run.dataset_id
                    and not run.experiment_id
                ):
                    save_draft(db, run, source, routes, changes)
                run.status = RunStatus.COMPLETED
                run.outcome = outcome
                run.finished_at = utcnow()
                db.add(
                    RunEvent(
                        org_id=org_id,
                        run_id=identity,
                        status=run.status,
                        message="Çalıştırma tamamlandı: " + outcome,
                    )
                )
        except Stopped:
            pass
        except Exception as exc:
            log.exception("Run %s failed", identity)
            code = "COMPUTE_BUDGET_EXCEEDED" if isinstance(exc, BudgetExceeded) else str(exc).split(":")[0]
            if len(code) > 80 or not code.replace("_", "").isalnum():
                code = "OPTIMIZATION_FAILED"
            with self.database.transaction() as db:
                run = db.scalar(
                    select(OptimizationRun).where(OptimizationRun.id == identity).with_for_update()
                )
                if run.status not in TERMINAL:
                    run.status = RunStatus.FAILED
                    run.finished_at = utcnow()
                    run.error_code = code
                    run.error_message = "Optimizasyon tamamlanamadı; işçi günlüğünü kontrol edin."
                    db.add(
                        RunEvent(
                            org_id=run.org_id, run_id=identity, status=run.status, message=run.error_message
                        )
                    )
        finally:
            done.set()
            thread.join(timeout=1)
            with self.database.transaction() as db:
                current = db.get(OptimizationRun, identity)
                if current.experiment_id:
                    experiment = db.scalar(
                        select(Experiment).where(Experiment.id == current.experiment_id).with_for_update()
                    )
                    statuses = list(
                        db.scalars(
                            select(OptimizationRun.status).where(
                                OptimizationRun.experiment_id == current.experiment_id
                            )
                        )
                    )
                    if all(status in TERMINAL for status in statuses):
                        experiment.status = (
                            "COMPLETED"
                            if all(status == RunStatus.COMPLETED for status in statuses)
                            else "FAILED"
                        )

    def once(self):
        identity = self.claim()
        if identity:
            self.execute(identity)
        return identity


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    database = Database(make_engine(settings.database_url.get_secret_value()))
    worker = Worker(database)
    try:
        while True:
            identity = worker.once()
            if args.once:
                break
            if not identity:
                time.sleep(2)
    except KeyboardInterrupt:
        pass
    finally:
        database.engine.dispose()


if __name__ == "__main__":
    main()
