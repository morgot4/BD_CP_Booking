BEGIN;

CREATE TABLE booking_requests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    guest_id BIGINT NOT NULL REFERENCES guests (id),
    hotel_id BIGINT NOT NULL REFERENCES hotels (id),
    room_ids BIGINT[] NOT NULL CHECK (cardinality(room_ids) > 0),
    guest_count INTEGER NOT NULL CHECK (guest_count > 0),
    check_in DATE NOT NULL,
    check_out DATE NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'rejected', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    finished_at TIMESTAMPTZ,
    booking_id BIGINT UNIQUE REFERENCES bookings (id),
    error_code TEXT,
    error_message TEXT,
    CHECK (check_in < check_out)
);

COMMIT;
