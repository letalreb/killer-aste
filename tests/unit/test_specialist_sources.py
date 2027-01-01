"""Specialist portals: compliance gate, Fallco parsing/fetch, PVP dedup.

No network: Fallco pages are the synthetic fixtures, the HTTP client is fake.
"""
from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from app.config.settings import load_yaml_config
from app.ingestion.http_client import AccessDenied
from app.ingestion.specialist.compliance import (
    SOURCES,
    ScrapingNotAllowed,
    assert_scraping_allowed,
)
from app.ingestion.specialist.dedup import (
    dedup_keys,
    is_duplicate,
    normalize_address,
    normalize_procedure,
)
from app.ingestion.specialist.fallco import (
    FallcoProgress,
    FallcoSource,
    external_id_from_url,
    parse_detail,
    parse_listing_links,
)
from app.ingestion.specialist.fixtures import (
    DETAIL_HTML,
    DETAIL_URL,
    LISTING_HTML,
    LISTING_URL,
)
from scripts.run_ingestion import _parse_args


class TestCompliance:
    @pytest.mark.parametrize("name", ["astalegale", "astegiudiziarie", "gobid"])
    def test_blocked_sources_are_refused(self, name):
        assert SOURCES[name].scraping_allowed is False
        with pytest.raises(ScrapingNotAllowed):
            assert_scraping_allowed(name)

    def test_fallco_and_boe_are_the_allowed_sources(self):
        assert assert_scraping_allowed("fallco").scraping_allowed is True
        assert assert_scraping_allowed("boe").scraping_allowed is True
        with pytest.raises(ScrapingNotAllowed):
            assert_scraping_allowed("unknown-portal")

    def test_config_ships_blocked_sources_disabled_fallco_enabled(self):
        cfg = load_yaml_config()["specialist_sources"]
        for name in SOURCES:
            if name not in ("fallco", "boe"):
                assert cfg[name]["enabled"] is False, name
        assert cfg["fallco"]["enabled"] is True
        assert cfg["boe"]["enabled"] is True
        assert cfg["fallco"]["list_urls"]
        assert all("ricerca.html?filter=macro|527" in u
                   for u in cfg["fallco"]["list_urls"])


class TestFallcoParsing:
    def test_listing_links_deduplicated_and_filtered(self):
        links = parse_listing_links(LISTING_HTML, LISTING_URL)
        assert [code for _, code in links] == ["9990001", "9990002"]
        assert links[0][0] == DETAIL_URL

    def test_external_id_from_url(self):
        assert external_id_from_url(DETAIL_URL) == "9990001"
        assert external_id_from_url("https://www.fallcoaste.it/admin/x.html") is None
        # Institute subdomains use /avviso-vendita/ (verified live 2026-12-28)
        assert external_id_from_url(
            "https://astebook.fallcoaste.it/avviso-vendita/lotto-1-settala-mi-1743948.html"
        ) == "1743948"

    def test_detail_record_fields(self):
        record = parse_detail(DETAIL_HTML, DETAIL_URL)
        prop, auction = record["property_data"], record["auction_data"]
        assert prop["external_id"] == auction["external_id"] == "9990001"
        assert prop["source"] == auction["source"] == "fallco"
        assert prop["city"] == "Modena" and prop["province"] == "MO"
        assert prop["postal_code"] == "41100"
        assert prop["property_type"] == "apartment"
        assert prop["area_sqm"] == Decimal("70.06")
        assert prop["market_value_estimate"] == Decimal("102000.00")
        assert auction["court"] == "Tribunale di Modena"
        assert auction["procedure_number"] == "244/2024"
        assert auction["base_price"] == Decimal("76500.00")
        assert auction["minimum_bid"] == Decimal("57375.00")
        assert auction["bid_increment"] == Decimal("1000.00")
        assert auction["auction_type"] == "asincrona_telematica"
        assert auction["status"] == "scheduled"
        assert auction["auction_date"].strftime("%Y-%m-%d %H:%M") == "2027-02-17 10:09"
        assert auction["auction_deadline"].strftime("%Y-%m-%d") == "2027-02-16"
        assert auction["source_url"] == DETAIL_URL

    def test_non_real_estate_lot_is_skipped(self):
        html = DETAIL_HTML.replace("IMMOBILI", "MOBILI")
        assert parse_detail(html, DETAIL_URL) is None

    def test_page_without_codice_vendita_is_skipped(self):
        html = DETAIL_HTML.replace("9990001", "x")
        assert parse_detail(html, "https://www.fallcoaste.it/vendita/senza-id.html") is None


class FakeClient:
    def __init__(self, pages: dict[str, str], deny: set[str] = frozenset()):
        self.pages, self.deny, self.calls = pages, deny, []

    async def get(self, url, params=None, **_):
        self.calls.append(url)
        if url in self.deny:
            raise AccessDenied("HTTP 403 – source refused access; run stopped")
        status = 200 if url in self.pages else 404
        return httpx.Response(
            status, text=self.pages.get(url, ""), request=httpx.Request("GET", url)
        )


def _site() -> FakeClient:
    return FakeClient({LISTING_URL: LISTING_HTML, DETAIL_URL: DETAIL_HTML})


async def _collect(src, client, known=frozenset()):
    progress = FallcoProgress()
    records = [r async for r in src.fetch(client, set(known), progress)]
    return records, progress


class TestFallcoFetch:
    async def test_fetches_unknown_lots_and_counts_errors(self):
        # Second listing link (9990002) has no fixture page -> 404 -> error.
        records, progress = await _collect(
            FallcoSource({"list_urls": [LISTING_URL]}), _site()
        )
        assert [r["auction_data"]["external_id"] for r in records] == ["9990001"]
        assert progress.fetched == 1 and progress.errors == 1

    async def test_known_lots_are_not_fetched_again(self):
        client = _site()
        records, progress = await _collect(
            FallcoSource({"list_urls": [LISTING_URL]}), client, known={"9990001"}
        )
        assert records == [] and progress.skipped_known == 1
        assert DETAIL_URL not in client.calls

    async def test_no_list_urls_means_no_requests(self):
        client = _site()
        records, progress = await _collect(FallcoSource({}), client)
        assert records == [] and client.calls == [] and progress.notes

    async def test_403_aborts_instead_of_being_swallowed(self):
        client = FakeClient({LISTING_URL: LISTING_HTML}, deny={DETAIL_URL})
        with pytest.raises(AccessDenied):
            await _collect(FallcoSource({"list_urls": [LISTING_URL]}), client)

    async def test_max_items_per_run_caps_detail_fetches(self):
        client = _site()
        _, progress = await _collect(
            FallcoSource({"list_urls": [LISTING_URL], "max_items_per_run": 1}), client
        )
        assert progress.fetched == 1 and progress.errors == 0


class TestDedup:
    def test_normalize_procedure(self):
        assert normalize_procedure("R.G.E. 244/2024") == "244/2024"
        assert normalize_procedure("244 / 2024") == "244/2024"
        assert normalize_procedure("LOTTO UNICO") is None
        assert normalize_procedure(None) is None

    def test_normalize_address(self):
        assert normalize_address("Via Esempio, 10, 41100 Modena MO, Italia") == "esempio 10"
        assert normalize_address("Via Nonantolana n. 1289/5, Modena") == "nonantolana 1289"
        assert normalize_address(None) is None

    def test_fallco_lot_matches_same_pvp_procedure_and_address(self):
        pvp_keys = dedup_keys(
            procedure_number="244/2024",
            address="Via Esempio 10, Modena",
            city="Modena",
            base_price=Decimal("76500"),
        )
        record = parse_detail(DETAIL_HTML, DETAIL_URL)
        assert is_duplicate(record, pvp_keys)

    def test_same_procedure_different_lot_is_not_a_duplicate(self):
        pvp_keys = dedup_keys(
            procedure_number="244/2024",
            address="Via Altra 99, Modena",
            city="Modena",
            base_price=Decimal("30000"),
        )
        record = parse_detail(DETAIL_HTML, DETAIL_URL)
        assert not is_duplicate(record, pvp_keys)

    def test_unknown_procedure_never_deduplicates(self):
        assert dedup_keys(
            procedure_number=None, address="Via Esempio 10",
            city="Modena", base_price=Decimal("1"),
        ) == set()


def test_cli_accepts_specialist_source():
    assert _parse_args(["--source", "specialist"]).source == "specialist"


class TestSpecialistStrategy:
    """Service-level wiring with fakes: no DB, no network (dry-run fixtures)."""

    def _service(self, cfg, pvp_keys=frozenset()):
        from app.ingestion.ingestion_service import IngestionService

        svc = IngestionService.__new__(IngestionService)
        svc._yaml_cfg = {"specialist_sources": cfg}
        svc._is_dry_run = True
        svc._extra_meta = {}
        svc.stored = []

        class FakeAuctions:
            async def pvp_dedup_keys(self):
                return set(pvp_keys)

        async def fake_store(record, stats):
            svc.stored.append(record)
            stats["records_inserted"] += 1

        svc._auctions = FakeAuctions()
        svc._store_public_record = fake_store
        return svc

    def _stats(self):
        return {"records_found": 0, "records_inserted": 0,
                "records_updated": 0, "errors_count": 0, "requests_made": 0}

    async def test_dry_run_stores_fixture_lot(self):
        svc = self._service({"fallco": {"enabled": False, "list_urls": []}})
        stats = self._stats()
        await svc._run_specialist_strategy(None, stats, "run1", explicit=True)
        assert [r["auction_data"]["external_id"] for r in svc.stored] == [
            "9990001", "SUB-JA-2027-999001"]
        assert svc._extra_meta["specialist_stats:fallco"]["duplicates_of_pvp"] == 0

    async def test_lot_already_on_pvp_is_not_stored_twice(self):
        pvp_keys = dedup_keys(
            procedure_number="244/2024", address="Via Esempio 10, Modena",
            city="Modena", base_price=Decimal("76500"),
        )
        svc = self._service(
            {"fallco": {"enabled": False, "list_urls": []}}, pvp_keys=pvp_keys
        )
        await svc._run_specialist_strategy(None, self._stats(), "run1", explicit=True)
        # Fallco duplicate is dropped; the foreign BOE lot cannot duplicate PVP.
        assert [r["auction_data"]["source"] for r in svc.stored] == ["boe"]
        assert svc._extra_meta["specialist_stats:fallco"]["duplicates_of_pvp"] == 1

    async def test_enabling_a_blocked_source_is_refused(self):
        svc = self._service({"astalegale": {"enabled": True},
                             "fallco": {"enabled": False, "list_urls": []}})
        await svc._run_specialist_strategy(None, self._stats(), "run1", explicit=False)
        assert svc.stored == []
        assert "Disallow" in svc._extra_meta["specialist_refused:astalegale"]


class TestFallcoCoverage:
    def test_page_url_adds_page_param(self):
        from app.ingestion.specialist.fallco import _page_url
        url = "https://www.fallcoaste.it/ricerca.html?filter=macro|527^tribunale|26"
        assert _page_url(url, 1) == url
        assert _page_url(url, 2).endswith("&page=2")

    def test_interleave_round_robin_across_courts(self):
        from app.ingestion.specialist.fallco import _interleave
        groups = [[("a1", "1"), ("a2", "2")], [("b1", "3")], [("c1", "4"), ("c2", "5")]]
        assert [c for _, c in _interleave(groups)] == ["1", "3", "4", "2", "5"]
