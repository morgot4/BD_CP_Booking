import logging
from dataclasses import dataclass
from datetime import timedelta

import asyncpg
from pydantic import TypeAdapter

from hotel_booking.domain import BookingRequest, BookingRequestStatus, DomainError, QueuedBookingRequest
from hotel_booking.queue import enqueue
from hotel_booking.repositories import booking_requests as request_repo
from hotel_booking.services import bookings, catalog

LOGGER: logging.Logger = logging.getLogger(__name__)
MAX_ATTEMPTS: int = 3
INITIAL_RETRY_DELAY: int = 5
CREATE_BOOKING_ENTRYPOINT: str = 'create_booking'


@dataclass(frozen=True, slots=True)
class BookingJobPayload:
    """Input stored in the queue until booking processing finishes."""

    request_id: int
    """Identifier of the internal queue request record."""
    request: BookingRequest
    """Parameters needed to create the booking."""


BOOKING_JOB_PAYLOAD: TypeAdapter[BookingJobPayload] = TypeAdapter(BookingJobPayload)


async def submit_booking(*, connection: asyncpg.Connection, request: BookingRequest) -> None:
    bookings.validate_request(request)
    async with connection.transaction():
        await catalog.require_guest(connection=connection, guest_id=request.guest_id)
        await bookings.quote_available_rooms(connection=connection, request=request)

        request_id = await request_repo.create_request(connection)
        payload = BOOKING_JOB_PAYLOAD.dump_json(BookingJobPayload(request_id=request_id, request=request))
        await enqueue(connection=connection, entrypoint=CREATE_BOOKING_ENTRYPOINT, payload=payload)


async def process_booking_request_callback(*, connection: asyncpg.Connection, payload: bytes) -> timedelta | None:
    job = BOOKING_JOB_PAYLOAD.validate_json(payload)
    async with connection.transaction(isolation='read_committed'):
        queued_request = await request_repo.lock_request(connection=connection, request_id=job.request_id)
        if queued_request is None or queued_request.status != BookingRequestStatus.pending:
            return None
        return await _process_pending_request(connection=connection, queued_request=queued_request, request=job.request)


async def _process_pending_request(
    *,
    connection: asyncpg.Connection,
    queued_request: QueuedBookingRequest,
    request: BookingRequest,
) -> timedelta | None:
    try:
        # A failed reservation rolls back to this savepoint while the request remains locked.
        async with connection.transaction():
            booking_id = await bookings.create_booking(connection=connection, request=request)
            await request_repo.finish(connection=connection, request_id=queued_request.id, booking_id=booking_id)
    except DomainError as exc:
        await request_repo.reject(
            connection=connection,
            request_id=queued_request.id,
            error_code=exc.code,
            error_message=str(exc),
        )
    except Exception:
        LOGGER.exception('Booking request %s failed', queued_request.id)
        await request_repo.record_failure(
            connection=connection, request_id=queued_request.id, max_attempts=MAX_ATTEMPTS
        )
        if queued_request.attempts + 1 < MAX_ATTEMPTS:
            return timedelta(seconds=INITIAL_RETRY_DELAY * 2**queued_request.attempts)
    return None
