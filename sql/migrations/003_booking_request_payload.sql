BEGIN;

LOCK TABLE booking_requests IN ACCESS EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM booking_requests WHERE status = 'pending') THEN
        RAISE EXCEPTION 'Finish pending booking requests with the previous worker before moving the payload';
    END IF;
END;
$$;

ALTER TABLE booking_requests
    DROP COLUMN guest_id,
    DROP COLUMN hotel_id,
    DROP COLUMN room_ids,
    DROP COLUMN guest_count,
    DROP COLUMN check_in,
    DROP COLUMN check_out;

COMMIT;
