"""Area A: risk persistence coherence, rate limit, metrics auth, ingestion lock."""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.rate_limit import RateLimitMiddleware
from app.db.models import Auction
from app.db.repository import AuctionRepository
from app.ingestion.lock import IngestionAlreadyRunning, ingestion_lock, ingestion_running

ROOT = Path(__file__).resolve().parents[2]


def test_dockerignore_excludes_env():
    content = (ROOT / ".dockerignore").read_text()
    assert ".env" in content
    assert ".git" in content


def test_auction_has_persisted_risk_columns():
    cols = Auction.__table__.columns
    for name in ("risk_score", "risk_grade", "risk_breakdown", "risk_evaluated_at"):
        assert name in cols


def _compiled_list_sql(**kwargs) -> str:
    """Compile list_upcoming's query without a DB by capturing it."""
    captured = {}

    class FakeResult:
        def scalars(self):
            return self

        def all(self):
            return []

    class FakeSession:
        async def execute(self, q):
            captured["q"] = q
            return FakeResult()

    asyncio.run(AuctionRepository(FakeSession()).list_upcoming(**kwargs))
    return str(
        captured["q"].compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )


def test_risk_filter_uses_persisted_score():
    sql = _compiled_list_sql(max_risk_grade="low")
    assert "auctions.risk_score" in sql
    assert "60" in sql  # LOW grade threshold from config


def test_sort_score_is_roi_minus_risk_not_plain_roi():
    sql = _compiled_list_sql(sort_by="score")
    assert "risk_score" in sql
    assert "0.5" in sql


def test_new_property_filters_compile():
    sql = _compiled_list_sql(
        property_type="apartment", min_rooms=3, min_area_sqm=80, has_elevator=True
    )
    assert "property_type" in sql and "rooms" in sql and "area_sqm" in sql


def _client(api=3, auth=2) -> TestClient:
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware, api_per_minute=api, auth_per_minute=auth
    )

    @app.get("/api/v1/auctions")
    async def auctions():
        return {"ok": True}

    @app.post("/auth/google")
    async def login():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"ok": True}

    return TestClient(app)


def test_rate_limit_api_429_with_retry_after():
    client = _client(api=3)
    for _ in range(3):
        assert client.get("/api/v1/auctions").status_code == 200
    resp = client.get("/api/v1/auctions")
    assert resp.status_code == 429
    assert int(resp.headers["Retry-After"]) >= 1


def test_rate_limit_auth_bucket_is_stricter_and_separate():
    client = _client(api=100, auth=2)
    assert client.post("/auth/google").status_code == 200
    assert client.post("/auth/google").status_code == 200
    assert client.post("/auth/google").status_code == 429
    # API bucket unaffected by auth hits.
    assert client.get("/api/v1/auctions").status_code == 200


def test_rate_limit_exempts_health():
    client = _client(api=1)
    for _ in range(5):
        assert client.get("/health").status_code == 200


@pytest.mark.asyncio
async def test_ingestion_lock_rejects_concurrent_run():
    async with ingestion_lock():
        assert ingestion_running()
        with pytest.raises(IngestionAlreadyRunning):
            async with ingestion_lock():
                pass
    assert not ingestion_running()


def test_metrics_route_requires_admin_by_default():
    from app.api.main import app

    metrics = [r for r in app.routes if getattr(r, "path", "") == "/metrics"]
    assert metrics, "/metrics route missing"
    dep_names = {
        getattr(d.call, "__name__", "") for d in metrics[0].dependant.dependencies
    }
    assert "require_admin" in dep_names
