"""
FastAPI application entrypoint.

Lifespan:
- startup  → configure logging, start scheduler
- shutdown → stop scheduler, close DB pool
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    admin,
    ai,
    analytics,
    auctions,
    auth,
    billing,
    enrichment,
    favorites,
    properties,
)
from app.api.rate_limit import RateLimitMiddleware
from app.api.routes.auth import get_current_user, require_admin
from app.config.settings import get_settings
from app.ingestion.scheduler import start_scheduler, stop_scheduler

settings = get_settings()

# ─────────────────────────────────────────────────────────────────────────────
#  Structured logging
# ─────────────────────────────────────────────────────────────────────────────

def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer()
            if settings.is_production
            else structlog.dev.ConsoleRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(settings.log_level)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Lifespan
# ─────────────────────────────────────────────────────────────────────────────

async def _recover_stuck_runs() -> None:
    """Mark any runs still in 'running' state as failed — they were killed mid-flight."""
    from datetime import datetime, timezone
    from sqlalchemy import update
    from app.db.database import AsyncSessionFactory
    from app.db.models import IngestionLog, IngestionStatus

    log = structlog.get_logger(__name__)
    async with AsyncSessionFactory() as session:
        result = await session.execute(
            update(IngestionLog)
            .where(IngestionLog.status == IngestionStatus.RUNNING)
            .values(
                status=IngestionStatus.FAILED,
                completed_at=datetime.now(timezone.utc),
                error_detail="Process killed before completion (dyno restart or crash)",
            )
            .returning(IngestionLog.run_id)
        )
        recovered = [row[0] for row in result.fetchall()]
        if recovered:
            log.warning("startup.recovered_stuck_runs", run_ids=recovered)
        await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    _configure_logging()
    log = structlog.get_logger(__name__)
    log.info(
        "app.startup",
        name=settings.app_name,
        version=settings.app_version,
        env=settings.app_env,
        mode=settings.ingestion_mode,
        dry_run=settings.is_dry_run,
    )
    await _recover_stuck_runs()
    await start_scheduler()
    yield
    log.info("app.shutdown")
    await stop_scheduler()


# ─────────────────────────────────────────────────────────────────────────────
#  Application
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

_frontend_origins = ["http://localhost:5173", "http://localhost:4173"]
if settings.is_production:
    _frontend_origins = [settings.frontend_url] if settings.frontend_url else []

# Auth uses a bearer token, not cookies, so credentials are not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else _frontend_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.add_middleware(
    RateLimitMiddleware,
    api_per_minute=settings.rate_limit_api_per_minute,
    auth_per_minute=settings.rate_limit_auth_per_minute,
)

# ── Prometheus metrics (admin-only unless METRICS_REQUIRE_AUTH=false) ────────
if settings.enable_metrics:
    try:
        from prometheus_fastapi_instrumentator import Instrumentator
        _metrics_deps = [Depends(require_admin)] if settings.metrics_require_auth else []
        Instrumentator().instrument(app).expose(
            app, endpoint="/metrics", dependencies=_metrics_deps
        )
    except ImportError:
        pass

# ── Routes ────────────────────────────────────────────────────────────────────
_auth_dep = [Depends(get_current_user)]

app.include_router(auth.router)
app.include_router(auctions.router, prefix="/api/v1", dependencies=_auth_dep)
app.include_router(properties.router, prefix="/api/v1", dependencies=_auth_dep)
app.include_router(analytics.router, prefix="/api/v1", dependencies=_auth_dep)
app.include_router(admin.router, prefix="/api/v1")
app.include_router(enrichment.router, prefix="/api/v1")
app.include_router(favorites.router, prefix="/api/v1")
app.include_router(billing.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")


# ─────────────────────────────────────────────────────────────────────────────
#  Global exception handler
# ─────────────────────────────────────────────────────────────────────────────

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    log = structlog.get_logger(__name__)
    log.exception("unhandled_exception", path=request.url.path, error=str(exc))
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


# ─────────────────────────────────────────────────────────────────────────────
#  Health & readiness
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/health", tags=["ops"])
async def health() -> dict:
    return {"status": "ok", "version": settings.app_version}


@app.get("/ready", tags=["ops"])
async def readiness() -> dict:
    """Check DB connectivity. Details are logged, never returned to the caller."""
    from sqlalchemy import text

    from app.db.database import engine
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception as exc:
        structlog.get_logger(__name__).error("readiness.db_unavailable", error=str(exc))
        return JSONResponse(status_code=503, content={"status": "not_ready"})
