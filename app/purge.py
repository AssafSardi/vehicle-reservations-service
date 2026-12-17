"""Delete expired idempotency keys: python -m app.purge (run daily, e.g. from cron)."""

import psycopg

from .db import database_url
from .repositories.idempotency import delete_expired
from .services.reservations import IDEMPOTENCY_RETENTION_HOURS

if __name__ == "__main__":
    with psycopg.connect(database_url()) as conn:
        print(f"purged {delete_expired(conn, IDEMPOTENCY_RETENTION_HOURS)} expired idempotency keys")
