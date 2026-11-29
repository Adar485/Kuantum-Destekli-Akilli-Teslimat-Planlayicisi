"""Typed research inputs; free-form fields and nested customer records are rejected."""

from typing import Literal
from pydantic import Field, AwareDatetime
from .requests import Strict, Location


class DatasetStop(Strict):
    sequence: int = Field(ge=0)
    stop_type: Literal["DEPOT_START", "DELIVERY", "DEPOT_RETURN"]
    order_id: str | None
    location: Location
    arrival_at: AwareDatetime
    service_start_at: AwareDatetime
    departure_at: AwareDatetime
    load_weight_after_g: int = Field(ge=0)
    load_volume_after_cm3: int = Field(ge=0)
    is_locked: bool = False
    delivered_at: AwareDatetime | None = None


class DatasetRoute(Strict):
    vehicle_id: str
    wave_no: int = Field(ge=1)
    start_at: AwareDatetime
    end_at: AwareDatetime
    distance_m: int = Field(ge=0)
    duration_s: int = Field(ge=0)
    load_weight_g: int = Field(ge=0)
    load_volume_cm3: int = Field(ge=0)
    stops: list[DatasetStop] = Field(min_length=2, max_length=202)
