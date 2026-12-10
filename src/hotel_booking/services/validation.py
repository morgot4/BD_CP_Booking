from datetime import date

from hotel_booking.domain import InvalidRequest, NotFound


def require_found[Result](*, result: Result | None, message: str) -> Result:
    if result is None:
        raise NotFound(code='not_found', message=message)
    return result


def validate_dates(*, check_in: date, check_out: date) -> None:
    if not date.min < check_in < check_out < date.max:
        raise InvalidRequest(code='invalid_dates', message='Дата выезда должна быть позже даты заезда')
