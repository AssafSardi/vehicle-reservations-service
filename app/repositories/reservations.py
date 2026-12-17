"""SQL for reservations and their audit events. Callers own the transaction."""

from datetime import date
from uuid import UUID

from psycopg import Connection, errors

from ..exceptions import VehicleUnavailable


def insert(
    conn: Connection, vehicle_id: UUID, customer_id: str, start: date, end: date
) -> dict:
    try:
        return conn.execute(
            "INSERT INTO reservations (vehicle_id, customer_id, start_date, end_date) "
            "VALUES (%s, %s, %s, %s) RETURNING *",
            (vehicle_id, customer_id, start, end),
        ).fetchone()
    except errors.ExclusionViolation:
        raise VehicleUnavailable() from None


def get(conn: Connection, reservation_id: UUID) -> dict | None:
    return conn.execute(
        "SELECT * FROM reservations WHERE id = %s", (reservation_id,)
    ).fetchone()


def lock(conn: Connection, reservation_id: UUID) -> dict | None:
    return conn.execute(
        "SELECT * FROM reservations WHERE id = %s FOR UPDATE", (reservation_id,)
    ).fetchone()


def mark_cancelled(conn: Connection, reservation_id: UUID) -> dict:
    return conn.execute(
        "UPDATE reservations SET status = 'cancelled', cancelled_at = now() "
        "WHERE id = %s RETURNING *",
        (reservation_id,),
    ).fetchone()


def add_event(conn: Connection, reservation_id: UUID, event: str) -> None:
    conn.execute(
        "INSERT INTO reservation_events (reservation_id, event) VALUES (%s, %s)",
        (reservation_id, event),
    )


def has_overlap(conn: Connection, vehicle_id: UUID, start: date, end: date) -> bool:
    return conn.execute(
        "SELECT 1 FROM reservations WHERE vehicle_id = %s AND status = 'active' "
        "AND daterange(start_date, end_date, '[)') && daterange(%s, %s, '[)') LIMIT 1",
        (vehicle_id, start, end),
    ).fetchone() is not None


def active_ids_ending_after(conn: Connection, vehicle_id: UUID, day: date) -> list[UUID]:
    rows = conn.execute(
        "SELECT id FROM reservations WHERE vehicle_id = %s AND status = 'active' "
        "AND end_date > %s ORDER BY start_date",
        (vehicle_id, day),
    ).fetchall()
    return [r["id"] for r in rows]
