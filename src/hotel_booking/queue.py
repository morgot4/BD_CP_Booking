import asyncio

import asyncpg
from pgqueuer import AsyncpgDriver, Queries

from hotel_booking.db import get_database_url


async def enqueue(*, connection: asyncpg.Connection, entrypoint: str, payload: bytes) -> None:
    await Queries(AsyncpgDriver(connection)).enqueue(entrypoint, payload)


async def _install() -> None:
    connection = await asyncpg.connect(get_database_url())
    try:
        queries = Queries(AsyncpgDriver(connection))
        async with connection.transaction():
            if not await queries.schema_is_installed():
                await queries.install()
            await queries.verify_schema()
    finally:
        await connection.close()


def initialize() -> None:
    asyncio.run(_install())
