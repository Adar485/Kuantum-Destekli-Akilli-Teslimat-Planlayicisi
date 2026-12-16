from enum import Enum


class StringEnum(str, Enum):
    """String-valued enum with the same wire values on Python 3.10 and newer."""

    def __str__(self):
        return self.value


class Role(StringEnum):
    ADMIN = "ADMIN"
    DRIVER = "DRIVER"


class OrderStatus(StringEnum):
    PENDING = "PENDING"
    PLANNED = "PLANNED"
    LOADED = "LOADED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    DEFERRED = "DEFERRED"  # legacy: never set any more; old rows are migrated to PENDING
    UNSERVICEABLE = "UNSERVICEABLE"


class PlanStatus(StringEnum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    SUPERSEDED = "SUPERSEDED"
    REJECTED = "REJECTED"


class RunStatus(StringEnum):
    QUEUED = "QUEUED"
    PREPARING = "PREPARING"
    GENERATING_PATCHES = "GENERATING_PATCHES"
    BUILDING_QUBO = "BUILDING_QUBO"
    SOLVING = "SOLVING"
    VALIDATING = "VALIDATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    STALE = "STALE"


class SolverMode(StringEnum):
    PYVRP = "PYVRP"
    EXACT = "EXACT"
    SIMULATED_ANNEALING = "SIMULATED_ANNEALING"
    RANDOM_SAMPLING = "RANDOM_SAMPLING"
    QAOA = "QAOA"


class RunKind(StringEnum):
    INITIAL_PLAN = "INITIAL_PLAN"
    REPLAN = "REPLAN"


TERMINAL = {RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.STALE}
TRANSITIONS = {
    RunStatus.QUEUED: {RunStatus.PREPARING, RunStatus.CANCELLED},
    RunStatus.PREPARING: {RunStatus.GENERATING_PATCHES, RunStatus.BUILDING_QUBO, RunStatus.SOLVING},
    RunStatus.GENERATING_PATCHES: {RunStatus.BUILDING_QUBO, RunStatus.COMPLETED},
    RunStatus.BUILDING_QUBO: {RunStatus.SOLVING},
    RunStatus.SOLVING: {RunStatus.VALIDATING},
    RunStatus.VALIDATING: {RunStatus.COMPLETED},
}


def can_transition(current: RunStatus, target: RunStatus) -> bool:
    if current in TERMINAL:
        return False
    if current != RunStatus.QUEUED and target in {RunStatus.FAILED, RunStatus.STALE}:
        return True
    if current not in {RunStatus.VALIDATING, RunStatus.QUEUED} and target == RunStatus.CANCELLED:
        return True
    return target in TRANSITIONS.get(current, set())
