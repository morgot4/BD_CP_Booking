import logging
from dataclasses import dataclass
from uuid import UUID

import asyncpg
from pydantic import TypeAdapter

from hotel_booking.domain import BookingRequest, DomainError
from hotel_booking.queue import enqueue
from hotel_booking.repositories import bookings as booking_repo
from hotel_booking.services import bookings

LOGGER: logging.Logger = logging.getLogger(__name__)
LEGACY_CREATE_BOOKING_ENTRYPOINT: str = 'create_booking'
NOTIFY_BOOKING_RESERVED_ENTRYPOINT: str = 'notify_booking_reserved'


@dataclass(frozen=True, slots=True)
class LegacyBookingJobPayload:
    """Booking creation input published by earlier versions of the API."""

    request_id: UUID
    """Stable identifier used to prevent duplicate bookings on redelivery."""
    request: BookingRequest
    """Parameters needed to create the booking."""


@dataclass(frozen=True, slots=True)
class BookingReservedPayload:
    """Reference to a booking committed together with this job."""

    booking_id: int
    """Identifier of the reserved booking."""


LEGACY_BOOKING_PAYLOAD: TypeAdapter[LegacyBookingJobPayload] = TypeAdapter(LegacyBookingJobPayload)
BOOKING_RESERVED_PAYLOAD: TypeAdapter[BookingReservedPayload] = TypeAdapter(BookingReservedPayload)


async def submit_booking(*, connection: asyncpg.Connection, request: BookingRequest) -> None:
    async with connection.transaction(isolation='read_committed'):
        booking_id = await bookings.reserve_booking(connection=connection, request=request)
        if booking_id is None:
            raise RuntimeError('A new reservation must have a booking ID')
        payload = BOOKING_RESERVED_PAYLOAD.dump_json(BookingReservedPayload(booking_id=booking_id))
        await enqueue(connection=connection, entrypoint=NOTIFY_BOOKING_RESERVED_ENTRYPOINT, payload=payload)


async def process_booking_reserved(*, connection: asyncpg.Connection, payload: bytes) -> None:
    job = BOOKING_RESERVED_PAYLOAD.validate_json(payload)
    await booking_repo.notify_booking_reserved(connection=connection, booking_id=job.booking_id)


async def process_legacy_booking(*, connection: asyncpg.Connection, payload: bytes) -> None:
    job = LEGACY_BOOKING_PAYLOAD.validate_json(payload)
    try:
        async with connection.transaction(isolation='read_committed'):
            await bookings.reserve_booking(connection=connection, request=job.request, request_id=job.request_id)
    except DomainError as exc:
        LOGGER.warning('Booking request %s rejected with %s: %s', job.request_id, exc.code, exc)
