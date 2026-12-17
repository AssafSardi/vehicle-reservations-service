"""SQL for vehicles. Callers own the transaction."""

from uuid import UUID

from psycopg import Connection


def insert(conn: Connection, plate: str, make: str, model: str) -> dict | None:
    """None if the plate is taken."""
    return conn.execute(
        "INSERT INTO vehicles (plate, make, model) VALUES (%s, %s, %s) "
        "ON CONFLICT (plate) DO NOTHING RETURNING *",
        (plate, make, model),
    ).fetchone()


def get(conn: Connection, vehicle_id: UUID) -> dict | None:
    return conn.execute("SELECT * FROM vehicles WHERE id = %s", (vehicle_id,)).fetchone()


def lock(conn: Connection, vehicle_id: UUID) -> dict | None:
    """Lock the row until the transaction ends."""
    return conn.execute(
        "SELECT * FROM vehicles WHERE id = %s FOR NO KEY UPDATE", (vehicle_id,)
    ).fetchone()


def update_status(conn: Connection, vehicle_id: UUID, status: str) -> dict | None:
    return conn.execute(
        "UPDATE vehicles SET status = %s WHERE id = %s RETURNING *", (status, vehicle_id)
    ).fetchone()
