# Vehicle reservations service

FastAPI + PostgreSQL 16, plain SQL through psycopg 3 (no ORM).

## Setup

You need Git, Python 3.12 (the version tested) and Docker with Compose
(Docker Desktop on Windows/macOS).

Start PostgreSQL (creates the `rental` and `rental_test` databases):

```bash
docker compose up -d --wait
```

Create and activate a virtual environment (macOS/Linux):

```bash
python3 -m venv .venv
source .venv/bin/activate
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, then `.venv\Scripts\Activate.ps1`.

Install the dependencies and start the service:

```bash
python -m pip install -r requirements-dev.txt
uvicorn app.main:app
```

The service runs at http://127.0.0.1:8000, with interactive docs at `/docs`.

The schema is created at startup. `docker compose down -v` deletes all data.

**Port 5432 already in use?** Change the mapping in `docker-compose.yml` to
`127.0.0.1:5433:5432`, then set `DATABASE_URL` and `TEST_DATABASE_URL` to use 5433.

| Variable | Default |
|---|---|
| `DATABASE_URL` | `postgresql://rental:rental@localhost:5432/rental` |
| `TEST_DATABASE_URL` | `postgresql://rental:rental@localhost:5432/rental_test` |
| `DB_POOL_SIZE` | `10` (the concurrency tests need at least 8) |

## Structure

```
app/api/            routers, dependency wiring, HTTP error mapping
app/services/       business rules and transaction boundaries
app/repositories/   all request-handling SQL
app/schemas.py      request and response models
app/exceptions.py   business errors, independent of HTTP
app/db.py           connection pool, transactions, schema setup
```

Calls go one way: router, then service, then repository. Services open the
transaction and pass the connection down, so one transaction can span several
repositories. The health check is the one route that queries the database directly.

## Tests

```bash
pytest -v
```

The tests start a real server on a free port and use the `rental_test` database,
which they truncate. They refuse to run against a database not ending in `_test`.
The database user needs permission to create triggers (used to inject failures).

| File | Covers |
|---|---|
| `test_rules.py` | overlap, adjacency, dates, maintenance, cancellation, errors, log privacy |
| `test_idempotency.py` | retries, key reuse, scope, expiry |
| `test_concurrency.py` | simultaneous requests, forced to overlap using a held lock |
| `test_failures.py` | failed statement, failed commit, lost connection, then retry |

## API

```bash
curl -X POST localhost:8000/vehicles -H 'Content-Type: application/json' \
  -d '{"plate":"12-345-67","make":"Toyota","model":"Corolla"}'

curl -X POST localhost:8000/reservations -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: 4f9c2a1e-demo-0001' \
  -d '{"vehicle_id":"<VEHICLE_ID>","customer_id":"cust-42","start_date":"2027-03-01","end_date":"2027-03-05"}'

curl 'localhost:8000/vehicles/<VEHICLE_ID>/availability?start_date=2027-03-01&end_date=2027-03-05'
curl localhost:8000/reservations/<RESERVATION_ID>
curl -X POST localhost:8000/reservations/<RESERVATION_ID>/cancel
curl -X PUT localhost:8000/vehicles/<VEHICLE_ID>/status \
  -H 'Content-Type: application/json' -d '{"status":"maintenance"}'
curl localhost:8000/vehicles/<VEHICLE_ID>
```

These are bash commands. On Windows use Git Bash, or the `/docs` page.

Errors have the form `{"error": {"code": "...", "message": "..."}}`.

| Status | Codes |
|---|---|
| 404 | `vehicle_not_found`, `reservation_not_found` |
| 409 | `vehicle_unavailable`, `vehicle_under_maintenance`, `already_cancelled`, `reservation_already_started`, `duplicate_plate` |
| 422 | `invalid_input`, `invalid_date_range`, `start_date_in_past`, `idempotency_key_reused` |
| 500 / 503 | `internal_error`, `temporarily_unavailable` (retry with the same key) |

## Rules and assumptions

- **Dates are half-open, `[start, end)`.** A rental ending on the 5th does not
  clash with one starting on the 5th. Consequence: there is no same-day
  turnaround buffer for cleaning.
- Dates have no time of day. "Today" is UTC, which may differ from the branch's
  local date around midnight.
- A reservation cannot start in the past. There is no maximum length or booking horizon.
- **Maintenance** blocks all new reservations, for any date, because it has no
  end date. Existing reservations stay active; the status change returns their
  ids so staff can act. Cancelling them is still allowed.
- **Cancellation** is allowed up to and including the start date. It frees the
  slot immediately. Cancelling twice returns 409 `already_cancelled`, which a
  client retrying a cancel can treat as success.
- **Availability** is advisory. Only creating a reservation guarantees the slot.
- **No authentication.** `customer_id` is trusted as sent.

## Idempotency

- `POST /reservations` requires an `Idempotency-Key` header (8-128 characters; use a UUID).
- Scope: `(customer_id, key)`.
- Same key and same payload: the original response (201) is returned with
  `Idempotent-Replayed: true`. It is a snapshot taken at creation, so it still
  says `active` if the reservation was cancelled later; `GET` gives the current state.
- Same key, different payload: 422 `idempotency_key_reused`.
- Only successful creations are stored. A rejected or failed request leaves the key unused.
- Retention: 24 hours. After that the key is treated as new. Delete expired rows
  daily with `python -m app.purge` (after the service has created the schema).
- Vehicle registration needs no key: the unique plate prevents duplicates,
  although a retry gets 409 rather than the original response.

## Transactions and failures

Each request is one transaction, committed before the response is sent.

- **Create:** key claim, vehicle lock, reservation, audit event and stored
  response commit together or not at all.
- **Cancel:** status change and audit event commit together.
- **Failure partway:** everything rolls back; the client gets 500 or 503.
- **Connection lost during commit:** the server cannot know the outcome. The
  client retries with the same key and gets either the original or a new, single
  reservation.

## Operations

Logs contain request ids, resource ids, status and error codes. They never
contain customer ids, idempotency keys, request bodies or database error text.
PostgreSQL's own logs can quote row values, so restrict access to them.

Signals to monitor (not implemented as a metrics endpoint):

1. Reservation attempts by outcome code. A jump in `vehicle_unavailable` may
   mean availability data shown to users is stale.
2. Rate of 500/503 by `sqlstate` (lock timeout, deadlock, connection loss).
3. p95/p99 latency of `POST /reservations`, and lock wait time in PostgreSQL.
4. Connection pool waiting requests and timeouts.
5. Idempotent replay and key-reuse rates, which point to client timeouts or bugs.


## AI Usage

Used Claude Code for the design, code, tests and documents in this repository.

### AI output verification done by me

- Reviewed all of the code.
- Manually tested the functional requirements through the API.
- Manually tested the non-functional requirements.
- Ran the automated test suite.
- Had a separate AI session, without the development conversation, review
  the code against the assignment requirements.