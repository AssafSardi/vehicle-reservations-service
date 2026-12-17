"""Reservation use cases. Each `with` block is one transaction boundary."""

import hashlib
import json
from uuid import UUID

from .. import clock
from ..db import Database
from ..exceptions import (
    AlreadyCancelled,
    IdempotencyKeyReused,
    ReservationAlreadyStarted,
    ReservationNotFound,
    StartDateInPast,
    VehicleNotFound,
    VehicleUnderMaintenance,
)
from ..repositories import idempotency, reservations, vehicles
from ..schemas import ReservationIn, ReservationOut
from .rules import check_range

IDEMPOTENCY_RETENTION_HOURS = 24


def _request_hash(data: ReservationIn) -> str:
    canonical = json.dumps(data.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


class ReservationService:
    def __init__(self, db: Database):
        self._db = db

    def create(self, data: ReservationIn, key: str) -> tuple[ReservationOut, bool]:
        """Returns (reservation, replayed).

        The key, the reservation and the audit event commit or roll back together.
        """
        request_hash = _request_hash(data)
        with self._db.transaction() as conn:
            # 1. Claim the key, or replay what it produced earlier.
            if not idempotency.claim(
                conn, data.customer_id, key, request_hash, IDEMPOTENCY_RETENTION_HOURS
            ):
                stored = idempotency.get(conn, data.customer_id, key)
                if stored["request_hash"] != request_hash:
                    raise IdempotencyKeyReused()
                return ReservationOut.model_validate(stored["response"]), True

            # 2. Validate after the replay check, so that a retry sent after
            #    midnight is not rejected for a start date now in the past.
            check_range(data.start_date, data.end_date)
            if data.start_date < clock.today():
                raise StartDateInPast()

            # 3. Lock the vehicle against other bookings and maintenance changes.
            vehicle = vehicles.lock(conn, data.vehicle_id)
            if vehicle is None:
                raise VehicleNotFound()
            if vehicle["status"] == "maintenance":
                raise VehicleUnderMaintenance()

            # 4. Insert. The database constraint decides whether the slot is free.
            row = reservations.insert(
                conn, data.vehicle_id, data.customer_id, data.start_date, data.end_date
            )
            reservations.add_event(conn, row["id"], "created")

            # 5. Store the response for future retries.
            result = ReservationOut.model_validate(row)
            idempotency.save_response(
                conn, data.customer_id, key, result.model_dump(mode="json")
            )
        # Reached only after a successful commit.
        return result, False

    def get(self, reservation_id: UUID) -> ReservationOut:
        with self._db.transaction() as conn:
            row = reservations.get(conn, reservation_id)
        if row is None:
            raise ReservationNotFound()
        return ReservationOut.model_validate(row)

    def cancel(self, reservation_id: UUID) -> ReservationOut:
        with self._db.transaction() as conn:
            row = reservations.lock(conn, reservation_id)
            if row is None:
                raise ReservationNotFound()
            if row["status"] == "cancelled":
                raise AlreadyCancelled()
            if row["start_date"] < clock.today():
                raise ReservationAlreadyStarted()
            row = reservations.mark_cancelled(conn, reservation_id)
            reservations.add_event(conn, reservation_id, "cancelled")
        return ReservationOut.model_validate(row)
