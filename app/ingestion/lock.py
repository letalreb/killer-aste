"""
In-process ingestion lock.

The API, the scheduler and manual admin triggers all live in one process
(single uvicorn worker). Without a lock two runs can interleave writes,
double-count the daily request cap and fight over the same records.

This is deliberately *not* a distributed lock: if the deployment ever runs
more than one worker/replica, replace it with a Postgres advisory lock.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

_lock = asyncio.Lock()


class IngestionAlreadyRunning(RuntimeError):
    """Raised when a second ingestion run is started while one is active."""


def ingestion_running() -> bool:
    return _lock.locked()


@asynccontextmanager
async def ingestion_lock() -> AsyncIterator[None]:
    """Acquire the ingestion lock or raise IngestionAlreadyRunning (no queue)."""
    if _lock.locked():
        raise IngestionAlreadyRunning("An ingestion run is already in progress")
    async with _lock:
        yield
