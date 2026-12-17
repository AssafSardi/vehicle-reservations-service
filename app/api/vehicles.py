from datetime import date
from uuid import UUID

from fastapi import APIRouter

from ..logger import log
from ..schemas import AvailabilityOut, VehicleIn, VehicleOut, VehicleStatusIn, VehicleStatusOut
from .dependencies import VehicleServiceDep

router = APIRouter(prefix="/vehicles", tags=["vehicles"])


@router.post("", status_code=201, response_model=VehicleOut)
def register_vehicle(data: VehicleIn, service: VehicleServiceDep):
    vehicle = service.register(data)
    log.info("vehicle_registered vehicle_id=%s", vehicle.id)
    return vehicle


@router.get("/{vehicle_id}", response_model=VehicleOut)
def get_vehicle(vehicle_id: UUID, service: VehicleServiceDep):
    return service.get(vehicle_id)


@router.put("/{vehicle_id}/status", response_model=VehicleStatusOut)
def set_vehicle_status(vehicle_id: UUID, data: VehicleStatusIn, service: VehicleServiceDep):
    result = service.set_status(vehicle_id, data.status)
    log.info(
        "vehicle_status_changed vehicle_id=%s status=%s affected_reservations=%d",
        vehicle_id, data.status, len(result.affected_reservation_ids),
    )
    return result


@router.get("/{vehicle_id}/availability", response_model=AvailabilityOut)
def availability(
    vehicle_id: UUID, start_date: date, end_date: date, service: VehicleServiceDep
):
    return service.availability(vehicle_id, start_date, end_date)
