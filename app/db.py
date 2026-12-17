import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

DEFAULT_URL = "postgresql://rental:rental@localhost:5432/rental"


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_URL)


def init_schema(url: str) -> None:
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with psycopg.connect(url) as conn:
        # Stops several processes starting together from racing on CREATE.
        conn.execute("SELECT pg_advisory_xact_lock(727001)")
        conn.execute(sql)


def create_pool(url: str) -> ConnectionPool:
    return ConnectionPool(
        url,
        min_size=1,
        max_size=int(os.environ.get("DB_POOL_SIZE", "10")),
        timeout=5,
        # A request must never hang forever on a lock or a slow query.
        kwargs={
            "row_factory": dict_row,
            "client_encoding": "utf8",
            "options": "-c lock_timeout=5s -c statement_timeout=10s",
        },
        # Replace connections that died (e.g. database restart) before use.
        check=ConnectionPool.check_connection,
        open=False,
    )


class Database:
    def __init__(self, pool: ConnectionPool):
        self._pool = pool

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection]:
        """Commit when the block ends normally, roll back on any exception."""
        with self._pool.connection() as conn:
            with conn.transaction():
                yield conn
