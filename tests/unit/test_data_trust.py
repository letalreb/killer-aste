"""Data-trust slice: freshness rules, ribassi, reconciliation, ROI confidence.

No network, no DB: pure functions + parsers + repository observation logic
against a fake session.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.roi_engine import ROIEngine
from app.db.models import Auction, AuctionStatus
from app.db.repository import AuctionRepository
from app.ingestion.freshness import (
    Snapshot,
    detect_changes,
    is_due_for_refresh,
    price_drop_pct,
    reconcile_status,
    refresh_priority,
    verification_state,
)
from app.ingestion.pvp_detail import _parse_html_detail, _parse_json_detail, fetch_detail

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)


def _snap(price="100000", status="scheduled", days=10):
    return Snapshot(
        base_price=Decimal(price) if price else None,
        minimum_bid=Decimal("75000"),
        status=status,
        auction_date=NOW + timedelta(days=days),
    )


class TestDetectChanges:
    def test_initial_observation(self):
        assert detect_changes(None, _snap()) == ["initial"]

    def test_price_drop_is_a_ribasso(self):
        assert detect_changes(_snap("100000"), _snap("75000")) == ["price_drop"]

    def test_price_increase(self):
        assert detect_changes(_snap("100000"), _snap("110000")) == ["price_increase"]

    def test_no_change(self):
        assert detect_changes(_snap(), _snap()) == []

    def test_omitted_fields_never_count_as_change(self):
        new = Snapshot(base_price=None, status=None, auction_date=None)
        assert detect_changes(_snap(), new) == []

    def test_status_and_date_change(self):
        changes = detect_changes(_snap(), _snap(status="suspended", days=40))
        assert changes == ["status_change", "date_change"]

    def test_drop_pct_total(self):
        assert price_drop_pct(Decimal("100000"), Decimal("75000")) == 25.0
        assert price_drop_pct(Decimal("100000"), Decimal("100000")) == 0.0
        assert price_drop_pct(None, Decimal("75000")) is None


class TestCadenceAndReconciliation:
    def test_never_verified_is_due(self):
        assert is_due_for_refresh(
            status="scheduled", auction_date=NOW + timedelta(days=5),
            last_verified_at=None, now=NOW,
        )

    def test_urgent_lot_due_after_12h_not_before(self):
        kwargs = dict(
            status="scheduled", auction_date=NOW + timedelta(days=3), now=NOW
        )
        assert not is_due_for_refresh(last_verified_at=NOW - timedelta(hours=6), **kwargs)
        assert is_due_for_refresh(last_verified_at=NOW - timedelta(hours=13), **kwargs)

    def test_far_lot_weekly_cadence(self):
        kwargs = dict(
            status="scheduled", auction_date=NOW + timedelta(days=90), now=NOW
        )
        assert not is_due_for_refresh(last_verified_at=NOW - timedelta(days=3), **kwargs)
        assert is_due_for_refresh(last_verified_at=NOW - timedelta(days=8), **kwargs)

    def test_terminal_and_long_past_not_due(self):
        assert not is_due_for_refresh(
            status="completed", auction_date=NOW + timedelta(days=3),
            last_verified_at=None, now=NOW,
        )
        assert not is_due_for_refresh(
            status="scheduled", auction_date=NOW - timedelta(days=10),
            last_verified_at=None, now=NOW,
        )

    def test_past_unverified_expires(self):
        assert reconcile_status(
            status="scheduled", auction_date=NOW - timedelta(days=3),
            last_verified_at=NOW - timedelta(days=20), now=NOW,
        ) == "expired"

    def test_past_but_verified_at_sale_stays_open(self):
        # Source still reported it open after the date (extension): source wins.
        assert reconcile_status(
            status="scheduled", auction_date=NOW - timedelta(days=3),
            last_verified_at=NOW - timedelta(days=1), now=NOW,
        ) is None

    def test_future_and_grace_period_untouched(self):
        assert reconcile_status(
            status="scheduled", auction_date=NOW + timedelta(days=3),
            last_verified_at=None, now=NOW,
        ) is None
        assert reconcile_status(
            status="scheduled", auction_date=NOW - timedelta(hours=6),
            last_verified_at=None, now=NOW,
        ) is None

    def test_verification_states(self):
        base = dict(status="scheduled", auction_date=NOW + timedelta(days=90), now=NOW)
        assert verification_state(last_verified_at=None, **base) == "unverified"
        assert verification_state(
            last_verified_at=NOW - timedelta(days=1), **base
        ) == "verified"
        assert verification_state(
            last_verified_at=NOW - timedelta(days=30), **base
        ) == "stale"
        assert verification_state(
            last_verified_at=NOW, consecutive_misses=1, **base
        ) == "missing"

    def test_priority_favorites_then_deadline(self):
        fav_far = refresh_priority(
            auction_date=NOW + timedelta(days=60), base_price=Decimal("50000"),
            favorites_count=2, now=NOW,
        )
        plain_near = refresh_priority(
            auction_date=NOW + timedelta(days=2), base_price=Decimal("500000"),
            favorites_count=0, now=NOW,
        )
        assert fav_far < plain_near


class _FakeSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        pass


def _auction(price="100000"):
    return Auction(
        id=uuid.uuid4(), property_id=uuid.uuid4(), external_id="42", source="pvp",
        status=AuctionStatus.SCHEDULED, base_price=Decimal(price),
        minimum_bid=Decimal("75000"), auction_date=NOW + timedelta(days=10),
        price_change_count=0, consecutive_misses=0, verification_state="unverified",
    )


class TestRecordObservation:
    def test_initial_then_ribasso_history_and_summary(self):
        session = _FakeSession()
        repo = AuctionRepository(session)
        auction = _auction()

        changes = asyncio.run(repo.record_observation(
            auction, None, base_price=Decimal("100000"), status="scheduled",
            auction_date=auction.auction_date, source="pvp", now=NOW,
        ))
        assert changes == ["initial"]
        assert auction.first_base_price == Decimal("100000")
        assert auction.verification_state == "verified"
        assert auction.last_verified_at == NOW

        old = repo.snapshot_of(auction)
        auction.base_price = Decimal("75000")  # upsert already applied
        changes = asyncio.run(repo.record_observation(
            auction, old, base_price=Decimal("75000"), status="scheduled",
            auction_date=auction.auction_date, source="pvp",
            now=NOW + timedelta(days=30),
        ))
        assert changes == ["price_drop"]
        assert float(auction.price_drop_pct) == 25.0
        assert auction.price_change_count == 1
        assert [h.change_type for h in session.added] == ["initial", "price_drop"]

    def test_unchanged_observation_writes_no_history(self):
        session = _FakeSession()
        repo = AuctionRepository(session)
        auction = _auction()
        auction.first_base_price = Decimal("100000")
        old = repo.snapshot_of(auction)
        changes = asyncio.run(repo.record_observation(
            auction, old, base_price=Decimal("100000"), status="scheduled",
            auction_date=auction.auction_date, source="pvp", now=NOW,
        ))
        assert changes == []
        assert session.added == []
        assert auction.last_verified_at == NOW

    def test_omitted_price_restores_stored_value(self):
        repo = AuctionRepository(_FakeSession())
        auction = _auction()
        old = repo.snapshot_of(auction)
        auction.base_price = None  # a None upsert clobbered it
        asyncio.run(repo.record_observation(
            auction, old, base_price=None, status="scheduled",
            auction_date=None, source="pvp", now=NOW,
        ))
        assert auction.base_price == Decimal("100000")

    def test_misses_suspend_after_threshold(self):
        session = _FakeSession()
        repo = AuctionRepository(session)
        auction = _auction()
        assert asyncio.run(repo.record_miss(auction, source="pvp", now=NOW)) is False
        assert auction.verification_state == "missing"
        assert auction.status == AuctionStatus.SCHEDULED
        assert asyncio.run(repo.record_miss(auction, source="pvp", now=NOW)) is True
        assert auction.status == AuctionStatus.SUSPENDED
        assert [h.change_type for h in session.added] == ["missing", "missing"]


def _detail_out():
    return {
        "market_value": None, "source_url": "https://example.com",
        "expert_report_url": None, "deposit_required": None,
        "auction_deadline": None, "base_price": None, "minimum_bid": None,
        "auction_date": None, "status": None, "winning_bid": None,
    }


class TestPvpDetailRefetchFields:
    def test_json_price_status_outcome(self):
        out = _detail_out()
        _parse_json_detail({"body": {
            "valoreStima": 130000, "prezzoBaseAsta": 75000,
            "offertaMinima": 56250, "dataOraVendita": "2027-01-15T10:00:00",
            "esito": "SOSPESO",
        }}, out)
        assert out["base_price"] == Decimal("75000")
        assert out["minimum_bid"] == Decimal("56250")
        assert out["auction_date"].year == 2027
        assert out["status"] == "suspended"

    def test_html_price_labels(self):
        out = _detail_out()
        _parse_html_detail(
            "<dl><dt>Prezzo base</dt><dd>€ 75.000,00</dd>"
            "<dt>Offerta minima</dt><dd>€ 56.250,00</dd>"
            "<dt>Data vendita</dt><dd>15/01/2027 10:00</dd></dl>",
            out,
        )
        assert out["base_price"] == Decimal("75000.00")
        assert out["minimum_bid"] == Decimal("56250.00")
        assert out["auction_date"].year == 2027

    def test_gone_only_on_explicit_404(self):
        class Resp:
            def __init__(self, code):
                self.status_code = code
                self.text = ""

            def json(self):
                return {}

        class Client:
            def __init__(self, codes):
                self.codes = list(codes)

            async def get(self, url, params=None):
                return Resp(self.codes.pop(0))

        gone = asyncio.run(fetch_detail(Client([404, 404]), "https://x", "1"))
        assert gone["gone"] is True and gone["found"] is False

        alive = asyncio.run(fetch_detail(Client([404, 200]), "https://x", "1"))
        assert alive["found"] is True and alive["gone"] is False


class TestRoiConfidence:
    @pytest.fixture
    def engine(self, roi_config):
        cfg = {**roi_config, "assumed_area_sqm_by_type": {"apartment": 80}}
        return ROIEngine(cfg)

    def test_missing_area_no_longer_zero_cost(self, engine):
        result = engine.calculate(base_price=100_000, area_sqm=0, market_value=0)
        # Renovation estimated on the declared 80 m², not silently zero.
        assert result.renovation_cost == pytest.approx(80 * 800)
        assert result.assumptions["area_assumed"] is True
        assert result.assumptions["assumed_area_sqm"] == 80
        assert result.assumptions["confidence"] == "low"
        assert set(result.assumptions["confidence_reasons"]) == {
            "market_value_assumed", "area_assumed",
        }

    def test_known_inputs_high_confidence(self, engine):
        result = engine.calculate(base_price=100_000, area_sqm=80, market_value=150_000)
        assert result.assumptions["confidence"] == "high"
        assert result.assumptions["confidence_reasons"] == []

    def test_only_market_assumed_medium_confidence(self, engine):
        result = engine.calculate(base_price=100_000, area_sqm=80, market_value=0)
        assert result.assumptions["confidence"] == "medium"
        assert result.assumptions["market_value_factor"] == 1.3
