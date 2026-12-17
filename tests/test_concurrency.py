"""Overlap is forced, not hoped for.

A separate connection locks the vehicle row, the requests are fired, and the
lock is released only after PostgreSQL reports all of them blocked. Every run
therefore has all requests in flight at the same moment.
"""

import time
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from .conftest import TEST_URL, count, day, new_vehicle, reserve

N = 8  # below the pool size (10), so every request holds a connection


def wait_for_blocked(db, expected: int):
    deadline = time.time() + 4  # shorter than lock_timeout
    while time.time() < deadline:
        blocked = db.execute(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
        ).fetchone()[0]
        if blocked >= expected:
            return
        time.sleep(0.02)
    pytest.fail(f"expected {expected} blocked sessions")


def fire_while_locked(db, vehicle_id: str, calls):
    with ThreadPoolExecutor(len(calls)) as pool:
        with psycopg.connect(TEST_URL) as blocker:
            blocker.execute("SELECT 1 FROM vehicles WHERE id = %s FOR UPDATE", (vehicle_id,))
            futures = [pool.submit(call) for call in calls]
            wait_for_blocked(db, len(calls))
        # leaving the block commits and releases the lock
        return [f.result() for f in futures]


@pytest.mark.parametrize("attempt", range(3))
def test_only_one_of_many_overlapping_requests_wins(client, db, attempt):
    vehicle = new_vehicle(client)
    calls = [
        lambda i=i: reserve(client, vehicle, 10 + i, 20 + i, customer=f"c{i}")
        for i in range(N)  # different dates, all overlapping each other
    ]
    statuses = sorted(r.status_code for r in fire_while_locked(db, vehicle, calls))
    assert statuses == [201] + [409] * (N - 1)
    assert count(db, "reservations") == 1
    assert count(db, "reservation_events") == 1
    assert count(db, "idempotency_keys") == 1


def test_concurrent_retries_with_one_key_create_one_reservation(client, db):
    vehicle = new_vehicle(client)
    calls = [lambda: reserve(client, vehicle, key="same-key-0001") for _ in range(N)]
    # One request waits for the vehicle; the rest wait for its idempotency key.
    responses = fire_while_locked(db, vehicle, calls)
    assert [r.status_code for r in responses] == [201] * N
    assert len({r.json()["id"] for r in responses}) == 1
    assert sum("Idempotent-Replayed" in r.headers for r in responses) == N - 1
    assert count(db, "reservations") == 1


def test_maintenance_change_in_progress_blocks_booking(client, db):
    vehicle = new_vehicle(client)
    with ThreadPoolExecutor(1) as pool:
        with psycopg.connect(TEST_URL) as staff:
            staff.execute("UPDATE vehicles SET status = 'maintenance' WHERE id = %s", (vehicle,))
            future = pool.submit(reserve, client, vehicle)
            wait_for_blocked(db, 1)
        response = future.result()
    assert response.json()["error"]["code"] == "vehicle_under_maintenance"
    assert count(db, "reservations") == 0


def test_database_constraint_holds_without_the_application(client, db):
    """Two raw transactions, no row lock and no availability check."""
    vehicle = new_vehicle(client)
    insert = (
        "INSERT INTO reservations (vehicle_id, customer_id, start_date, end_date) "
        "VALUES (%s, 'raw', %s, %s)"
    )
    with ThreadPoolExecutor(1) as pool, psycopg.connect(TEST_URL) as second:
        with psycopg.connect(TEST_URL) as first:
            first.execute(insert, (vehicle, day(10), day(15)))  # not yet committed
            future = pool.submit(second.execute, insert, (vehicle, day(12), day(18)))
            wait_for_blocked(db, 1)
        with pytest.raises(psycopg.errors.ExclusionViolation):
            future.result()
    assert count(db, "reservations") == 1
