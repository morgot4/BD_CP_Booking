WITH amounts AS (
    SELECT
        COALESCE((
            SELECT sum(agreed_nightly_rate * (check_out - check_in))
            FROM booking_rooms
            WHERE booking_id = booking.id AND cancelled_at IS NULL
        ), 0.00) AS total_amount,
        COALESCE((
            SELECT sum(amount) FROM payments WHERE booking_id = booking.id AND status = 'succeeded'
        ), 0.00) AS paid_amount,
        COALESCE((
            SELECT sum(amount) FROM payments WHERE booking_id = booking.id AND status = 'pending'
        ), 0.00) AS pending_amount,
        COALESCE((
            SELECT sum(amount) FROM refunds WHERE booking_id = booking.id
        ), 0.00) AS refunded_amount
    FROM bookings AS booking
    WHERE booking.id = $1
)
SELECT *, total_amount - paid_amount + refunded_amount AS balance_due
FROM amounts;
