"""Response contracts shared by OpenAPI generation and runtime validation."""

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar
from pydantic import BaseModel, ConfigDict, Field
from app.domain.enums import Role, OrderStatus, PlanStatus, RunKind, RunStatus, SolverMode
from .requests import Location, QuantumConfig


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


T = TypeVar("T")


class Page(Output, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class UserOut(Output):
    id: str
    username: str
    full_name: str
    email: str | None
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    org_id: str
    org_name: str
    status: Literal["active", "invited", "disabled"]
    vehicle_id: str | None


class FrontUser(Output):
    id: str
    name: str
    email: str
    role: Literal["admin", "driver"]
    status: Literal["active", "invited", "disabled"]
    orgId: str
    orgName: str
    vehicleId: str | None = None
    guest: bool = False


class SessionOut(Output):
    user: FrontUser
    expiresAt: datetime | None
    csrfToken: str


class RegistrationOrganizationOut(Output):
    id: str
    name: str


class RegistrationRequestOut(Output):
    id: str
    org_id: str
    user_id: str
    full_name: str
    email: str
    requested_role: Role
    status: Literal["pending_email", "pending", "approved", "rejected"]
    resolved_role: Role | None
    created_at: datetime
    reviewed_at: datetime | None
    reviewed_by: str | None
    rejection_reason: str | None


class MessageOut(Output):
    status: str
    message: str | None = None


class CsrfOut(Output):
    csrfToken: str


class DepotOut(Output):
    id: str
    name: str
    address_text: str
    location: Location
    open_time: str
    close_time: str
    loading_time_s: int


class VehicleOut(Output):
    id: str
    code: str
    name: str
    capacity_weight_g: int
    capacity_volume_cm3: int
    cost_per_km: float
    fixed_cost: float
    shift_start: str
    shift_end: str
    driver_user_id: str | None
    is_active: bool


class SettingsOut(Output):
    id: str
    default_change_budget: int
    max_qubits: int
    max_total_shots: int
    osrm_enabled: bool
    osrm_base_url: str
    road_factor: float
    avg_speed_kmh: float
    updated_by: str | None
    updated_at: datetime


class OrderOut(Output):
    city: str = ""
    district: str = ""
    id: str
    external_id: str
    customer_name: str
    address_text: str
    location: Location
    weight_g: int
    volume_cm3: int
    service_time_s: int
    ready_at: datetime | None
    window_start: datetime
    window_end: datetime
    status: OrderStatus
    created_at: datetime
    updated_at: datetime


class StopOut(Output):
    id: str
    route_id: str
    sequence: int
    stop_type: Literal["DEPOT_START", "DELIVERY", "DEPOT_RETURN"]
    order_id: str | None
    location: Location
    arrival_at: datetime
    service_start_at: datetime
    departure_at: datetime
    load_weight_after_g: int
    load_volume_after_cm3: int
    is_locked: bool
    delivered_at: datetime | None
    order: OrderOut | None


class RouteOut(Output):
    id: str
    plan_version_id: str
    vehicle_id: str
    wave_no: int
    start_at: datetime
    end_at: datetime
    distance_m: int
    duration_s: int
    geometry: dict[str, Any] | None
    load_weight_g: int
    load_volume_cm3: int
    stops: list[StopOut]


class PlanOut(Output):
    id: str
    version_no: int
    status: PlanStatus
    parent_version_id: str | None
    source_run_id: str | None
    plan_date: date
    total_distance_m: int
    total_duration_s: int
    total_cost: float
    changed_assignments: int
    created_by: str
    created_at: datetime
    published_at: datetime | None
    base_revision: int
    routes: list[RouteOut] | None = None


class EventOut(Output):
    id: str
    type: str
    payload: dict[str, Any]
    sequence: int
    base_plan_version_id: str | None
    handled_run_id: str | None
    created_by: str
    occurred_at: datetime
    received_at: datetime


class RunOut(Output):
    id: str
    kind: RunKind
    solver_mode: SolverMode
    status: RunStatus
    outcome: str | None
    base_plan_version_id: str | None
    result_plan_version_id: str | None
    trigger_event_id: str | None
    experiment_id: str | None
    dataset_id: str | None
    change_budget: int | None
    quantum_config: QuantumConfig | None
    metrics: dict[str, Any]
    timing: dict[str, Any]
    error_code: str | None
    error_message: str | None
    created_by: str
    worker_id: str | None
    snapshot_hash: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    heartbeat_at: datetime | None


class PatchOut(Output):
    id: str
    run_id: str
    patch_index: int
    affected_vehicle_ids: list[str]
    covered_new_order_ids: list[str]
    routes: list[dict[str, Any]]
    delta_cost: float
    changed_assignments: int
    is_feasible: bool
    violations: list[dict[str, Any]]
    generator: str


class QuantumOut(Output):
    execution_scope: Literal["SINGLE_PROBLEM", "LAST_PARTITION"] = "SINGLE_PROBLEM"
    partition_count: int = 1
    partition_index: int = 1
    representative_status: str | None = None
    total_shots_all_partitions: int | None = None
    known_shots_all_partitions: int = 0
    shot_accounting_complete: bool = True
    provider_job_id: str | None = None
    partition_summaries: list[dict[str, Any]] = Field(default_factory=list)
    id: str
    run_id: str
    backend: str
    n_qubits: int
    p: int
    warm_start: bool
    shots_per_eval: int | None
    final_shots: int
    optimizer: str
    n_evaluations: int
    optimal_params: dict[str, list[float]]
    best_energy: float | None
    bit_order: list[str]
    qubo: dict[str, Any] | None
    counts: dict[str, int]
    counts_total_states: int
    counts_truncated: bool
    returned_shots: int
    prob_optimal: float | None
    raw_feasible_rate: float | None
    timing: dict[str, float]
    seed: int | None


class VehicleStateOut(Output):
    id: str
    vehicle_id: str
    recorded_at: datetime
    location: Location
    status: str
    delay_s: int
    current_route_id: str | None
    next_stop_sequence: int | None


class DriverRouteOut(Output):
    vehicle_id: str
    plan_version_id: str
    version_no: int
    plan_date: date
    routes: list[RouteOut]


class ImportOut(Output):
    imported: int | None = None
    orders: list[OrderOut] | None = None
    total: int | None = None
    valid_rows: int | None = None
    errors: list[dict[str, Any]] | None = None


class DatasetOut(Output):
    id: str
    name: str
    content_hash: str
    created_at: datetime
    created_by: str
    snapshot: dict[str, Any] | None = None


class ExperimentOut(Output):
    id: str
    name: str
    trigger_event_id: str | None
    base_plan_version_id: str | None
    dataset_id: str | None
    candidate_pool_hash: str | None
    solver_modes: list[str]
    status: str
    created_by: str
    created_at: datetime
    runs: list[dict[str, Any]] | None = None


class FrontStop(Output):
    orderId: str
    eta: str
    locked: bool


class FrontRoute(Output):
    vehicleId: str
    vehicleColorIndex: int | None = None
    stops: list[FrontStop]
    distanceKm: float
    durationMinutes: float
    startAt: datetime | None = None
    endAt: datetime | None = None
    remainingFrom: datetime | None = None
    remainingDurationMinutes: float | None = None
    geometry: list[tuple[float, float]] | None = None


class FrontPlan(Output):
    version: int
    baseVersion: int
    createdAt: datetime
    routes: list[FrontRoute]
    validated: bool
    source: Literal["api"]
    changedAssignments: int


class FrontRunConfig(Output):
    warmStart: bool = False
    purpose: Literal["planning", "experiment"]
    datasetId: str | None = None
    mode: Literal["classical", "qaoa_statevector", "qaoa_noisy_simulator", "qpu"]
    changeBudget: int
    seconds: int
    qubits: int
    shots: int
    p: int
    date: date
    distributionStartTime: str | None = None


class FrontRunEvent(Output):
    status: str
    at: datetime
    message: str


class FrontRun(Output):
    id: str
    status: str
    mode: str
    baseVersion: int
    createdAt: datetime
    config: FrontRunConfig
    events: list[FrontRunEvent]
    diagnostics: list[str]
    elapsedSeconds: float
    metrics: dict[str, Any] = {}
    result: FrontPlan | None = None


class FrontOrder(Output):
    city: str = ""
    id: str
    externalId: str
    customer: str
    address: str
    district: str
    lat: float
    lng: float
    weightKg: float
    volumeM3: float
    serviceMinutes: float
    windowStart: str
    windowEnd: str
    date: date
    status: Literal["pending", "planned", "loaded", "delivered", "cancelled", "unserviceable"]
    locationVerified: bool
    packageLocation: str
    priority: Literal["normal", "high"]


class FrontVehicle(Output):
    deleted: bool = False
    id: str
    plate: str
    name: str
    driver: str
    capacityKg: float
    capacityM3: float
    shiftStart: str
    shiftEnd: str
    available: bool
    color: str


class FrontActivity(Output):
    id: str
    title: str
    detail: str
    at: datetime
    type: str
    vehicleId: str | None = None
    eventType: str | None = None
    planVersion: int | None = None


class FrontSettings(Output):
    organization: str
    depotName: str
    depotAddress: str
    depotLat: float
    depotLng: float
    defaultBudget: int
    defaultMode: str
    notifications: bool


class FrontState(Output):
    schemaVersion: Literal[1]
    revision: int
    orders: list[FrontOrder]
    vehicles: list[FrontVehicle]
    plan: FrontPlan
    draft: FrontPlan | None
    runs: list[FrontRun]
    activity: list[FrontActivity]
    settings: FrontSettings


class ErrorBody(Output):
    code: str
    message: str
    details: dict[str, Any]


class ErrorOut(Output):
    error: ErrorBody
    detail: str
