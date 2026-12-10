import asyncio
import logging
from datetime import timedelta
from functools import partial

import asyncpg
from pgqueuer import AsyncpgDriver, DatabaseRetryEntrypointExecutor, Job, PgQueuer

from hotel_booking.db import get_database_url, open_pool
from hotel_booking.services.jobs import (
    LEGACY_CREATE_BOOKING_ENTRYPOINT,
    NOTIFY_BOOKING_RESERVED_ENTRYPOINT,
    process_booking_reserved,
    process_legacy_booking,
)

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
    retry_executor = partial(DatabaseRetryEntrypointExecutor, max_attempts=2, initial_delay=timedelta(seconds=5))

    @queue.entrypoint(LEGACY_CREATE_BOOKING_ENTRYPOINT, on_failure='hold', executor_factory=retry_executor)
    @queue.entrypoint(NOTIFY_BOOKING_RESERVED_ENTRYPOINT, on_failure='hold', executor_factory=retry_executor)
    async def handle_booking(job: Job) -> None:
        await _consume_booking(pool=pool, job=job)

    try:
        await queue.run(dequeue_timeout=DEQUEUE_TIMEOUT, shutdown_on_listener_failure=True)
    finally:
        await connection.close()


async def _consume_booking(*, pool: asyncpg.Pool, job: Job) -> None:
    if job.payload is None:
        raise ValueError('Booking job payload is missing')
    async with pool.acquire() as connection:
        if job.entrypoint == NOTIFY_BOOKING_RESERVED_ENTRYPOINT:
            await process_booking_reserved(connection=connection, payload=job.payload)
        else:
            await process_legacy_booking(connection=connection, payload=job.payload)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(run_worker())
    except KeyboardInterrupt:
        LOGGER.info('Booking worker stopped')


if __name__ == '__main__':
    main()
