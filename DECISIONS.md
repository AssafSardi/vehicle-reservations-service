# Decisions

## 1. PostgreSQL enforces the no-overlap rule

An exclusion constraint on `(vehicle_id, daterange)` for active rows. It holds
for every writer, including scripts and future code paths. Creation also locks
the vehicle row (`FOR NO KEY UPDATE`), for two reasons: it serialises booking
with maintenance changes, which the constraint cannot see, and it queues
bookings of one vehicle so they do not contend inside the constraint index,
where concurrent inserts can deadlock.

**Alternatives.** Row lock plus `SELECT` overlap check: correct only while every
writer remembers the lock. `SERIALIZABLE` isolation: general, but every
transaction needs a retry loop. SQLite with a write lock: simpler setup, but one
writer at a time and no range constraint. Application or Redis locks: a second
system that can disagree with the data.

**Trade-offs.** Tied to PostgreSQL (`btree_gist`). Bookings of the same vehicle
run one after another, even for different dates.

## 2. The idempotency record shares the reservation's transaction

The key is inserted first, under a unique primary key. A concurrent duplicate
blocks on it until the original commits (then replays) or rolls back (then
proceeds). There is never a committed "in progress" state to clean up.

**Alternatives.** A separately committed "pending" record: needs timeouts and
crash recovery. Redis: cannot commit atomically with the reservation. Treating
identical payloads as duplicates: cannot tell a retry from a new intent, for
example booking again after cancelling.

**Trade-offs.** A duplicate holds a database connection while it waits (bounded
by a 5 s lock timeout). Rejections are not stored, so a retry of a rejected
request is evaluated again and can succeed.

## 3. Maintenance keeps existing reservations

Maintenance stops new bookings and reports the affected ones.

**Alternatives.** Auto-cancel them: irreversible, and a one-day repair could
destroy bookings months away. Refuse maintenance while bookings exist: a broken
car must be markable as broken. Maintenance date windows: more accurate, but
beyond this scope.

**Trade-offs.** A customer can hold a reservation for a car that is still under
maintenance. Staff must follow up; nothing notifies them beyond the API response.

## Known limitations

- No authentication or authorisation: anyone with a reservation id can read or cancel it.
- No migrations; `schema.sql` only creates missing objects and will not alter existing tables.
- Expired-key cleanup must be scheduled externally.
- No rate limiting, pickup/return lifecycle, or listing endpoints.
- No load testing. Concurrency tests prove correctness with 8 requests, not throughput.
- Database restarts and network partitions are not tested; only a terminated
  connection is. To verify, stop or isolate the database during a load test and
  check that every key maps to at most one reservation.
- Metrics are described, not exported.
