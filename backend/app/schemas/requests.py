from datetime import date, datetime, time
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator, field_validator
from app.domain.enums import Role, SolverMode, RunKind


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, allow_inf_nan=False)


class Location(Strict):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class Login(Strict):
    email: EmailStr | None = None
    username: str | None = None
    password: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def identity(self):
        if bool(self.email) == bool(self.username):
            raise ValueError("E-posta veya kullanıcı adı alanlarından birini belirtin.")
        return self


class Registration(Strict):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    requested_role: Literal["admin", "driver"]
    org_id: UUID | None = None


class RegistrationApproval(Strict):
    role: Role | Literal["admin", "driver"] | None = None
    vehicle_id: UUID | None = None


class RegistrationRejection(Strict):
    reason: str | None = Field(default=None, max_length=500)


class EmailRequest(Strict):
    email: EmailStr


class TokenRequest(Strict):
    token: str = Field(min_length=10, max_length=1024)


class ResetPassword(TokenRequest):
    new_password: str = Field(min_length=12, max_length=128)


class ProfilePatch(Strict):
    name: str = Field(min_length=2, max_length=100)


class UserCreate(Strict):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9._-]+$")
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr | None = None
    password: str = Field(min_length=12, max_length=128)
    role: Role
    is_active: bool = True


class UserPatch(Strict):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    name: str | None = Field(default=None, min_length=2, max_length=100)
    email: EmailStr | None = None
    role: Role | Literal["admin", "driver"] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=128)
    status: Literal["active", "invited", "disabled"] | None = None
    vehicleId: str | None = None
    id: str | None = None
    orgId: str | None = None
    orgName: str | None = None


class UserInvitation(Strict):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    role: Literal["admin", "driver"]
    status: Literal["active", "invited", "disabled"] = "invited"
    vehicleId: str | None = None
    id: str | None = None
    orgId: str | None = None
    orgName: str | None = None


class DepotInput(Strict):
    name: str = Field(min_length=2, max_length=100)
    address_text: str = Field(min_length=5, max_length=250)
    location: Location
    open_time: time = time(8)
    close_time: time = time(18)
    loading_time_s: int = Field(default=600, ge=0, le=7200)

    @model_validator(mode="after")
    def hours(self):
        if self.open_time >= self.close_time:
            raise ValueError("Depo açılışı kapanıştan önce olmalı.")
        return self


class CanonicalVehicle(Strict):
    code: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=100)
    capacity_weight_g: int = Field(gt=0, le=100000000)
    capacity_volume_cm3: int = Field(gt=0, le=1000000000)
    cost_per_km: float = Field(default=1, ge=0)
    fixed_cost: float = Field(default=0, ge=0)
    shift_start: time = time(8)
    shift_end: time = time(18)
    driver_user_id: UUID | None = None
    is_active: bool = True

    @model_validator(mode="after")
    def shifts(self):
        if self.shift_start >= self.shift_end:
            raise ValueError("Vardiya başlangıcı bitişten önce olmalı.")
        return self


class VehiclePatch(Strict):
    code: str | None = Field(default=None, min_length=2, max_length=64)
    name: str | None = Field(default=None, min_length=2, max_length=100)
    capacity_weight_g: int | None = Field(default=None, gt=0, le=100000000)
    capacity_volume_cm3: int | None = Field(default=None, gt=0, le=1000000000)
    cost_per_km: float | None = Field(default=None, ge=0)
    fixed_cost: float | None = Field(default=None, ge=0)
    shift_start: time | None = None
    shift_end: time | None = None
    driver_user_id: UUID | None = None
    is_active: bool | None = None


class FrontendVehicle(Strict):
    id: str | None = None
    plate: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=100)
    driver: str = Field(min_length=2, max_length=100)
    capacityKg: float = Field(gt=0, le=100000)
    capacityM3: float = Field(gt=0, le=1000)
    shiftStart: time = time(8)  # stored for compatibility; no longer limits planning
    shiftEnd: time = time(18)
    available: bool = True
    color: str = Field(default="#168b70", pattern=r"^#[0-9a-fA-F]{6}$")


class CanonicalOrder(Strict):
    city: str = Field(default="", max_length=80)
    district: str = Field(default="", max_length=80)
    external_id: str = Field(pattern=r"^[0-9]{12}$")
    customer_name: str = Field(min_length=2, max_length=100)
    address_text: str = Field(min_length=5, max_length=250)
    location: Location
    weight_g: int = Field(gt=0, le=100000000)
    volume_cm3: int = Field(gt=0, le=1000000000)
    service_time_s: int = Field(default=300, ge=0, le=14400)
    ready_at: datetime | None = None
    window_start: datetime
    window_end: datetime

    @field_validator("ready_at", "window_start", "window_end")
    @classmethod
    def timezone_required(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Saat dilimi belirtilmeli.")
        return value

    @model_validator(mode="after")
    def windows(self):
        if self.window_start >= self.window_end or (self.ready_at and self.ready_at > self.window_end):
            raise ValueError("Teslimat zaman aralığı geçersiz.")
        return self


class OrderPatch(Strict):
    city: str | None = Field(default=None, max_length=80)
    district: str | None = Field(default=None, max_length=80)
    external_id: str | None = Field(default=None, pattern=r"^[0-9]{12}$")
    customer_name: str | None = Field(default=None, min_length=2, max_length=100)
    address_text: str | None = Field(default=None, min_length=5, max_length=250)
    location: Location | None = None
    weight_g: int | None = Field(default=None, gt=0)
    volume_cm3: int | None = Field(default=None, gt=0)
    service_time_s: int | None = Field(default=None, ge=0)
    ready_at: datetime | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None

    @field_validator("ready_at", "window_start", "window_end")
    @classmethod
    def aware_times(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Saat dilimi gerekli.")
        return value

    @model_validator(mode="after")
    def required_values(self):
        if any(getattr(self, key) is None for key in self.model_fields_set if key != "ready_at"):
            raise ValueError("Zorunlu alan boşaltılamaz.")
        return self


class FrontendOrder(Strict):
    city: str = Field(min_length=2, max_length=80)
    id: str | None = None
    externalId: str = Field(pattern=r"^[0-9]{12}$")
    customer: str = Field(min_length=2, max_length=100)
    address: str = Field(min_length=5, max_length=250)
    district: str = Field(min_length=2, max_length=80)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    weightKg: float = Field(gt=0, le=100000)
    volumeM3: float = Field(gt=0, le=1000)
    serviceMinutes: int = Field(ge=1, le=240)
    windowStart: time
    windowEnd: time
    date: date
    locationVerified: bool
    priority: Literal["normal", "high"]
    status: Literal["pending"] = "pending"
    packageLocation: Literal["depot"] = "depot"


class ImportOrders(Strict):
    orders: list[FrontendOrder] = Field(min_length=1, max_length=500)


class CanonicalSettings(Strict):
    default_change_budget: int = Field(default=2, ge=0, le=1000)
    max_qubits: int = Field(default=16, ge=1, le=16)
    max_total_shots: int = Field(default=45056, ge=1024, le=10000000)
    osrm_enabled: bool = True
    osrm_base_url: str = "https://router.project-osrm.org"
    road_factor: float = Field(default=1.3, ge=1, le=2)
    avg_speed_kmh: float = Field(default=30, ge=5, le=90)


class FrontendSettings(Strict):
    organization: str = Field(min_length=2, max_length=100)
    depotName: str = Field(min_length=2, max_length=100)
    depotAddress: str = Field(min_length=5, max_length=250)
    depotLat: float = Field(ge=-90, le=90)
    depotLng: float = Field(ge=-180, le=180)
    defaultBudget: int = Field(ge=0, le=1000)
    defaultMode: Literal["classical", "qaoa_statevector", "qaoa_noisy_simulator", "qpu"]
    notifications: bool


class NewOrderPayload(Strict):
    order: CanonicalOrder


class CancelPayload(Strict):
    order_id: UUID
    reason: str | None = Field(default=None, max_length=500)


class DelayPayload(Strict):
    vehicle_id: UUID
    delay_s: int = Field(ge=60, le=14400)
    reason: str | None = Field(default=None, max_length=500)
    location: Location | None = None


class CanonicalEvent(Strict):
    type: Literal["NEW_ORDER", "CANCEL_ORDER", "VEHICLE_DELAY"]
    payload: dict[str, Any]
    occurred_at: datetime
    base_plan_version_id: UUID | None = None

    @model_validator(mode="after")
    def payload_type(self):
        {"NEW_ORDER": NewOrderPayload, "CANCEL_ORDER": CancelPayload, "VEHICLE_DELAY": DelayPayload}[
            self.type
        ].model_validate(self.payload)
        if self.occurred_at.tzinfo is None:
            raise ValueError("Saat dilimi belirtilmeli.")
        return self


class FrontendEvent(Strict):
    event_id: str = Field(min_length=1, max_length=100)
    type: Literal["ORDER_CANCELLED", "ORDER_DELIVERED", "VEHICLE_DEPARTED", "VEHICLE_DELAYED"]
    order_id: UUID | None = None
    vehicle_id: UUID | None = None
    delay_minutes: int | None = Field(default=None, ge=1, le=240)
    occurred_at: datetime | None = None

    @model_validator(mode="after")
    def required_reference(self):
        if self.type in {"ORDER_CANCELLED", "ORDER_DELIVERED"}:
            if not self.order_id or self.vehicle_id or self.delay_minutes is not None:
                raise ValueError("Yalnız sipariş kimliği gerekli.")
        else:
            if not self.vehicle_id or self.order_id:
                raise ValueError("Yalnız araç kimliği gerekli.")
            if self.type == "VEHICLE_DELAYED" and self.delay_minutes is None:
                raise ValueError("Gecikme süresi gerekli.")
            if self.type == "VEHICLE_DEPARTED" and self.delay_minutes is not None:
                raise ValueError("Yola çıkış gecikme süresi içeremez.")
        if self.occurred_at and self.occurred_at.tzinfo is None:
            raise ValueError("Saat dilimi gerekli.")
        return self


class QuantumConfig(Strict):
    backend: Literal["statevector", "shots", "noisy", "qpu"] = "shots"
    p: int = Field(default=2, ge=1, le=3)
    warm_start: bool = False
    shots: int = Field(default=1024, ge=128, le=1000000)
    final_shots: int = Field(default=4096, ge=128, le=1000000)
    restarts: int = Field(default=1, ge=1, le=4)
    maxiter: int = Field(default=30, ge=8, le=150)
    seed: int = Field(default=11, ge=0, le=2147483647)


class PlanningSelection(Strict):
    vehicle_ids: list[UUID] | None = Field(default=None, exclude_if=lambda ids: ids is None)
    order_ids: list[UUID] | None = Field(default=None, exclude_if=lambda ids: ids is None)

    @field_validator("vehicle_ids", "order_ids")
    @classmethod
    def unique_ids(cls, value):
        if value is not None:
            if len(value) != len(set(value)):
                raise ValueError("Seçilen kimlikler tekil olmalı.")
            return sorted(value)
        return value


class RunCreate(PlanningSelection):
    kind: RunKind
    solver_mode: SolverMode
    base_plan_version_id: UUID | None = None
    trigger_event_id: UUID | None = None
    change_budget: int | None = Field(default=None, ge=0, le=1000)
    quantum_config: QuantumConfig | None = None
    # Optional here for API compatibility; the screen always sends it. "HH:MM" (Europe/Istanbul).
    distribution_start_time: time | None = None

    @model_validator(mode="after")
    def compatible(self):
        if self.kind == RunKind.INITIAL_PLAN:
            if self.base_plan_version_id or self.trigger_event_id:
                raise ValueError("İlk plan temel plan veya yeniden planlama olayı içeremez.")
            if self.solver_mode not in {SolverMode.PYVRP, SolverMode.QAOA}:
                raise ValueError("İlk plan için PYVRP veya QAOA seçin.")
        elif self.solver_mode == SolverMode.PYVRP:
            raise ValueError("PYVRP yalnız başlangıç planında kullanılabilir.")
        if self.kind == RunKind.REPLAN and (not self.base_plan_version_id or not self.trigger_event_id):
            raise ValueError("Yeniden planlama için temel sürüm ve olay gerekli.")
        if (self.solver_mode == SolverMode.QAOA) != bool(self.quantum_config):
            raise ValueError("QAOA için kuantum ayarları gerekli.")
        return self


class ComputeBudget(Strict):
    wall_clock_seconds: int = Field(default=0, ge=0)
    max_logical_qubits: int = Field(default=16, ge=1, le=16)
    max_total_shots: int = Field(default=45056, ge=1024, le=10000000)


class Stability(Strict):
    reference_plan_version: int = Field(ge=0)
    max_changed_existing_assignments: int = Field(ge=0, le=1000)


class QaoaOptions(Strict):
    p: int = Field(default=2, ge=1, le=3)
    warm_start: bool = False


class FrontendRun(PlanningSelection):
    base_plan_version: int = Field(ge=0)
    snapshot_id: str
    solver_mode: Literal["classical", "qaoa_statevector", "qaoa_noisy_simulator", "qpu"]
    stability: Stability
    compute_budget: ComputeBudget
    qaoa: QaoaOptions
    date: date
    # Required: the time deliveries start. The moment the plan is made is never used as the start.
    distribution_start_time: time


class ExperimentRun(Strict):
    dataset_id: UUID
    solver_mode: Literal["classical", "qaoa_statevector", "qaoa_noisy_simulator", "qpu"]
    compute_budget: ComputeBudget
    qaoa: QaoaOptions


class ExperimentCreate(Strict):
    name: str = Field(min_length=2, max_length=150)
    trigger_event_id: UUID | None = None
    base_plan_version_id: UUID | None = None
    dataset_id: UUID | None = None
    solver_modes: list[SolverMode] = Field(min_length=1, max_length=4)
    change_budget: int = Field(default=2, ge=0, le=1000)
    quantum_configs: list[QuantumConfig] = Field(default_factory=list, max_length=8)
    seeds: list[int] = Field(default=[11], min_length=1, max_length=10)

    @field_validator("seeds")
    @classmethod
    def valid_seeds(cls, value):
        if any(seed < 0 or seed > 2147483647 for seed in value):
            raise ValueError("Rastgelelik tohumu aralık dışında.")
        return value

    @model_validator(mode="after")
    def validate_modes(self):
        if SolverMode.PYVRP in self.solver_modes or len(set(self.solver_modes)) != len(self.solver_modes):
            raise ValueError("Deney yöntemleri tekil olmalı; PYVRP başlangıç planına aittir.")
        if SolverMode.QAOA in self.solver_modes and not self.quantum_configs:
            raise ValueError("QAOA ayarları gerekli.")
        if not self.dataset_id and not (self.base_plan_version_id and self.trigger_event_id):
            raise ValueError("Veri kümesi veya temel plan ve olay gerekli.")
        return self


class Publish(Strict):
    expected_active_version: int | str | None = None
    base_plan_version: int | None = None


class Reject(Strict):
    reason: str | None = Field(default=None, max_length=500)


class MoveStop(Strict):
    vehicle_id: UUID
    from_index: int = Field(ge=0)
    to_index: int = Field(ge=0)


class Delivered(Strict):
    delivered_at: datetime | None = None


class DriverDelay(Strict):
    delay_s: int = Field(ge=60, le=14400)
    reason: str | None = Field(default=None, max_length=500)
    location: Location | None = None


class DatasetCreate(Strict):
    name: str = Field(min_length=2, max_length=150)
    snapshot: dict[str, Any]


class ChangePassword(Strict):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
