from datetime import date

from app import clock

from .conftest import count, day, new_vehicle, reserve

KEY = "retry-key-0001"


def test_retry_returns_the_original_and_creates_nothing(client, db):
    vehicle = new_vehicle(client)
    first = reserve(client, vehicle, key=KEY)
    retry = reserve(client, vehicle, key=KEY)

    assert (first.status_code, retry.status_code) == (201, 201)
    assert retry.json() == first.json()
    assert retry.headers["Idempotent-Replayed"] == "true"
    assert count(db, "reservations") == 1
    assert count(db, "reservation_events") == 1


def test_key_reused_with_different_payload(client, db):
    vehicle = new_vehicle(client)
    reserve(client, vehicle, 10, 15, key=KEY)
    r = reserve(client, vehicle, 20, 25, key=KEY)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "idempotency_key_reused"
    assert count(db, "reservations") == 1


def test_keys_are_scoped_per_customer(client):
    assert reserve(client, new_vehicle(client), key=KEY, customer="a").status_code == 201
    assert reserve(client, new_vehicle(client), key=KEY, customer="b").status_code == 201


def test_rejected_request_does_not_consume_the_key(client):
    vehicle = new_vehicle(client)
    client.put(f"/vehicles/{vehicle}/status", json={"status": "maintenance"})
    assert reserve(client, vehicle, key=KEY).status_code == 409
    client.put(f"/vehicles/{vehicle}/status", json={"status": "available"})
    assert reserve(client, vehicle, key=KEY).status_code == 201


def test_replay_works_after_the_start_date_has_passed(client, db, monkeypatch):
    vehicle = new_vehicle(client)
    first = reserve(client, vehicle, 0, 2, key=KEY)
    original = (day(0), day(2))
    tomorrow = date.fromisoformat(day(1))
    monkeypatch.setattr(clock, "today", lambda: tomorrow)
    retry = client.post("/reservations", headers={"Idempotency-Key": KEY}, json={
        "vehicle_id": vehicle, "customer_id": "cust-1",
        "start_date": original[0], "end_date": original[1]})
    assert retry.json() == first.json()


def test_expired_key_is_treated_as_new(client, db):
    vehicle = new_vehicle(client)
    reserve(client, vehicle, 10, 15, key=KEY)
    db.execute("UPDATE idempotency_keys SET created_at = now() - interval '25 hours'")
    r = reserve(client, vehicle, 20, 25, key=KEY)
    assert r.status_code == 201
    assert "Idempotent-Replayed" not in r.headers
    assert count(db, "reservations") == 2
