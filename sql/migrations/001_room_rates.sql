BEGIN;

LOCK TABLE rooms IN ACCESS EXCLUSIVE MODE;

CREATE TABLE room_rates (
    room_id BIGINT NOT NULL REFERENCES rooms (id),
    valid_from DATE NOT NULL,
    nightly_rate NUMERIC(10, 2) NOT NULL CHECK (nightly_rate > 0 AND nightly_rate <> 'NaN'::numeric),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (room_id, valid_from)
);

INSERT INTO room_rates (room_id, valid_from, nightly_rate)
SELECT id, DATE '-infinity', nightly_rate
FROM rooms;

ALTER TABLE rooms DROP COLUMN nightly_rate;

COMMIT;
