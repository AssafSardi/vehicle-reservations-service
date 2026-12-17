from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class VehicleIn(Input):
    plate: str = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9 -]+$")
    make: str = Field(min_length=1, max_length=50, pattern=r"^[^\x00]+$")
    model: str = Field(min_length=1, max_length=50, pattern=r"^[^\x00]+$")


class VehicleStatusIn(Input):
    status: Literal["available", "maintenance"]


class ReservationIn(Input):
    vehicle_id: UUID
    # An opaque id from the company's customer system, not a name or e-mail.
    customer_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    start_date: date
    end_date: date


class VehicleOut(BaseModel):
    id: UUID
    plate: str
    make: str
    model: str
    status: Literal["available", "maintenance"]


class VehicleStatusOut(VehicleOut):
    affected_reservation_ids: list[UUID]


class AvailabilityOut(BaseModel):
    available: bool
    reason: Literal[
        "start_date_in_past", "vehicle_under_maintenance", "already_reserved"
    ] | None


class ReservationOut(BaseModel):
    id: UUID
    vehicle_id: UUID
    customer_id: str
    start_date: date
    end_date: date
    status: Literal["active", "cancelled"]
