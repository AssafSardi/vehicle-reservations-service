from typing import Annotated

from fastapi import Depends, Request

from ..db import Database
from ..services.reservations import ReservationService
from ..services.vehicles import VehicleService


def get_database(request: Request) -> Database:
    return request.app.state.db


DatabaseDep = Annotated[Database, Depends(get_database)]


def get_vehicle_service(db: DatabaseDep) -> VehicleService:
    return VehicleService(db)


def get_reservation_service(db: DatabaseDep) -> ReservationService:
    return ReservationService(db)


VehicleServiceDep = Annotated[VehicleService, Depends(get_vehicle_service)]
ReservationServiceDep = Annotated[ReservationService, Depends(get_reservation_service)]
