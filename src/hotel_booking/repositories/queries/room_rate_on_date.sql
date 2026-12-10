SELECT valid_from, nightly_rate
FROM room_rates
WHERE room_id = $1 AND valid_from <= $2::date
ORDER BY valid_from DESC
LIMIT 1;
