from datetime import date
from uuid import UUID

from .. import clock
from ..db import Database
from ..exceptions import DuplicatePlate, VehicleNotFound
from ..repositories import reservations, vehicles
from ..schemas import AvailabilityOut, VehicleIn, VehicleOut, VehicleStatusOut
from .rules import check_range


class VehicleService:
    def __init__(self, db: Database):
        self._db = db

    def register(self, data: VehicleIn) -> VehicleOut:
        with self._db.transaction() as conn:
            row = vehicles.insert(conn, data.plate.upper(), data.make, data.model)
            if row is None:
                raise DuplicatePlate()
        return VehicleOut.model_validate(row)

    def get(self, vehicle_id: UUID) -> VehicleOut:
        with self._db.transaction() as conn:
            row = vehicles.get(conn, vehicle_id)
        if row is None:
            raise VehicleNotFound()
        return VehicleOut.model_validate(row)

    def set_status(self, vehicle_id: UUID, status: str) -> VehicleStatusOut:
        with self._db.transaction() as conn:
            # The update locks the row, so it cannot interleave with a booking.
            row = vehicles.update_status(conn, vehicle_id, status)
            if row is None:
                raise VehicleNotFound()
            # Existing bookings are kept and reported so that staff can follow up.
            affected = (
                reservations.active_ids_ending_after(conn, vehicle_id, clock.today())
                if status == "maintenance"
                else []
            )
        return VehicleStatusOut(**row, affected_reservation_ids=affected)

    def availability(self, vehicle_id: UUID, start: date, end: date) -> AvailabilityOut:
        """Advisory only: the answer can be stale by the time the client books."""
        check_range(start, end)
        with self._db.transaction() as conn:
            vehicle = vehicles.get(conn, vehicle_id)
            if vehicle is None:
                raise VehicleNotFound()
            reason = None
            if start < clock.today():
                reason = "start_date_in_past"
            elif vehicle["status"] == "maintenance":
                reason = "vehicle_under_maintenance"
            elif reservations.has_overlap(conn, vehicle_id, start, end):
                reason = "already_reserved"
        return AvailabilityOut(available=reason is None, reason=reason)
