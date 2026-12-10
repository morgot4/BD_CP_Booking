from datetime import date

import asyncpg

from hotel_booking.domain import (
    BookingValueByRoomType,
    DailyBookingStatusChanges,
    DailyOccupancy,
    InvalidRequest,
    StaffActivity,
)
from hotel_booking.finance import DailyPayments
from hotel_booking.repositories import reports as report_repo
from hotel_booking.services import catalog


async def occupancy_by_day(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[DailyOccupancy]:
    await _validate_report(connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to)
    return await report_repo.occupancy_by_day(
        connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to
    )


async def booking_value_by_room_type(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[BookingValueByRoomType]:
    await _validate_report(connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to)
    return await report_repo.booking_value_by_room_type(
        connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to
    )


async def booking_status_changes_by_day(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> list[DailyBookingStatusChanges]:
    await _validate_report(connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to)
    return await report_repo.booking_status_changes_by_day(
        connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to
    )


async def payments_by_day(
    *, connection: asyncpg.Connection, hotel_id: int, date_from: date, date_to: date
) -> list[DailyPayments]:
    await _validate_report(connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to)
    return await report_repo.payments_by_day(
        connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to
    )


async def staff_activity(
    *, connection: asyncpg.Connection, hotel_id: int, date_from: date, date_to: date
) -> list[StaffActivity]:
    await _validate_report(connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to)
    return await report_repo.staff_activity(
        connection=connection, hotel_id=hotel_id, date_from=date_from, date_to=date_to
    )


async def _validate_report(
    *,
    connection: asyncpg.Connection,
    hotel_id: int,
    date_from: date,
    date_to: date,
) -> None:
    if not date.min < date_from < date_to < date.max:
        raise InvalidRequest(code='invalid_report_period', message='Конец периода должен быть позже начала')
    await catalog.require_hotel(connection=connection, hotel_id=hotel_id)
