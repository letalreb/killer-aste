"""
Per-IP sliding-window rate limiting (in-process).

Two buckets: a general API bucket and a stricter one for /auth/* (credential
stuffing / token brute force). Health/readiness/metrics are exempt (metrics
has its own admin auth). State is per-process: correct for the current
single-worker deployment; move to Redis/Postgres if replicas appear.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

_EXEMPT_PATHS = {"/health", "/ready", "/metrics"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        *,
        api_per_minute: int = 300,
        auth_per_minute: int = 20,
        window_seconds: float = 60.0,
    ) -> None:
        super().__init__(app)
        self._api_limit = api_per_minute
        self._auth_limit = auth_per_minute
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _check(self, key: str, limit: int, now: float) -> float | None:
        """Record a hit; return Retry-After seconds if over limit, else None."""
        bucket = self._hits[key]
        cutoff = now - self._window
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= limit:
            return max(1.0, bucket[0] + self._window - now)
        bucket.append(now)
        return None

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in _EXEMPT_PATHS or request.method == "OPTIONS":
            return await call_next(request)
        # request.client is the real peer behind uvicorn --proxy-headers with a
        # trusted forwarded-allow-ips; never parse X-Forwarded-For by hand.
        ip = request.client.host if request.client else "unknown"
        is_auth = path.startswith("/auth/")
        limit = self._auth_limit if is_auth else self._api_limit
        retry_after = self._check(
            f"{'auth' if is_auth else 'api'}:{ip}", limit, time.monotonic()
        )
        if retry_after is not None:
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests, slow down"},
                headers={"Retry-After": str(int(retry_after) + 1)},
            )
        return await call_next(request)
