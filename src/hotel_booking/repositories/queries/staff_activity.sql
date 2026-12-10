WITH period AS (
    SELECT $2::date::timestamp AT TIME ZONE 'UTC' AS starts_at,
           $3::date::timestamp AT TIME ZONE 'UTC' AS ends_at
)
SELECT employee.id AS staff_id, employee.full_name, employee.role,
       (
           SELECT count(*) FROM booking_status_history
           WHERE changed_by = employee.id AND changed_at >= period.starts_at AND changed_at < period.ends_at
       ) AS status_changes,
       (
           SELECT count(*) FROM room_stays
           WHERE checked_in_by = employee.id AND checked_in_at >= period.starts_at AND checked_in_at < period.ends_at
       ) AS check_ins,
       (
           SELECT count(*) FROM room_stays
           WHERE checked_out_by = employee.id AND checked_out_at >= period.starts_at AND checked_out_at < period.ends_at
       ) AS check_outs,
       (
           SELECT count(*) FROM housekeeping_tasks
           WHERE assigned_to = employee.id AND completed_at >= period.starts_at AND completed_at < period.ends_at
       ) AS cleanings_completed,
       (
           SELECT count(*) FROM payments
           WHERE accepted_by = employee.id AND method = 'cash' AND status = 'succeeded'
             AND completed_at >= period.starts_at AND completed_at < period.ends_at
       ) AS cash_payments,
       (
           SELECT count(*) FROM refunds
           WHERE processed_by = employee.id AND status = 'completed'
             AND completed_at >= period.starts_at AND completed_at < period.ends_at
       ) AS refunds_completed
FROM staff_members AS employee
CROSS JOIN period
WHERE employee.hotel_id = $1
ORDER BY employee.id;
