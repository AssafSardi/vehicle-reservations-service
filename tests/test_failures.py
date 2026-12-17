"""Failures are injected inside PostgreSQL with triggers: no mocks."""

from contextlib import contextmanager

import pytest

from .conftest import count, new_vehicle, reserve

KEY = "failure-key-01"
RAISE = "RAISE EXCEPTION 'injected failure';"
KILL = "PERFORM pg_terminate_backend(pg_backend_pid()); PERFORM pg_sleep(1);"


@contextmanager
def broken(db, table: str, event: str, body: str = RAISE, deferred: bool = False):
    db.execute(
        f"CREATE OR REPLACE FUNCTION inject() RETURNS trigger LANGUAGE plpgsql "
        f"AS $$ BEGIN {body} RETURN NEW; END $$"
    )
    kind = "CONSTRAINT TRIGGER" if deferred else "TRIGGER"
    timing = "DEFERRABLE INITIALLY DEFERRED" if deferred else ""
    db.execute(
        f"CREATE {kind} injected AFTER {event} ON {table} {timing} "
        f"FOR EACH ROW EXECUTE FUNCTION inject()"
    )
    try:
        yield
    finally:
        db.execute(f"DROP TRIGGER injected ON {table}")


def assert_nothing_written(db):
    for table in ("reservations", "reservation_events", "idempotency_keys"):
        assert count(db, table) == 0, table


@pytest.mark.parametrize(
    "failure",
    [
        dict(table="reservations", event="INSERT"),
        dict(table="reservation_events", event="INSERT"),
        dict(table="idempotency_keys", event="UPDATE"),  # the last statement
        dict(table="reservations", event="INSERT", deferred=True),  # at COMMIT
        dict(table="reservation_events", event="INSERT", body=KILL),  # connection lost
    ],
    ids=["insert", "audit-event", "store-response", "commit", "connection-lost"],
)
def test_failed_creation_leaves_nothing_and_can_be_retried(client, db, failure):
    vehicle = new_vehicle(client)
    with broken(db, **failure):
        r = reserve(client, vehicle, key=KEY)
        assert r.status_code in (500, 503)
        assert "injected" not in r.text
        assert_nothing_written(db)

    retry = reserve(client, vehicle, key=KEY)
    assert retry.status_code == 201
    assert count(db, "reservations") == 1


def test_failed_cancellation_keeps_the_reservation_active(client, db):
    reservation = reserve(client, new_vehicle(client)).json()
    url = f"/reservations/{reservation['id']}"
    with broken(db, "reservation_events", "INSERT"):
        assert client.post(f"{url}/cancel").status_code == 500
    assert client.get(url).json()["status"] == "active"
    assert count(db, "reservation_events") == 1
