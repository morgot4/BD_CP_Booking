WITH nights_in_period AS (
    SELECT room_id,
           least(check_out, $3::date) - greatest(check_in, $2::date) AS nights,
           agreed_nightly_rate
    FROM booking_rooms
    WHERE hotel_id = $1 AND cancelled_at IS NULL
      AND check_in < $3::date AND check_out > $2::date
)
SELECT room_type.id AS room_type_id,
       room_type.name AS room_type,
       sum(period.nights) AS booked_nights,
       sum(period.nights * period.agreed_nightly_rate) AS total_amount
FROM nights_in_period AS period
JOIN rooms AS room ON room.id = period.room_id
JOIN room_types AS room_type ON room_type.id = room.room_type_id
GROUP BY room_type.id
ORDER BY room_type.id;
