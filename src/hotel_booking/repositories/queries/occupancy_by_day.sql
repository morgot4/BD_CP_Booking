WITH days AS (
    SELECT $2::date + day_offset AS stay_date
    FROM generate_series(0, $3::date - $2::date - 1) AS series(day_offset)
),
inventory AS (
    SELECT count(*) AS total_rooms
    FROM rooms
    WHERE hotel_id = $1
),
positions AS (
    SELECT room_id, check_in, check_out
    FROM booking_rooms
    WHERE hotel_id = $1 AND cancelled_at IS NULL
      AND check_in < $3::date AND check_out > $2::date
)
SELECT days.stay_date,
       inventory.total_rooms,
       count(DISTINCT positions.room_id) AS booked_rooms,
       round(100.0 * count(DISTINCT positions.room_id) / nullif(inventory.total_rooms, 0), 2)
           AS occupancy_percent
FROM days
CROSS JOIN inventory
LEFT JOIN positions ON days.stay_date >= positions.check_in AND days.stay_date < positions.check_out
GROUP BY days.stay_date, inventory.total_rooms
ORDER BY days.stay_date;
