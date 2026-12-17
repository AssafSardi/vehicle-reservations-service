import uuid

import pytest

from .conftest import day, new_vehicle, reserve


def code(response) -> str:
    return response.json()["error"]["code"]


@pytest.mark.parametrize(
    "start,end",
    [(10, 15), (9, 11), (14, 20), (11, 13), (8, 20)],
    ids=["identical", "overlaps-start", "overlaps-end", "inside", "contains"],
)
def test_overlap_is_rejected(client, start, end):
    vehicle = new_vehicle(client)
    assert reserve(client, vehicle).status_code == 201
    r = reserve(client, vehicle, start, end, customer="cust-2")
    assert (r.status_code, code(r)) == (409, "vehicle_unavailable")


def test_non_overlapping_and_adjacent_ranges_succeed(client):
    vehicle = new_vehicle(client)
    for start, end in [(10, 15), (15, 18), (5, 10), (30, 31)]:
        assert reserve(client, vehicle, start, end).status_code == 201


def test_same_dates_on_another_vehicle_succeed(client):
    assert reserve(client, new_vehicle(client)).status_code == 201
    assert reserve(client, new_vehicle(client)).status_code == 201


@pytest.mark.parametrize(
    "start,end,expected",
    [(10, 10, "invalid_date_range"), (15, 10, "invalid_date_range"),
     (-1, 3, "start_date_in_past")],
)
def test_invalid_dates(client, start, end, expected):
    r = reserve(client, new_vehicle(client), start, end)
    assert (r.status_code, code(r)) == (422, expected)


def test_malformed_input_is_rejected_without_echoing_it(client):
    r = client.post(
        "/reservations",
        headers={"Idempotency-Key": "abcdefgh"},
        json={"vehicle_id": "x", "customer_id": "jane@example.com",
              "start_date": "2030-02-30", "end_date": "soon"},
    )
    assert (r.status_code, code(r)) == (422, "invalid_input")
    assert "jane@example.com" not in r.text


def test_idempotency_key_is_required(client):
    r = client.post("/reservations", json={
        "vehicle_id": new_vehicle(client), "customer_id": "c",
        "start_date": day(1), "end_date": day(2)})
    assert (r.status_code, code(r)) == (422, "invalid_input")


def test_unknown_ids(client):
    missing = str(uuid.uuid4())
    assert code(reserve(client, missing)) == "vehicle_not_found"
    assert client.get(f"/vehicles/{missing}").status_code == 404
    assert client.get(f"/reservations/{missing}").status_code == 404
    assert client.post(f"/reservations/{missing}/cancel").status_code == 404


def test_register_and_retrieve_vehicle_and_reject_duplicate_plate(client):
    body = {"plate": "12-345-67", "make": "Mazda", "model": "3"}
    created = client.post("/vehicles", json=body)
    assert created.status_code == 201
    assert client.get(f"/vehicles/{created.json()['id']}").json() == created.json()
    assert code(client.post("/vehicles", json=body)) == "duplicate_plate"


def test_maintenance_blocks_new_but_keeps_existing(client):
    vehicle = new_vehicle(client)
    existing = reserve(client, vehicle).json()

    changed = client.put(f"/vehicles/{vehicle}/status", json={"status": "maintenance"})
    assert changed.json()["affected_reservation_ids"] == [existing["id"]]
    assert client.get(f"/reservations/{existing['id']}").json()["status"] == "active"

    assert code(reserve(client, vehicle, 30, 32)) == "vehicle_under_maintenance"
    availability = client.get(
        f"/vehicles/{vehicle}/availability",
        params={"start_date": day(30), "end_date": day(32)}).json()
    assert availability == {"available": False, "reason": "vehicle_under_maintenance"}

    client.put(f"/vehicles/{vehicle}/status", json={"status": "available"})
    assert reserve(client, vehicle, 30, 32).status_code == 201


def test_cancel_frees_the_slot_and_cannot_be_repeated(client):
    vehicle = new_vehicle(client)
    reservation = reserve(client, vehicle).json()
    url = f"/reservations/{reservation['id']}"

    def available():
        return client.get(
            f"/vehicles/{vehicle}/availability",
            params={"start_date": day(10), "end_date": day(15)}).json()["available"]

    assert not available()
    assert client.post(f"{url}/cancel").json()["status"] == "cancelled"
    assert client.get(url).json()["status"] == "cancelled"
    assert available()
    assert code(client.post(f"{url}/cancel")) == "already_cancelled"
    assert reserve(client, vehicle, customer="cust-2").status_code == 201


def test_started_reservation_cannot_be_cancelled(client, db):
    reservation = reserve(client, new_vehicle(client)).json()
    db.execute("UPDATE reservations SET start_date = %s WHERE id = %s",
               (day(-1), reservation["id"]))
    r = client.post(f"/reservations/{reservation['id']}/cancel")
    assert (r.status_code, code(r)) == (409, "reservation_already_started")


def test_logs_do_not_contain_customer_data(client, caplog):
    vehicle = new_vehicle(client)
    with caplog.at_level("INFO", logger="rental"):
        reserve(client, vehicle, customer="SECRET-customer", key="SECRET-key-123")
        reserve(client, vehicle, customer="SECRET-customer")
    assert "reservation_created" in caplog.text
    assert "vehicle_unavailable" in caplog.text
    assert "SECRET" not in caplog.text
