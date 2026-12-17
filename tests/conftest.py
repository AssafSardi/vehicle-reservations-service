"""Tests run a real uvicorn server against a real PostgreSQL database."""

import os
import socket
import threading
import time
import uuid
from datetime import timedelta

import httpx
import psycopg
import pytest
import uvicorn

TEST_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://rental:rental@localhost:5432/rental_test"
)
# The tests TRUNCATE tables: refuse to run against a non-test database.
if not psycopg.conninfo.conninfo_to_dict(TEST_URL)["dbname"].endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must name a database ending in _test")
os.environ["DATABASE_URL"] = TEST_URL

from app.main import app  # noqa: E402
from app.clock import today  # noqa: E402


@pytest.fixture(scope="session")
def server():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not srv.started:
        if time.time() > deadline or not thread.is_alive():
            raise RuntimeError("server did not start; is PostgreSQL running?")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    srv.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def db(server):
    with psycopg.connect(TEST_URL, autocommit=True) as conn:
        conn.execute(
            "TRUNCATE vehicles, reservations, reservation_events, idempotency_keys CASCADE"
        )
        yield conn


@pytest.fixture
def client(server, db):
    with httpx.Client(base_url=server, timeout=20) as c:
        yield c


def day(offset: int) -> str:
    """A date relative to today, so the tests never go stale."""
    return (today() + timedelta(days=offset)).isoformat()


def new_vehicle(client) -> str:
    r = client.post(
        "/vehicles",
        json={"plate": uuid.uuid4().hex[:10], "make": "Toyota", "model": "Corolla"},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def reserve(client, vehicle_id, start=10, end=15, key=None, customer="cust-1"):
    return client.post(
        "/reservations",
        headers={"Idempotency-Key": key or uuid.uuid4().hex},
        json={
            "vehicle_id": vehicle_id,
            "customer_id": customer,
            "start_date": day(start),
            "end_date": day(end),
        },
    )


def count(db, table: str) -> int:
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
