import os

import asyncpg


def get_database_url() -> str:
    database_url = os.environ.get('DATABASE_URL')
    if not database_url:
        raise RuntimeError('Set DATABASE_URL to a PostgreSQL connection URI')
    return database_url


async def open_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(dsn=get_database_url(), min_size=1, max_size=10, command_timeout=15)


async def check_database(connection: asyncpg.Connection) -> None:
    await connection.fetchval('SELECT 1')
