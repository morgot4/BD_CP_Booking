import asyncio
import os
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import asyncpg
from pgqueuer import AsyncpgDriver, Queries


@dataclass(frozen=True, slots=True)
class TestDatabase:
    """Isolated PostgreSQL instance database used by one test."""

    __test__: ClassVar[bool] = False

    dsn: str
    """Connection URI for this test database."""

    def execute(self, query: str) -> None:
        asyncio.run(self._execute(query))

    def fetch(self, query: str) -> list[dict[str, object]]:
        return asyncio.run(self._fetch(query))

    async def _execute(self, query: str) -> None:
        connection = await asyncpg.connect(self.dsn)
        try:
            await connection.execute(query)
        finally:
            await connection.close()

    async def _fetch(self, query: str) -> list[dict[str, object]]:
        connection = await asyncpg.connect(self.dsn)
        try:
            return [dict(row) for row in await connection.fetch(query)]
        finally:
            await connection.close()


async def publish_job(*, database: TestDatabase, entrypoint: str, payload: bytes) -> None:
    connection = await asyncpg.connect(database.dsn)
    try:
        await Queries(AsyncpgDriver(connection)).enqueue(entrypoint, payload)
    finally:
        await connection.close()


@contextmanager
def application_process(
    *,
    arguments: list[str],
    database: TestDatabase,
    log_path: Path,
    pass_fds: tuple[int, ...] = (),
) -> Iterator[subprocess.Popen[bytes]]:
    environment = {**os.environ, 'DATABASE_URL': database.dsn}
    with log_path.open('wb') as log:
        process = subprocess.Popen(
            [sys.executable, *arguments],
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            pass_fds=pass_fds,
        )
        try:
            yield process
        finally:
            _stop_process(process)


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def wait_until(*, ready: Callable[[], bool], description: str, timeout: float = 15) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if ready():
            return
        time.sleep(0.1)
    raise TimeoutError(f'Timed out waiting for {description}')
