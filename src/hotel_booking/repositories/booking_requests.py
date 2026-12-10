import asyncpg

from hotel_booking.domain import QueuedBookingRequest
from hotel_booking.repositories.mappers import queued_booking_request_mapper


async def create_request(connection: asyncpg.Connection) -> int:
    return await connection.fetchval('INSERT INTO local_queue_booking_request DEFAULT VALUES RETURNING id')


async def lock_request(*, connection: asyncpg.Connection, request_id: int) -> QueuedBookingRequest | None:
    row = await connection.fetchrow(
        """
        SELECT id, status, attempts
        FROM local_queue_booking_request
        WHERE id = $1
        FOR UPDATE
        """,
        request_id,
    )
    return queued_booking_request_mapper(row) if row is not None else None


async def finish(*, connection: asyncpg.Connection, request_id: int, booking_id: int) -> None:
    await connection.execute(
        """
        UPDATE local_queue_booking_request
        SET status = 'done', booking_id = $2, attempts = attempts + 1, finished_at = statement_timestamp(),
            error_code = NULL, error_message = NULL
        WHERE id = $1
        """,
        request_id,
        booking_id,
    )


async def reject(*, connection: asyncpg.Connection, request_id: int, error_code: str, error_message: str) -> None:
    await connection.execute(
        """
        UPDATE local_queue_booking_request
        SET status = 'rejected', error_code = $2, error_message = $3,
            attempts = attempts + 1, finished_at = statement_timestamp()
        WHERE id = $1
        """,
        request_id,
        error_code,
        error_message,
    )


async def record_failure(
    *,
    connection: asyncpg.Connection,
    request_id: int,
    max_attempts: int,
) -> None:
    await connection.execute(
        """
        UPDATE local_queue_booking_request
        SET attempts = attempts + 1,
            status = CASE WHEN attempts + 1 >= $2 THEN 'failed' ELSE 'pending' END,
            finished_at = CASE WHEN attempts + 1 >= $2 THEN statement_timestamp() END,
            error_code = 'processing_error', error_message = 'Не удалось обработать заявку'
        WHERE id = $1
        """,
        request_id,
        max_attempts,
    )
