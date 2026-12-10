import asyncio
import logging
from datetime import timedelta

import asyncpg
from pgqueuer import AsyncpgDriver, Job, PgQueuer, RetryRequested

from hotel_booking.db import get_database_url, open_pool
from hotel_booking.services.jobs import CREATE_BOOKING_ENTRYPOINT, process_booking_request_callback

LOGGER: logging.Logger = logging.getLogger(__name__)
DEQUEUE_TIMEOUT: timedelta = timedelta(seconds=2)


async def run_worker() -> None:
    pool = await open_pool()
    try:
        await _run_queue(pool)
    finally:
        await pool.close()


async def _run_queue(pool: asyncpg.Pool) -> None:
    connection = await asyncpg.connect(get_database_url())
    queue = PgQueuer(AsyncpgDriver(connection))

    @queue.entrypoint(CREATE_BOOKING_ENTRYPOINT, on_failure='hold')
    async def handle_booking(job: Job) -> None:
        await _consume_booking(pool=pool, job=job)

    try:
        await queue.run(dequeue_timeout=DEQUEUE_TIMEOUT, shutdown_on_listener_failure=True)
    finally:
        await connection.close()


async def _consume_booking(*, pool: asyncpg.Pool, job: Job) -> None:
    if job.payload is None:
        raise ValueError('Booking job payload is missing')
    try:
        async with pool.acquire() as connection:
            delay = await process_booking_request_callback(connection=connection, payload=job.payload)
    except (asyncpg.PostgresError, asyncpg.InterfaceError, OSError, TimeoutError) as exc:
        raise RetryRequested(delay=DEQUEUE_TIMEOUT, reason='Booking database operation did not commit') from exc
    if delay is not None:
        raise RetryRequested(delay=delay, reason='The booking transaction failed and was rolled back')


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        LOGGER.info('Booking worker stopped')


if __name__ == '__main__':
    main()
