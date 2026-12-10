from datetime import date

import asyncpg

from hotel_booking.domain import InvalidRequest, LockedBooking, NotFound
from hotel_booking.repositories import bookings as booking_repo


def require_found[Result](*, result: Result | None, message: str) -> Result:
    if result is None:
        raise NotFound(code='not_found', message=message)
    return result


async def require_locked_booking(*, connection: asyncpg.Connection, booking_id: int) -> LockedBooking:
    booking = await booking_repo.lock_booking(connection=connection, booking_id=booking_id)
    return require_found(result=booking, message='Бронь не найдена')


def validate_dates(*, check_in: date, check_out: date) -> None:
    if not date.min < check_in < check_out < date.max:
        raise InvalidRequest(code='invalid_dates', message='Дата выезда должна быть позже даты заезда')
