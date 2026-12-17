"""Business failures. They know nothing about HTTP; app/api/errors.py maps them."""


class DomainError(Exception):
    code: str
    message: str

    def __init__(self):
        super().__init__(self.message)


class NotFound(DomainError):
    pass


class Conflict(DomainError):
    pass


class Invalid(DomainError):
    pass


def _define(name: str, base: type, code: str, message: str) -> type[DomainError]:
    return type(name, (base,), {"code": code, "message": message})


VehicleNotFound = _define("VehicleNotFound", NotFound, "vehicle_not_found", "Vehicle not found.")
ReservationNotFound = _define(
    "ReservationNotFound", NotFound, "reservation_not_found", "Reservation not found.")
DuplicatePlate = _define(
    "DuplicatePlate", Conflict, "duplicate_plate", "A vehicle with this plate already exists.")
VehicleUnavailable = _define(
    "VehicleUnavailable", Conflict, "vehicle_unavailable",
    "Vehicle is already reserved for part of this period.")
VehicleUnderMaintenance = _define(
    "VehicleUnderMaintenance", Conflict, "vehicle_under_maintenance",
    "Vehicle is under maintenance.")
AlreadyCancelled = _define(
    "AlreadyCancelled", Conflict, "already_cancelled", "Reservation is already cancelled.")
ReservationAlreadyStarted = _define(
    "ReservationAlreadyStarted", Conflict, "reservation_already_started",
    "A started reservation cannot be cancelled.")
InvalidDateRange = _define(
    "InvalidDateRange", Invalid, "invalid_date_range", "end_date must be after start_date.")
StartDateInPast = _define(
    "StartDateInPast", Invalid, "start_date_in_past", "start_date cannot be in the past.")
IdempotencyKeyReused = _define(
    "IdempotencyKeyReused", Invalid, "idempotency_key_reused",
    "This Idempotency-Key was already used with a different request.")
