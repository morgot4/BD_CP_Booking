from datetime import date
from uuid import UUID

import asyncpg

from hotel_booking.domain import (
    BookingPosition,
    BookingPositionCounts,
    BookingRoom,
    BookingStatus,
    BookingStatusChange,
    BookingSummary,
    RoomPrice,
)
from hotel_booking.repositories.mappers import (
    booking_history_mapper,
    booking_position_counts_mapper,
    booking_position_mapper,
    booking_room_mapper,
    booking_summary_mapper,
)

BOOKING_SUMMARY_SQL: str = """
    SELECT booking.id, booking.guest_id, booking.hotel_id, booking.status, booking.created_at,
           COALESCE((
               SELECT sum(agreed_nightly_rate * (check_out - check_in))
               FROM booking_rooms
               WHERE booking_id = booking.id AND cancelled_at IS NULL
           ), 0.00) AS total_amount
    FROM bookings AS booking
"""


async def has_conflict(
    *,
    connection: asyncpg.Connection,
    room_ids: list[int],
    check_in: date,
    check_out: date,
) -> bool:
    return await connection.fetchval(
        """
        SELECT EXISTS (
            SELECT 1 FROM booking_rooms
            WHERE room_id = ANY($1::bigint[]) AND cancelled_at IS NULL
              AND check_in < $3 AND check_out > $2
        )
        """,
        room_ids,
        check_in,
        check_out,
    )


async def booking_exists_for_request(*, connection: asyncpg.Connection, request_id: UUID) -> bool:
    return await connection.fetchval('SELECT EXISTS (SELECT 1 FROM bookings WHERE request_id = $1)', request_id)


async def create_booking(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    guest_id: int,
    request_id: UUID,
) -> int | None:
    return await connection.fetchval(
        """
        INSERT INTO bookings (hotel_id, guest_id, request_id)
        VALUES ($1, $2, $3)
        ON CONFLICT (request_id) DO NOTHING
        RETURNING id
        """,
        hotel_id,
        guest_id,
        request_id,
    )


async def create_positions(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    hotel_id: int,
    check_in: date,
    check_out: date,
    prices: list[RoomPrice],
) -> None:
    await connection.execute(
        """
        INSERT INTO booking_rooms (booking_id, hotel_id, check_in, check_out, room_id, agreed_nightly_rate)
        SELECT $1, $2, $3, $4, room_id, nightly_rate
        FROM unnest($5::bigint[], $6::numeric[]) AS quote(room_id, nightly_rate)
        """,
        booking_id,
        hotel_id,
        check_in,
        check_out,
        [price.room_id for price in prices],
        [price.nightly_rate for price in prices],
    )


async def append_history(
    *,
    connection: asyncpg.Connection,
    booking_id: int,
    previous_status: BookingStatus | None,
    new_status: BookingStatus,
) -> None:
    await connection.execute(
        'INSERT INTO booking_status_history (booking_id, previous_status, new_status) VALUES ($1, $2, $3)',
        booking_id,
        previous_status,
        new_status,
    )


async def lock_booking_status(*, connection: asyncpg.Connection, booking_id: int) -> BookingStatus | None:
    status = await connection.fetchval('SELECT status FROM bookings WHERE id = $1 FOR UPDATE', booking_id)
    return BookingStatus(status) if status is not None else None


async def get_booking(*, connection: asyncpg.Connection, booking_id: int) -> BookingSummary | None:
    row = await connection.fetchrow(f'{BOOKING_SUMMARY_SQL} WHERE booking.id = $1', booking_id)
    return booking_summary_mapper(row) if row is not None else None


async def list_bookings(
    *,
    connection: asyncpg.Connection,
    guest_id: int | None = None,
    hotel_id: int | None = None,
    status: BookingStatus | None = None,
) -> list[BookingSummary]:
    rows = await connection.fetch(
        f"""
        {BOOKING_SUMMARY_SQL}
        WHERE ($1::bigint IS NULL OR booking.guest_id = $1)
          AND ($2::bigint IS NULL OR booking.hotel_id = $2)
          AND ($3::booking_status IS NULL OR booking.status = $3)
        ORDER BY booking.id DESC
        """,
        guest_id,
        hotel_id,
        status,
    )
    return [booking_summary_mapper(row) for row in rows]


async def list_positions(*, connection: asyncpg.Connection, booking_id: int) -> list[BookingRoom]:
    rows = await connection.fetch(
        """
        SELECT position.*, room.number AS room_number, stay.checked_in_at, stay.checked_out_at
        FROM booking_rooms AS position
        JOIN rooms AS room ON room.id = position.room_id
        LEFT JOIN room_stays AS stay USING (booking_id, room_id)
        WHERE position.booking_id = $1
        ORDER BY position.room_id
        """,
        booking_id,
    )
    return [booking_room_mapper(row) for row in rows]


async def get_position(*, connection: asyncpg.Connection, booking_id: int, room_id: int) -> BookingPosition | None:
    row = await connection.fetchrow(
        'SELECT room_id, cancelled_at FROM booking_rooms WHERE booking_id = $1 AND room_id = $2',
        booking_id,
        room_id,
    )
    return booking_position_mapper(row) if row is not None else None


async def list_history(*, connection: asyncpg.Connection, booking_id: int) -> list[BookingStatusChange]:
    rows = await connection.fetch('SELECT * FROM booking_status_history WHERE booking_id = $1 ORDER BY id', booking_id)
    return [booking_history_mapper(row) for row in rows]


async def update_status(*, connection: asyncpg.Connection, booking_id: int, status: BookingStatus) -> None:
    await connection.execute('UPDATE bookings SET status = $2 WHERE id = $1', booking_id, status)


async def cancel_positions(*, connection: asyncpg.Connection, booking_id: int, room_ids: list[int]) -> None:
    await connection.execute(
        """
        UPDATE booking_rooms SET cancelled_at = statement_timestamp()
        WHERE booking_id = $1 AND room_id = ANY($2::bigint[]) AND cancelled_at IS NULL
        """,
        booking_id,
        room_ids,
    )


async def get_position_counts(*, connection: asyncpg.Connection, booking_id: int) -> BookingPositionCounts:
    row = await connection.fetchrow(
        """
        SELECT count(*) AS active, count(*) FILTER (WHERE stay.checked_out_at IS NULL) AS unfinished
        FROM booking_rooms AS position
        LEFT JOIN room_stays AS stay USING (booking_id, room_id)
        WHERE position.booking_id = $1 AND position.cancelled_at IS NULL
        """,
        booking_id,
    )
    return booking_position_counts_mapper(row)
