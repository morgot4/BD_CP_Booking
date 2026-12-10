from collections.abc import AsyncIterator
from typing import Annotated, cast

import asyncpg
from fastapi import Depends, Path, Request


async def get_pool(request: Request) -> asyncpg.Pool:
    return cast(asyncpg.Pool, request.app.state.pool)


Pool = Annotated[asyncpg.Pool, Depends(get_pool)]


async def get_connection(pool: Pool) -> AsyncIterator[asyncpg.Connection]:
    async with pool.acquire() as connection:
        yield connection


Connection = Annotated[asyncpg.Connection, Depends(get_connection)]
PathId = Annotated[int, Path(ge=1, le=9223372036854775807)]
