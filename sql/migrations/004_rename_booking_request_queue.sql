BEGIN;

ALTER TABLE booking_requests RENAME TO local_queue_booking_request;
ALTER SEQUENCE booking_requests_id_seq RENAME TO local_queue_booking_request_id_seq;

ALTER TABLE local_queue_booking_request
    RENAME CONSTRAINT booking_requests_pkey TO local_queue_booking_request_pkey;
ALTER TABLE local_queue_booking_request
    RENAME CONSTRAINT booking_requests_booking_id_key TO local_queue_booking_request_booking_id_key;
ALTER TABLE local_queue_booking_request
    RENAME CONSTRAINT booking_requests_booking_id_fkey TO local_queue_booking_request_booking_id_fkey;
ALTER TABLE local_queue_booking_request
    RENAME CONSTRAINT booking_requests_status_check TO local_queue_booking_request_status_check;
ALTER TABLE local_queue_booking_request
    RENAME CONSTRAINT booking_requests_attempts_check TO local_queue_booking_request_attempts_check;

COMMIT;
