"""Run #40 regression: global deadline, partial timeout, PVP budget.

No network, no DB: IngestionService is built without __init__ and its
repositories/session/HTTP client are fakes.
"""
from __future__ import annotations

import asyncio
import uuid

import app.ingestion.ingestion_service as svc_module
from app.db.models import IngestionStatus
from app.db.repository import RiskFlagRepository
from app.ingestion.ingestion_service import IngestionService, _RunDeadline


class TestRunDeadline:
    def test_remaining_shrinks_with_elapsed_time(self):
        now = [100.0]
        deadline = _RunDeadline(60, clock=lambda: now[0])
        assert deadline.remaining() == 60
        now[0] += 25
        assert deadline.remaining() == 35
        assert not deadline.expired

    def test_expired_once_budget_is_gone(self):
        now = [0.0]
        deadline = _RunDeadline(10, clock=lambda: now[0])
        now[0] = 10.5
        assert deadline.remaining() < 0
        assert deadline.expired


class _FakeSession:
    def __init__(self):
        self.commits = 0
        self.flushes = 0
        self.executed = []

    async def commit(self):
        self.commits += 1

    async def flush(self):
        self.flushes += 1

    async def execute(self, stmt):
        self.executed.append(stmt)


class _FakeLogs:
    def __init__(self, cursor=0):
        self._cursor = cursor
        self.completed = None

    async def last_access_denied(self, source):
        return None

    async def create(self, data):
        return type("Entry", (), {"id": uuid.uuid4()})()

    async def requests_today(self):
        return 0

    async def get_cursor(self, source):
        return self._cursor

    async def flush_stats(self, run_id, stats):
        pass

    async def complete(self, log_id, **kwargs):
        self.completed = kwargs


class _FakeAuctions:
    async def reconcile(self, cfg):
        return {"expired": 0, "marked_stale": 0}


class _FakeClient:
    def __init__(self, *args, **kwargs):
        self.requests_made = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _service(max_run_seconds=3600, cursor=0, pvp_budget=120):
    service = object.__new__(IngestionService)
    service._session = _FakeSession()
    service._mode = "safe"
    service._is_dry_run = False
    service._yaml_cfg = {
        "ingestion": {
            "max_run_seconds": max_run_seconds,
            "pvp_request_budget": pvp_budget,
            "sources": {
                "pvp": {
                    "enabled": True,
                    "base_url": "https://example.test",
                    "search_path": "/search",
                    "max_pages_per_run": 40,
                    "api_page_size": 50,
                }
            },
        }
    }
    service._pvp_next_cursor = 0
    service._pvp_requests_at_start = None
    service._pvp_request_budget = pvp_budget
    service._extra_meta = {}
    service._logs = _FakeLogs(cursor=cursor)
    service._auctions = _FakeAuctions()
    service._refresh_cfg = lambda: {}
    return service


class TestTimeoutPartial:
    async def test_timeout_closes_completed_and_keeps_cursor(self, monkeypatch):
        monkeypatch.setattr(svc_module, "PoliteHTTPClient", _FakeClient)
        service = _service(max_run_seconds=0.05, cursor=7)

        async def slow_refresh(client, stats, run_id, source):
            await asyncio.sleep(5)

        service._run_refresh_strategy = slow_refresh
        result = await service.run(source="pvp")

        assert result["status"] == IngestionStatus.COMPLETED.value
        assert result["errors_count"] == 0
        completed = service._logs.completed
        assert completed["status"] is IngestionStatus.COMPLETED
        # get_cursor() only reads COMPLETED runs: cursor survives to tomorrow.
        assert completed["metadata"]["next_page"] == 7
        assert completed["metadata"]["partial"] is True
        assert completed["metadata"]["stop_reason"] == "timeout_partial"
        assert "Partial run" in completed["error_detail"]

    async def test_strategies_share_one_deadline(self, monkeypatch):
        """Refresh eating the budget must skip PVP, not grant it a new hour."""
        monkeypatch.setattr(svc_module, "PoliteHTTPClient", _FakeClient)
        service = _service(max_run_seconds=0.2, cursor=3)
        pvp_ran = []

        async def slow_refresh(client, stats, run_id, source):
            await asyncio.sleep(0.3)

        async def pvp(client, stats, start_page, run_id):
            pvp_ran.append(start_page)
            return start_page + 1

        service._run_refresh_strategy = slow_refresh
        service._run_pvp_strategy = pvp
        result = await service.run(source="pvp")

        # Refresh hit the shared deadline: partial completion, PVP skipped,
        # cursor unchanged.
        assert result["status"] == IngestionStatus.COMPLETED.value
        assert pvp_ran == []
        assert service._logs.completed["metadata"]["next_page"] == 3


class TestPvpBudgetAndCursor:
    def _stats(self):
        return {
            "pages_fetched": 0, "records_found": 0, "records_inserted": 0,
            "records_updated": 0, "errors_count": 0, "requests_made": 0,
        }

    async def test_budget_stops_cleanly_and_saves_cursor(self):
        service = _service(pvp_budget=2)
        service._extra_meta = {}
        stats = self._stats()
        pages = []

        class Client:
            async def post(self, url, json=None, params=None):
                pages.append(params["page"])
                stats["requests_made"] += 1
                return type(
                    "Resp", (),
                    {"json": lambda self: {"body": {"last": False, "content": []}}},
                )()

        async def process(client, records, stats_, run_id, page):
            # Simulate detail fetches consuming budget within the page.
            stats_["requests_made"] += 1

        service._process_pvp_page = process
        # Records must be non-empty and not all past, else dataset-complete.
        monkeypatch_records = [{"auction_data": {"auction_date": None}}]
        orig_fetch = service._fetch_list_page

        async def fetch(client, url, api_body, page, page_size, stats_):
            data, _ = await orig_fetch(client, url, api_body, page, page_size, stats_)
            return data, monkeypatch_records

        service._fetch_list_page = fetch
        service._all_past = staticmethod(lambda records: False)

        next_page = await service._run_pvp_strategy(
            Client(), stats, start_page=5, run_id="test"
        )
        # Page 5: 1 list + 1 detail = budget 2 exhausted -> stop at page 6.
        assert pages == [5]
        assert next_page == 6
        assert service._pvp_next_cursor == 6
        assert service._extra_meta["stop_reason"] == "pvp_budget"

    def test_budget_not_exhausted_before_start(self):
        service = _service(pvp_budget=120)
        service._pvp_requests_at_start = None
        assert not service._pvp_budget_exhausted({"requests_made": 999})


class TestRiskFlagDeleteFlush:
    async def test_delete_by_auction_flushes(self):
        session = _FakeSession()
        repo = RiskFlagRepository(session)
        await repo.delete_by_auction(uuid.uuid4())
        assert len(session.executed) == 1
        assert session.flushes == 1
