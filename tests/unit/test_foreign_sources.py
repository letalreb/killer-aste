"""Foreign sources: BOE adapter/compliance, FINA blocked. No network."""
from decimal import Decimal

import pytest

from app.config.settings import load_yaml_config
from app.ingestion.specialist.boe import (
    BoeProgress, BoeSource, external_id_from_url, parse_detail, parse_listing_links,
)
from app.ingestion.specialist.compliance import SOURCES, ScrapingNotAllowed, assert_scraping_allowed
from app.ingestion.specialist.fixtures import (
    BOE_DETAIL_HTML, BOE_DETAIL_URL, BOE_LISTING_HTML, BOE_LISTING_URL,
)


class TestCompliance:
    def test_fina_blocked_by_terms(self):
        assert SOURCES["fina"].scraping_allowed is False
        with pytest.raises(ScrapingNotAllowed):
            assert_scraping_allowed("fina")
        assert load_yaml_config()["specialist_sources"]["fina"]["enabled"] is False

    def test_boe_allowed_under_reuse_licence(self):
        assert assert_scraping_allowed("boe").scraping_allowed is True
        cfg = load_yaml_config()["specialist_sources"]["boe"]
        assert cfg["enabled"] is True and len(cfg["list_urls"]) == 10
        assert cfg["max_items_per_run"] == 20
        assert all("subastas.boe.es" in u for u in cfg["list_urls"])


class TestBoeParsing:
    def test_listing_links_dedup_and_clean(self):
        links = parse_listing_links(BOE_LISTING_HTML, BOE_LISTING_URL)
        assert [c for _, c in links] == ["SUB-JA-2027-999001", "SUB-JA-2027-999002-lote2"]
        assert "idBus" not in links[0][0]

    def test_external_id(self):
        assert external_id_from_url(BOE_DETAIL_URL) == "SUB-JA-2027-999001"
        assert external_id_from_url("https://subastas.boe.es/ayuda.php") is None

    def test_detail_record(self):
        rec = parse_detail(BOE_DETAIL_HTML, BOE_DETAIL_URL)
        prop, auction = rec["property_data"], rec["auction_data"]
        assert prop["source"] == auction["source"] == "boe"
        assert prop["city"] == "Alicante" and prop["province"] is None
        assert prop["region"] == "Alicante/Alacant"
        assert prop["property_type"] == "apartment"
        assert prop["area_sqm"] == Decimal("85.50")
        assert prop["market_value_estimate"] == Decimal("150000.00")
        assert prop["extra"]["country"] == "ES"
        assert "Agencia Estatal" in prop["extra"]["attribution"]
        assert auction["base_price"] == Decimal("120000.00")
        assert auction["minimum_bid"] is None  # Sin puja mínima
        assert auction["deposit_required"] == Decimal("6000.00")
        assert auction["auction_deadline"].strftime("%Y-%m-%d") == "2027-03-02"
        assert auction["source_url"] == BOE_DETAIL_URL

    def test_non_real_estate_skipped(self):
        html = BOE_DETAIL_HTML.replace("Inmueble (Vivienda)", "Vehículo (Turismo)")
        assert parse_detail(html, BOE_DETAIL_URL) is None


@pytest.mark.asyncio
async def test_boe_fetch_respects_known_and_cap():
    class Resp:
        def __init__(self, text): self.text = text
        def raise_for_status(self): pass
    class Client:
        requests_made = 0
        async def get(self, url):
            self.requests_made += 1
            return Resp(BOE_LISTING_HTML if "busqueda" in url else BOE_DETAIL_HTML)
    src = BoeSource({"list_urls": [BOE_LISTING_URL], "max_items_per_run": 1})
    progress = BoeProgress()
    records = [r async for r in src.fetch(Client(), set(), progress)]
    assert len(records) == 1 and progress.fetched == 1
