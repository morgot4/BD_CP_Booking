import logging
from dataclasses import dataclass
from uuid import UUID, uuid4

import asyncpg
from pydantic import TypeAdapter

from hotel_booking.domain import BookingRequest, DomainError
from hotel_booking.queue import enqueue
from hotel_booking.services import bookings, catalog

LOGGER: logging.Logger = logging.getLogger(__name__)
CREATE_BOOKING_ENTRYPOINT: str = 'create_booking'


@dataclass(frozen=True, slots=True)
class BookingJobPayload:
    """Input stored in the queue until booking processing finishes."""

    request_id: UUID
    """Stable identifier used to prevent duplicate bookings on redelivery."""
    request: BookingRequest
    """Parameters needed to create the booking."""


BOOKING_JOB_PAYLOAD: TypeAdapter[BookingJobPayload] = TypeAdapter(BookingJobPayload)


async def submit_booking(*, connection: asyncpg.Connection, request: BookingRequest) -> None:
    bookings.validate_request(request)
    async with connection.transaction():
        await catalog.require_guest(connection=connection, guest_id=request.guest_id)
        await bookings.quote_available_rooms(connection=connection, request=request)

        payload = BOOKING_JOB_PAYLOAD.dump_json(BookingJobPayload(request_id=uuid4(), request=request))
        await enqueue(connection=connection, entrypoint=CREATE_BOOKING_ENTRYPOINT, payload=payload)


async def process_booking_request_callback(*, connection: asyncpg.Connection, payload: bytes) -> None:
    job = BOOKING_JOB_PAYLOAD.validate_json(payload)
    try:
        async with connection.transaction(isolation='read_committed'):
            await bookings.create_booking(connection=connection, request=job.request, request_id=job.request_id)
    except DomainError as exc:
        LOGGER.warning('Booking request %s rejected with %s: %s', job.request_id, exc.code, exc)
