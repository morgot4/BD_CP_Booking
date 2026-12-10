BEGIN;

CREATE TYPE booking_status AS ENUM ('pending', 'confirmed', 'checked_in', 'checked_out', 'cancelled');
CREATE TYPE housekeeping_status AS ENUM ('pending', 'in_progress', 'done');

CREATE TABLE hotels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE room_types (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    capacity SMALLINT NOT NULL CHECK (capacity > 0)
);

CREATE TABLE rooms (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hotel_id BIGINT NOT NULL REFERENCES hotels (id),
    room_type_id BIGINT NOT NULL REFERENCES room_types (id),
    number TEXT NOT NULL,
    UNIQUE (hotel_id, number),
    UNIQUE (hotel_id, id)
);

CREATE TABLE room_rates (
    room_id BIGINT NOT NULL REFERENCES rooms (id),
    valid_from DATE NOT NULL,
    nightly_rate NUMERIC(10, 2) NOT NULL CHECK (nightly_rate > 0 AND nightly_rate <> 'NaN'::numeric),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (room_id, valid_from)
);

CREATE TABLE guests (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE
);

CREATE TABLE bookings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    hotel_id BIGINT NOT NULL REFERENCES hotels (id),
    guest_id BIGINT NOT NULL REFERENCES guests (id),
    status booking_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    UNIQUE (hotel_id, id)
);

CREATE TABLE booking_rooms (
    booking_id BIGINT NOT NULL,
    room_id BIGINT NOT NULL,
    hotel_id BIGINT NOT NULL,
    check_in DATE NOT NULL,
    check_out DATE NOT NULL,
    agreed_nightly_rate NUMERIC(10, 2) NOT NULL CHECK (
        agreed_nightly_rate > 0 AND agreed_nightly_rate <> 'NaN'::numeric
    ),
    cancelled_at TIMESTAMPTZ,
    PRIMARY KEY (booking_id, room_id),
    FOREIGN KEY (hotel_id, booking_id) REFERENCES bookings (hotel_id, id),
    FOREIGN KEY (hotel_id, room_id) REFERENCES rooms (hotel_id, id),
    CHECK (check_in < check_out)
);

CREATE TABLE booking_status_history (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id BIGINT NOT NULL REFERENCES bookings (id),
    previous_status booking_status,
    new_status booking_status NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    UNIQUE (booking_id, new_status),
    CHECK (previous_status <> new_status)
);

CREATE TABLE room_stays (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    booking_id BIGINT NOT NULL,
    room_id BIGINT NOT NULL,
    checked_in_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    checked_out_at TIMESTAMPTZ,
    FOREIGN KEY (booking_id, room_id) REFERENCES booking_rooms (booking_id, room_id),
    UNIQUE (booking_id, room_id),
    CHECK (checked_out_at > checked_in_at)
);

CREATE TABLE housekeeping_tasks (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_stay_id BIGINT NOT NULL UNIQUE REFERENCES room_stays (id),
    status housekeeping_status NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    CHECK (started_at >= created_at),
    CHECK (completed_at >= started_at)
);

CREATE TABLE local_queue_booking_request (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'done', 'rejected', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    finished_at TIMESTAMPTZ,
    booking_id BIGINT UNIQUE REFERENCES bookings (id),
    error_code TEXT,
    error_message TEXT
);

CREATE INDEX bookings_hotel_status_idx ON bookings (hotel_id, status, id);
CREATE INDEX booking_rooms_room_check_in_idx ON booking_rooms (room_id, check_in);
CREATE INDEX booking_status_history_booking_idx ON booking_status_history (booking_id, id);
CREATE INDEX room_stays_room_idx ON room_stays (room_id);
CREATE INDEX housekeeping_tasks_status_idx ON housekeeping_tasks (status, created_at, id);

COMMIT;
