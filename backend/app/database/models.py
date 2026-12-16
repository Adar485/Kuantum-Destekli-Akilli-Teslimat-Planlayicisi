from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Identity as SQLIdentity,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    cast,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship, declared_attr, column_property
from geoalchemy2 import Geography, Geometry
from .base import Base, uid, utcnow
from app.domain.enums import Role, OrderStatus, PlanStatus, RunStatus, SolverMode, RunKind


def enum(kind):
    return Enum(
        kind,
        native_enum=False,
        create_constraint=True,
        name=kind.__name__.lower(),
        values_callable=lambda values: [value.value for value in values],
    )


def fk(table, nullable=False, **kwargs):
    return mapped_column(UUID(as_uuid=False), ForeignKey(table + ".id", **kwargs), nullable=nullable)


def checks(*values):
    return tuple(CheckConstraint(expr, name=name) for name, expr in values)


def tenant(*values):
    return (UniqueConstraint("org_id", "id"), *values)


def same_org(column, table, **kwargs):
    return ForeignKeyConstraint(["org_id", column], [table + ".org_id", table + ".id"], **kwargs)


class Record:
    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=uid)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )


class Tenant:
    org_id: Mapped[str] = fk("organizations")


class Located:
    location: Mapped[Any] = mapped_column(Geography("POINT", srid=4326), nullable=False)

    @declared_attr
    def lat(cls):
        return column_property(func.ST_Y(cast(cls.location, Geometry("POINT", srid=4326))))

    @declared_attr
    def lng(cls):
        return column_property(func.ST_X(cast(cls.location, Geometry("POINT", srid=4326))))


class Organization(Record, Base):
    __tablename__ = "organizations"
    name: Mapped[str] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(default=0, server_default="0")
    memberships: Mapped[list["Membership"]] = relationship(back_populates="organization")


class User(Record, Base):
    __tablename__ = "users"
    username: Mapped[str] = mapped_column(String(40), unique=True)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str | None] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(enum(Role))
    is_active: Mapped[bool] = mapped_column(default=False, server_default="false")
    email_verified: Mapped[bool] = mapped_column(default=True, server_default="true")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    memberships: Mapped[list["Membership"]] = relationship(back_populates="user")
    __table_args__ = checks(
        ("username_lower", "username = lower(username)"), ("email_lower", "email = lower(email)")
    )


class Membership(Record, Tenant, Base):
    __tablename__ = "memberships"
    user_id: Mapped[str] = fk("users")
    role: Mapped[Role] = mapped_column(enum(Role))
    status: Mapped[str] = mapped_column(default="invited")
    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")
    __table_args__ = tenant(
        UniqueConstraint("org_id", "user_id"),
        CheckConstraint("status IN ('active','invited','disabled')", name="status"),
    )


class RegistrationRequest(Record, Tenant, Base):
    __tablename__ = "registration_requests"
    user_id: Mapped[str] = fk("users")
    requested_role: Mapped[Role] = mapped_column(enum(Role))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    resolved_role: Mapped[str | None] = mapped_column(String(6))
    reviewed_by: Mapped[str | None] = fk("users", nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    __table_args__ = tenant(
        UniqueConstraint("org_id", "user_id"),
        ForeignKeyConstraint(["org_id", "reviewed_by"], ["memberships.org_id", "memberships.user_id"]),
        CheckConstraint("status IN ('pending_email','pending','approved','rejected')", name="status"),
        CheckConstraint("resolved_role IS NULL OR resolved_role IN ('ADMIN','DRIVER')", name="resolved_role"),
        CheckConstraint(
            "(status IN ('pending_email','pending') AND reviewed_by IS NULL AND reviewed_at IS NULL AND resolved_role IS NULL AND rejection_reason IS NULL) OR "
            "(status='approved' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND resolved_role IS NOT NULL AND rejection_reason IS NULL) OR "
            "(status='rejected' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND resolved_role IS NULL)",
            name="decision",
        ),
        Index("ix_registration_requests_queue", "org_id", "status", "created_at"),
        Index("ix_registration_requests_user", "user_id"),
    )


class AuthSession(Record, Base):
    __tablename__ = "auth_sessions"
    user_id: Mapped[str] = fk("users")
    org_id: Mapped[str] = fk("organizations")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(["org_id", "user_id"], ["memberships.org_id", "memberships.user_id"]),
    )


class ActionToken(Record, Base):
    __tablename__ = "action_tokens"
    user_id: Mapped[str] = fk("users")
    org_id: Mapped[str | None] = fk("organizations", nullable=True)
    purpose: Mapped[str] = mapped_column()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = checks(("purpose", "purpose IN ('verify','reset','invite')"))


class MailOutbox(Record, Base):
    __tablename__ = "mail_outbox"
    token_id: Mapped[str] = fk("action_tokens")
    status: Mapped[str] = mapped_column(default="pending")
    attempts: Mapped[int] = mapped_column(default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class LoginAttempt(Record, Base):
    __tablename__ = "login_attempts"
    key_hash: Mapped[str] = mapped_column(String(64), index=True)
    succeeded: Mapped[bool] = mapped_column(default=False)


class Depot(Record, Tenant, Located, Base):
    __tablename__ = "depots"
    name: Mapped[str] = mapped_column(Text)
    address_text: Mapped[str] = mapped_column(Text)
    open_time: Mapped[time] = mapped_column(default=time(8))
    close_time: Mapped[time] = mapped_column(default=time(18))
    loading_time_s: Mapped[int] = mapped_column(default=600)
    __table_args__ = tenant(
        UniqueConstraint("org_id"),
        *checks(("hours", "open_time < close_time"), ("loading_time", "loading_time_s >= 0")),
    )


class Vehicle(Record, Tenant, Base):
    __tablename__ = "vehicles"
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(Text)
    driver_name: Mapped[str] = mapped_column(Text, default="")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    driver_user_id: Mapped[str | None] = fk("users", nullable=True)
    capacity_weight_g: Mapped[int] = mapped_column(Integer)
    capacity_volume_cm3: Mapped[int] = mapped_column(Integer)
    cost_per_km: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("1"))
    fixed_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    shift_start: Mapped[time] = mapped_column(default=time(8))
    shift_end: Mapped[time] = mapped_column(default=time(18))
    is_active: Mapped[bool] = mapped_column(default=True)
    color: Mapped[str] = mapped_column(String(7), default="#168b70")
    __table_args__ = tenant(
        UniqueConstraint("org_id", "code"),
        UniqueConstraint("org_id", "driver_user_id"),
        ForeignKeyConstraint(["org_id", "driver_user_id"], ["memberships.org_id", "memberships.user_id"]),
        *checks(
            ("capacity_weight", "capacity_weight_g > 0"),
            ("capacity_volume", "capacity_volume_cm3 > 0"),
            ("costs", "cost_per_km >= 0 AND fixed_cost >= 0"),
            ("shift", "shift_start < shift_end"),
        ),
    )


class Order(Record, Tenant, Located, Base):
    __tablename__ = "orders"
    external_id: Mapped[str] = mapped_column(String(64))
    customer_name: Mapped[str] = mapped_column(Text)
    address_text: Mapped[str] = mapped_column(Text)
    district: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(Text, default="", server_default="")
    weight_g: Mapped[int] = mapped_column(Integer)
    volume_cm3: Mapped[int] = mapped_column(Integer)
    service_time_s: Mapped[int] = mapped_column(default=300)
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    window_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[OrderStatus] = mapped_column(enum(OrderStatus), default=OrderStatus.PENDING)
    location_verified: Mapped[bool] = mapped_column(default=False)
    priority: Mapped[str] = mapped_column(default="normal")
    loaded_vehicle_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    __table_args__ = tenant(
        UniqueConstraint("org_id", "external_id"),
        same_org("loaded_vehicle_id", "vehicles"),
        *checks(
            ("weight", "weight_g > 0"),
            ("volume", "volume_cm3 > 0"),
            ("service", "service_time_s >= 0"),
            ("window", "window_start < window_end"),
            ("ready", "ready_at IS NULL OR ready_at <= window_end"),
        ),
        Index("ix_orders_status_window", "org_id", "status", "window_start"),
    )


class PlanVersion(Record, Tenant, Base):
    __tablename__ = "plan_versions"
    version_no: Mapped[int] = mapped_column(Integer, SQLIdentity(), unique=True)
    status: Mapped[PlanStatus] = mapped_column(enum(PlanStatus), default=PlanStatus.DRAFT)
    parent_version_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    source_run_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), unique=True)
    plan_date: Mapped[date] = mapped_column(Date)
    base_revision: Mapped[int] = mapped_column(default=0)
    total_distance_m: Mapped[int] = mapped_column(default=0)
    total_duration_s: Mapped[int] = mapped_column(default=0)
    total_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    changed_assignments: Mapped[int] = mapped_column(default=0)
    created_by: Mapped[str] = fk("users")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    routes: Mapped[list["Route"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="Route.wave_no"
    )
    __table_args__ = tenant(
        same_org("parent_version_id", "plan_versions"),
        same_org("source_run_id", "optimization_runs", use_alter=True, name="fk_plan_source_run"),
        *checks(
            ("parent_not_self", "parent_version_id IS NULL OR parent_version_id <> id"),
            (
                "totals",
                "total_distance_m >= 0 AND total_duration_s >= 0 AND total_cost >= 0 AND changed_assignments >= 0",
            ),
            ("published_time", "status NOT IN ('PUBLISHED','SUPERSEDED') OR published_at IS NOT NULL"),
        ),
        Index(
            "ux_plan_versions_single_published",
            "org_id",
            "plan_date",
            unique=True,
            postgresql_where=text("status = 'PUBLISHED'"),
        ),
        Index("ix_plan_versions_date", "org_id", "plan_date", "created_at"),
    )


class Route(Record, Tenant, Base):
    __tablename__ = "routes"
    plan_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    vehicle_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    wave_no: Mapped[int] = mapped_column(default=1)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    distance_m: Mapped[int] = mapped_column(default=0)
    duration_s: Mapped[int] = mapped_column(default=0)
    geometry: Mapped[Any | None] = mapped_column(Geography("LINESTRING", srid=4326))
    geometry_json = column_property(func.ST_AsGeoJSON(cast(geometry, Geometry("LINESTRING", srid=4326))))
    load_weight_g: Mapped[int] = mapped_column(default=0)
    load_volume_cm3: Mapped[int] = mapped_column(default=0)
    plan: Mapped[PlanVersion] = relationship(
        back_populates="routes", foreign_keys="Route.plan_version_id,Route.org_id", overlaps="routes"
    )
    stops: Mapped[list["RouteStop"]] = relationship(
        back_populates="route",
        cascade="all, delete-orphan",
        order_by="RouteStop.sequence",
        overlaps="plan,routes",
    )
    __table_args__ = tenant(
        same_org("plan_version_id", "plan_versions", ondelete="CASCADE"),
        same_org("vehicle_id", "vehicles"),
        UniqueConstraint("plan_version_id", "vehicle_id", "wave_no"),
        *checks(
            ("wave", "wave_no >= 1"),
            ("time", "start_at <= end_at"),
            (
                "nonnegative",
                "distance_m >= 0 AND duration_s >= 0 AND load_weight_g >= 0 AND load_volume_cm3 >= 0",
            ),
        ),
    )


class RouteStop(Record, Tenant, Located, Base):
    __tablename__ = "route_stops"
    route_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    sequence: Mapped[int] = mapped_column()
    stop_type: Mapped[str] = mapped_column()
    order_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    arrival_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    service_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    departure_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    load_weight_after_g: Mapped[int] = mapped_column(default=0)
    load_volume_after_cm3: Mapped[int] = mapped_column(default=0)
    is_locked: Mapped[bool] = mapped_column(default=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    route: Mapped[Route] = relationship(
        back_populates="stops", foreign_keys="RouteStop.org_id,RouteStop.route_id", overlaps="plan,routes"
    )
    __table_args__ = tenant(
        same_org("route_id", "routes", ondelete="CASCADE"),
        same_org("order_id", "orders"),
        UniqueConstraint("route_id", "sequence"),
        *checks(
            ("sequence", "sequence >= 0"),
            ("stop_type", "stop_type IN ('DEPOT_START','DELIVERY','DEPOT_RETURN')"),
            ("order_type", "(stop_type = 'DELIVERY') = (order_id IS NOT NULL)"),
            ("time", "arrival_at <= service_start_at AND service_start_at <= departure_at"),
            ("loads", "load_weight_after_g >= 0 AND load_volume_after_cm3 >= 0"),
            ("delivered", "delivered_at IS NULL OR stop_type = 'DELIVERY'"),
        ),
    )


class VehicleState(Record, Tenant, Located, Base):
    __tablename__ = "vehicle_states"
    vehicle_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(default="AT_DEPOT")
    delay_s: Mapped[int] = mapped_column(default=0)
    current_route_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    next_stop_sequence: Mapped[int | None] = mapped_column()
    __table_args__ = tenant(
        same_org("vehicle_id", "vehicles"),
        same_org("current_route_id", "routes"),
        *checks(
            ("status", "status IN ('AT_DEPOT','EN_ROUTE','DELAYED','OFF_DUTY')"), ("delay", "delay_s >= 0")
        ),
        Index("ix_vehicle_states_vehicle_time", "org_id", "vehicle_id", "recorded_at"),
    )


class Event(Record, Tenant, Base):
    __tablename__ = "events"
    type: Mapped[str] = mapped_column()
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sequence: Mapped[int] = mapped_column(BigInteger, SQLIdentity(), unique=True)
    client_event_id: Mapped[str | None] = mapped_column(String(100))
    base_plan_version_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    handled_run_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    created_by: Mapped[str] = fk("users")
    __table_args__ = tenant(
        same_org("base_plan_version_id", "plan_versions"),
        same_org("handled_run_id", "optimization_runs", use_alter=True, name="fk_event_handled_run"),
        UniqueConstraint("org_id", "client_event_id"),
        *checks(
            (
                "type",
                "type IN ('NEW_ORDER','CANCEL_ORDER','VEHICLE_DELAY','VEHICLE_DEPARTED','ORDER_DELIVERED','PLAN_REQUESTED')",
            ),
            ("payload_object", "jsonb_typeof(payload) = 'object'"),
        ),
        Index("ix_events_unhandled", "org_id", "sequence", postgresql_where=text("handled_run_id IS NULL")),
    )


class Dataset(Record, Tenant, Base):
    __tablename__ = "datasets"
    name: Mapped[str] = mapped_column(Text)
    snapshot: Mapped[dict] = mapped_column(JSONB)
    content_hash: Mapped[str] = mapped_column(String(64))
    created_by: Mapped[str] = fk("users")
    __table_args__ = tenant()


class Experiment(Record, Tenant, Base):
    __tablename__ = "experiments"
    name: Mapped[str] = mapped_column(Text)
    trigger_event_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    base_plan_version_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    dataset_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    candidate_pool_hash: Mapped[str | None] = mapped_column(String(64))
    solver_modes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    status: Mapped[str] = mapped_column(default="QUEUED")
    created_by: Mapped[str] = fk("users")
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = tenant(
        same_org("trigger_event_id", "events"),
        same_org("base_plan_version_id", "plan_versions"),
        same_org("dataset_id", "datasets"),
        *checks(
            ("modes", "cardinality(solver_modes) >= 1"),
            ("status", "status IN ('QUEUED','RUNNING','COMPLETED','FAILED')"),
        ),
    )


class OptimizationRun(Record, Tenant, Base):
    __tablename__ = "optimization_runs"
    kind: Mapped[RunKind] = mapped_column(enum(RunKind))
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    solver_mode: Mapped[SolverMode] = mapped_column(enum(SolverMode))
    status: Mapped[RunStatus] = mapped_column(enum(RunStatus), default=RunStatus.QUEUED)
    outcome: Mapped[str | None] = mapped_column()
    base_plan_version_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    result_plan_version_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), unique=True)
    trigger_event_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    experiment_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    dataset_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    change_budget: Mapped[int | None] = mapped_column()
    quantum_config: Mapped[dict | None] = mapped_column(JSONB)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    snapshot: Mapped[dict | None] = mapped_column(JSONB)
    snapshot_hash: Mapped[str | None] = mapped_column(String(64))
    base_revision: Mapped[int] = mapped_column(default=0)
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    timing: Mapped[dict] = mapped_column(JSONB, default=dict)
    error_code: Mapped[str | None] = mapped_column()
    error_message: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = fk("users")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_id: Mapped[str | None] = mapped_column()
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = tenant(
        same_org("base_plan_version_id", "plan_versions"),
        same_org("result_plan_version_id", "plan_versions", use_alter=True, name="fk_run_result_plan"),
        same_org("trigger_event_id", "events"),
        same_org("experiment_id", "experiments"),
        same_org("dataset_id", "datasets"),
        *checks(
            ("outcome", "(status = 'COMPLETED') = (outcome IS NOT NULL)"),
            (
                "outcome_values",
                # ORDERS_DEFERRED is legacy: never written any more, kept so old rows and the DB constraint stay valid.
                "outcome IS NULL OR outcome IN ('IMPROVED','NO_IMPROVEMENT','NO_FEASIBLE_SELECTION','ORDERS_DEFERRED')",
            ),
            ("budget", "change_budget IS NULL OR change_budget >= 0"),
            (
                "kind_solver",
                "(kind = 'INITIAL_PLAN' AND solver_mode IN ('PYVRP','QAOA')) OR (kind = 'REPLAN' AND solver_mode <> 'PYVRP')",
            ),
            ("finished", "finished_at IS NULL OR started_at IS NULL OR finished_at >= started_at"),
        ),
        Index("ix_runs_queue", "status", "created_at", postgresql_where=text("status = 'QUEUED'")),
    )


class PatchPool(Record, Tenant, Base):
    __tablename__ = "patch_pools"
    experiment_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False), unique=True)
    content_hash: Mapped[str] = mapped_column(String(64))
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = tenant(same_org("experiment_id", "experiments"))


class CandidatePatch(Record, Tenant, Base):
    __tablename__ = "candidate_patches"
    run_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    patch_index: Mapped[int] = mapped_column()
    affected_vehicle_ids: Mapped[list[str]] = mapped_column(ARRAY(UUID(as_uuid=False)))
    covered_new_order_ids: Mapped[list[str]] = mapped_column(ARRAY(UUID(as_uuid=False)), default=list)
    routes: Mapped[list] = mapped_column(JSONB)
    delta_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    changed_assignments: Mapped[int] = mapped_column()
    is_feasible: Mapped[bool] = mapped_column()
    violations: Mapped[list] = mapped_column(JSONB, default=list)
    generator: Mapped[str] = mapped_column()
    __table_args__ = tenant(
        same_org("run_id", "optimization_runs", ondelete="CASCADE"),
        UniqueConstraint("run_id", "patch_index"),
        *checks(
            ("index", "patch_index >= 0"),
            ("vehicles", "cardinality(affected_vehicle_ids) >= 1"),
            ("changes", "changed_assignments >= 0"),
            ("feasible", "NOT is_feasible OR violations = '[]'::jsonb"),
        ),
    )


class QuantumExecution(Record, Tenant, Base):
    __tablename__ = "quantum_executions"
    run_id: Mapped[str] = mapped_column(UUID(as_uuid=False), unique=True)
    backend: Mapped[str] = mapped_column()
    n_qubits: Mapped[int] = mapped_column()
    p: Mapped[int] = mapped_column()
    warm_start: Mapped[bool] = mapped_column(default=False)
    shots_per_eval: Mapped[int | None] = mapped_column()
    final_shots: Mapped[int] = mapped_column()
    optimizer: Mapped[str] = mapped_column(default="COBYLA")
    n_evaluations: Mapped[int] = mapped_column(default=0)
    optimal_params: Mapped[list[float]] = mapped_column(ARRAY(Float), default=list)
    best_energy: Mapped[float | None] = mapped_column()
    qubo: Mapped[dict] = mapped_column(JSONB)
    bit_order: Mapped[list[str]] = mapped_column(ARRAY(Text))
    counts: Mapped[dict] = mapped_column(JSONB, default=dict)
    prob_optimal: Mapped[float | None] = mapped_column()
    raw_feasible_rate: Mapped[float | None] = mapped_column()
    timing: Mapped[dict] = mapped_column(JSONB, default=dict)
    seed: Mapped[int | None] = mapped_column()
    provider_job_id: Mapped[str | None] = mapped_column()
    __table_args__ = tenant(
        same_org("run_id", "optimization_runs", ondelete="CASCADE"),
        *checks(
            ("backend", "backend IN ('statevector','shots','noisy','qpu')"),
            ("qubits", "n_qubits BETWEEN 1 AND 16"),
            ("layers", "p BETWEEN 1 AND 3"),
            ("params", "cardinality(optimal_params) = 2*p"),
            ("bit_order", "cardinality(bit_order) = n_qubits"),
            ("shots", "final_shots > 0"),
            ("feasible_rate", "raw_feasible_rate IS NULL OR raw_feasible_rate BETWEEN 0 AND 1"),
            ("optimal_rate", "prob_optimal IS NULL OR prob_optimal BETWEEN 0 AND 1"),
        ),
    )


class TravelMatrix(Record, Tenant, Base):
    __tablename__ = "travel_matrices"
    provider: Mapped[str] = mapped_column()
    locations_hash: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column()
    distances_m: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    durations_s: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    __table_args__ = tenant(
        UniqueConstraint("org_id", "provider", "locations_hash"),
        *checks(
            ("provider", "provider IN ('OSRM','FALLBACK_POSTGIS')"),
            ("size", "size > 0"),
            ("dimensions", "cardinality(distances_m) = size*size AND cardinality(durations_s) = size*size"),
        ),
    )


class SystemSettings(Record, Tenant, Base):
    __tablename__ = "system_settings"
    default_change_budget: Mapped[int] = mapped_column(default=2)
    max_qubits: Mapped[int] = mapped_column(default=16)
    max_total_shots: Mapped[int] = mapped_column(default=45056)
    default_mode: Mapped[str] = mapped_column(default="classical")
    osrm_enabled: Mapped[bool] = mapped_column(default=True)
    osrm_base_url: Mapped[str] = mapped_column(default="https://router.project-osrm.org")
    road_factor: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("1.30"))
    avg_speed_kmh: Mapped[Decimal] = mapped_column(Numeric(5, 1), default=Decimal("30"))
    notifications: Mapped[bool] = mapped_column(default=True)
    updated_by: Mapped[str | None] = fk("users", nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    __table_args__ = tenant(
        UniqueConstraint("org_id"),
        *checks(
            ("budget", "default_change_budget >= 0"),
            ("qubits", "max_qubits BETWEEN 1 AND 16"),
            ("shots", "max_total_shots > 0"),
            ("road_factor", "road_factor >= 1"),
            ("speed", "avg_speed_kmh > 0"),
        ),
    )


class AuditLog(Record, Tenant, Base):
    __tablename__ = "audit_logs"
    user_id: Mapped[str | None] = fk("users", nullable=True)
    action: Mapped[str] = mapped_column()
    entity_type: Mapped[str | None] = mapped_column()
    entity_id: Mapped[str | None] = mapped_column(UUID(as_uuid=False))
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    __table_args__ = tenant()


class IdempotencyRecord(Record, Tenant, Base):
    __tablename__ = "idempotency_records"
    user_id: Mapped[str] = fk("users")
    key: Mapped[str] = mapped_column(String(100))
    path: Mapped[str] = mapped_column()
    body_hash: Mapped[str] = mapped_column(String(64))
    response: Mapped[dict | list | None] = mapped_column(JSONB)
    status_code: Mapped[int | None] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = tenant(UniqueConstraint("org_id", "user_id", "path", "key"))


class RunEvent(Record, Tenant, Base):
    __tablename__ = "run_events"
    run_id: Mapped[str] = mapped_column(UUID(as_uuid=False))
    sequence: Mapped[int] = mapped_column(BigInteger, SQLIdentity(), unique=True)
    status: Mapped[RunStatus] = mapped_column(enum(RunStatus))
    message: Mapped[str] = mapped_column(Text)
    __table_args__ = tenant(same_org("run_id", "optimization_runs", ondelete="CASCADE"))
