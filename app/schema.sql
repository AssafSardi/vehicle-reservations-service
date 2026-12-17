CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE IF NOT EXISTS vehicles (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    plate       text NOT NULL UNIQUE,
    make        text NOT NULL,
    model       text NOT NULL,
    status      text NOT NULL DEFAULT 'available'
                CHECK (status IN ('available', 'maintenance')),
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS reservations (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id   uuid NOT NULL REFERENCES vehicles(id),
    customer_id  text NOT NULL,
    start_date   date NOT NULL,
    end_date     date NOT NULL,
    status       text NOT NULL DEFAULT 'active'
                 CHECK (status IN ('active', 'cancelled')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    CONSTRAINT valid_range CHECK (end_date > start_date),
    -- THE core invariant: no two active reservations of a vehicle may overlap.
    CONSTRAINT no_overlapping_reservations EXCLUDE USING gist (
        vehicle_id WITH =,
        daterange(start_date, end_date, '[)') WITH &&
    ) WHERE (status = 'active')
);

-- Audit trail, always written in the same transaction as the change it records.
CREATE TABLE IF NOT EXISTS reservation_events (
    id             bigserial PRIMARY KEY,
    reservation_id uuid NOT NULL REFERENCES reservations(id),
    event          text NOT NULL CHECK (event IN ('created', 'cancelled')),
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
    customer_id  text NOT NULL,
    key          text NOT NULL,
    request_hash text NOT NULL,
    response     jsonb,   -- filled in before commit, so never NULL once visible
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (customer_id, key)
);
CREATE INDEX IF NOT EXISTS idempotency_keys_created_at ON idempotency_keys (created_at);
