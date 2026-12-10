BEGIN;

LOCK TABLE hotels, room_types, guests, local_queue_booking_request IN SHARE ROW EXCLUSIVE MODE;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM hotels)
       OR EXISTS (SELECT 1 FROM room_types)
       OR EXISTS (SELECT 1 FROM guests)
       OR EXISTS (SELECT 1 FROM local_queue_booking_request) THEN
        RAISE EXCEPTION 'Load demo data into an empty hotel_booking database';
    END IF;
END;
$$;

INSERT INTO hotels (id, name, city) OVERRIDING SYSTEM VALUE VALUES
    (1, 'Волга', 'Казань'),
    (2, 'Гостиный двор', 'Казань');

INSERT INTO room_types (id, name, capacity) OVERRIDING SYSTEM VALUE VALUES
    (1, 'Стандарт', 2),
    (2, 'Семейный', 4);

INSERT INTO rooms (id, hotel_id, room_type_id, number) OVERRIDING SYSTEM VALUE VALUES
    (1, 1, 1, '101'),
    (2, 1, 1, '102'),
    (3, 1, 2, '201'),
    (4, 2, 1, '101');

INSERT INTO room_rates (room_id, valid_from, nightly_rate, recorded_at) VALUES
    (1, '2030-07-01', 3500.00, '2030-06-15 10:00+00'),
    (2, '2030-07-01', 3500.00, '2030-06-15 10:00+00'),
    (2, '2030-07-15', 4200.00, '2030-07-10 10:00+00'),
    (3, '2030-07-01', 6100.00, '2030-06-15 10:00+00'),
    (4, '2030-07-01', 3800.00, '2030-06-15 10:00+00');

INSERT INTO guests (id, full_name, email) OVERRIDING SYSTEM VALUE VALUES
    (1, 'Анна Волкова', 'anna@example.org'),
    (2, 'Иван Орлов', 'ivan@example.org'),
    (3, 'Мария Белова', 'maria@example.org');

INSERT INTO bookings (id, hotel_id, guest_id, status, created_at) OVERRIDING SYSTEM VALUE VALUES
    (1, 1, 2, 'checked_out', '2030-07-12 08:00+00'),
    (2, 1, 3, 'confirmed', '2030-07-14 08:00+00'),
    (3, 1, 3, 'cancelled', '2030-07-14 09:00+00'),
    (4, 2, 2, 'pending', '2030-07-14 10:00+00');

INSERT INTO booking_rooms
    (booking_id, room_id, hotel_id, check_in, check_out, agreed_nightly_rate, cancelled_at)
VALUES
    (1, 1, 1, '2030-07-13', '2030-07-16', 3500.00, NULL),
    (2, 3, 1, '2030-07-15', '2030-07-17', 6100.00, NULL),
    (3, 2, 1, '2030-07-14', '2030-07-17', 3500.00, '2030-07-15 07:00+00'),
    (4, 4, 2, '2030-07-14', '2030-07-16', 3800.00, NULL);

INSERT INTO booking_status_history (booking_id, previous_status, new_status, changed_at) VALUES
    (1, NULL, 'pending', '2030-07-12 08:00+00'),
    (1, 'pending', 'confirmed', '2030-07-12 09:00+00'),
    (1, 'confirmed', 'checked_in', '2030-07-13 13:00+00'),
    (1, 'checked_in', 'checked_out', '2030-07-16 08:00+00'),
    (2, NULL, 'pending', '2030-07-14 08:00+00'),
    (2, 'pending', 'confirmed', '2030-07-14 11:00+00'),
    (3, NULL, 'pending', '2030-07-14 09:00+00'),
    (3, 'pending', 'cancelled', '2030-07-15 07:00+00'),
    (4, NULL, 'pending', '2030-07-14 10:00+00');

INSERT INTO room_stays (id, booking_id, room_id, checked_in_at, checked_out_at) OVERRIDING SYSTEM VALUE VALUES
    (1, 1, 1, '2030-07-13 13:00+00', '2030-07-16 08:00+00');

INSERT INTO housekeeping_tasks (room_stay_id, status, created_at, started_at, completed_at) VALUES
    (1, 'done', '2030-07-16 08:00+00', '2030-07-16 08:15+00', '2030-07-16 08:45+00');

ALTER TABLE hotels ALTER COLUMN id RESTART WITH 3;
ALTER TABLE room_types ALTER COLUMN id RESTART WITH 3;
ALTER TABLE rooms ALTER COLUMN id RESTART WITH 5;
ALTER TABLE guests ALTER COLUMN id RESTART WITH 4;
ALTER TABLE bookings ALTER COLUMN id RESTART WITH 5;
ALTER TABLE room_stays ALTER COLUMN id RESTART WITH 2;

COMMIT;
