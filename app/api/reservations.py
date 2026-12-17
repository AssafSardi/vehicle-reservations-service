from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Response

from ..logger import log
from ..schemas import ReservationIn, ReservationOut
from .dependencies import ReservationServiceDep

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", status_code=201, response_model=ReservationOut)
def create_reservation(
    data: ReservationIn,
    response: Response,
    service: ReservationServiceDep,
    idempotency_key: Annotated[str, Header(min_length=8, max_length=128)],
):
    result, replayed = service.create(data, idempotency_key)
    if replayed:
        response.headers["Idempotent-Replayed"] = "true"
    log.info(
        "%s reservation_id=%s vehicle_id=%s",
        "reservation_replayed" if replayed else "reservation_created",
        result.id, result.vehicle_id,
    )
    return result


@router.get("/{reservation_id}", response_model=ReservationOut)
def get_reservation(reservation_id: UUID, service: ReservationServiceDep):
    return service.get(reservation_id)


@router.post("/{reservation_id}/cancel", response_model=ReservationOut)
def cancel_reservation(reservation_id: UUID, service: ReservationServiceDep):
    result = service.cancel(reservation_id)
    log.info("reservation_cancelled reservation_id=%s", reservation_id)
    return result
