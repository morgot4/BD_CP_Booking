SELECT
    valid_from,
    LEAD(valid_from) OVER (ORDER BY valid_from) AS valid_to,
    nightly_rate,
    recorded_at
FROM room_rates
WHERE room_id = $1
ORDER BY valid_from;
