from datetime import date
from importlib.resources import files

import asyncpg

from hotel_booking.domain import BookingValueByRoomType, DailyBookingStatusChanges, DailyOccupancy, StaffActivity
from hotel_booking.finance import DailyPayments
from hotel_booking.repositories.mappers import (
    booking_value_mapper,
    daily_payments_mapper,
    occupancy_mapper,
    staff_activity_mapper,
    status_changes_mapper,
)

OCCUPANCY_SQL: str = files('hotel_booking.repositories').joinpath('queries/occupancy_by_day.sql').read_text('utf-8')
BOOKING_VALUE_SQL: str = (
    files('hotel_booking.repositories').joinpath('queries/booking_value_by_room_type.sql').read_text('utf-8')
)
STATUS_CHANGES_SQL: str = (
    files('hotel_booking.repositories').joinpath('queries/booking_status_changes_by_day.sql').read_text('utf-8')
)
PAYMENTS_SQL: str = files('hotel_booking.repositories').joinpath('queries/payments_by_day.sql').read_text('utf-8')
STAFF_ACTIVITY_SQL: str = files('hotel_booking.repositories').joinpath('queries/staff_activity.sql').read_text('utf-8')


async def occupancy_by_day(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[DailyOccupancy]:
    rows = await connection.fetch(OCCUPANCY_SQL, hotel_id, date_from, date_to)
    return [occupancy_mapper(row) for row in rows]


async def booking_value_by_room_type(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[BookingValueByRoomType]:
    rows = await connection.fetch(BOOKING_VALUE_SQL, hotel_id, date_from, date_to)
    return [booking_value_mapper(row) for row in rows]


async def booking_status_changes_by_day(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[DailyBookingStatusChanges]:
    rows = await connection.fetch(STATUS_CHANGES_SQL, hotel_id, date_from, date_to)
    return [status_changes_mapper(row) for row in rows]


async def payments_by_day(
    *, connection: asyncpg.Connection, hotel_id: int, date_from: date, date_to: date
) -> list[DailyPayments]:
    rows = await connection.fetch(PAYMENTS_SQL, hotel_id, date_from, date_to)
    return [daily_payments_mapper(row) for row in rows]


async def staff_activity(
    *, connection: asyncpg.Connection, hotel_id: int, date_from: date, date_to: date
) -> list[StaffActivity]:
    rows = await connection.fetch(STAFF_ACTIVITY_SQL, hotel_id, date_from, date_to)
    return [staff_activity_mapper(row) for row in rows]
