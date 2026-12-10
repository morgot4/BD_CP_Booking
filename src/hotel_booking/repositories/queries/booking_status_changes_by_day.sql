SELECT (history.changed_at AT TIME ZONE 'UTC')::date AS event_date,
       history.new_status AS status,
       count(*) AS event_count
FROM booking_status_history AS history
JOIN bookings AS booking ON booking.id = history.booking_id
WHERE booking.hotel_id = $1
  AND history.changed_at >= ($2::date::timestamp AT TIME ZONE 'UTC')
  AND history.changed_at < ($3::date::timestamp AT TIME ZONE 'UTC')
GROUP BY event_date, history.new_status
ORDER BY event_date, history.new_status;
