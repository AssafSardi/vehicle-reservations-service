"""SQL for idempotency keys. Callers own the transaction."""

from psycopg import Connection
from psycopg.types.json import Jsonb


def claim(
    conn: Connection, customer_id: str, key: str, request_hash: str, retention_hours: int
) -> bool:
    """Take the key if it is new or expired.

    Blocks while another uncommitted transaction holds the same key.
    """
    return conn.execute(
        """
        INSERT INTO idempotency_keys AS k (customer_id, key, request_hash)
        VALUES (%s, %s, %s)
        ON CONFLICT (customer_id, key) DO UPDATE
            SET request_hash = EXCLUDED.request_hash, response = NULL, created_at = now()
            WHERE k.created_at < now() - make_interval(hours => %s)
        RETURNING 1
        """,
        (customer_id, key, request_hash, retention_hours),
    ).fetchone() is not None


def get(conn: Connection, customer_id: str, key: str) -> dict:
    return conn.execute(
        "SELECT request_hash, response FROM idempotency_keys "
        "WHERE customer_id = %s AND key = %s",
        (customer_id, key),
    ).fetchone()


def save_response(conn: Connection, customer_id: str, key: str, response: dict) -> None:
    conn.execute(
        "UPDATE idempotency_keys SET response = %s WHERE customer_id = %s AND key = %s",
        (Jsonb(response), customer_id, key),
    )


def delete_expired(conn: Connection, retention_hours: int) -> int:
    return conn.execute(
        "DELETE FROM idempotency_keys WHERE created_at < now() - make_interval(hours => %s)",
        (retention_hours,),
    ).rowcount
