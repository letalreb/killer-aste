"""Area C: NL search deterministic parser eval (30 phrases) + LLM guardrails."""
from __future__ import annotations

import pytest

from app.ai.provider import FakeProvider
from app.ai.search import parse_deterministic, parse_search

# (query, expected subset of filters)
EVAL = [
    ("trilocale a Milano sotto 200k con ascensore",
     {"city": "Milano", "province": "MI", "min_rooms": 3, "max_price": 200000,
      "has_elevator": True, "property_type": "apartment"}),
    ("appartamenti in provincia di Monza almeno 80 mq",
     {"province": "MB", "min_area_sqm": 80, "property_type": "apartment"}),
    ("bilocale a Cusano Milanino max 150 mila euro",
     {"city": "Cusano Milanino", "min_rooms": 2, "max_price": 150000}),
    ("villa con giardino a Bergamo sotto 400.000 euro",
     {"property_type": "villa", "has_garden": True, "max_price": 400000}),
    ("negozio a Napoli tra 50.000 e 120.000 euro",
     {"property_type": "commercial", "min_price": 50000, "max_price": 120000}),
    ("appartamento a Roma roi almeno 20%",
     {"city": "Roma", "min_roi": 20}),
    ("aste a Brescia rischio basso entro 30 giorni",
     {"province": "BS", "max_risk_grade": "low", "days_ahead": 30}),
    ("vendite pubbliche a Varese", {"origin": "public", "province": "VA"}),
    ("aste giudiziarie a Torino sotto 100k",
     {"origin": "court", "max_price": 100000}),
    ("quadrilocale con box a Como",
     {"min_rooms": 4, "has_parking": True, "province": "CO"}),
    ("monolocale a Bologna max 80k", {"min_rooms": 1, "max_price": 80000}),
    ("terreno in provincia di Sassari", {"property_type": "land", "province": "SS"}),
    ("capannone industriale a Modena almeno 500 mq",
     {"property_type": "industrial", "min_area_sqm": 500}),
    ("ufficio a Firenze con ascensore",
     {"property_type": "commercial", "has_elevator": True}),
    ("appartamento almeno 3 locali a Padova", {"min_rooms": 3, "province": "PD"}),
    ("casa sopra 80.000 euro a Torino", {"min_price": 80000, "province": "TO"}),
    ("appartamento a Milano budget 250k rendimento minimo 15%",
     {"max_price": 250000, "min_roi": 15}),
    ("trilocale a Lecco questa settimana", {"days_ahead": 7, "province": "LC"}),
    ("bilocale a Pavia questo mese", {"days_ahead": 30, "province": "PV"}),
    ("appartamenti a Genova rischio medio",
     {"max_risk_grade": "medium", "province": "GE"}),
    ("villa a Verona con giardino e box",
     {"property_type": "villa", "has_garden": True, "has_parking": True}),
    ("appartamento senza ascensore a Catania", {"has_elevator": False}),
    ("garage a Milano sotto 30k", {"property_type": "garage", "max_price": 30000}),
    ("appartamento a Vimercate provincia di Monza",
     {"city": "Vimercate", "province": "MB"}),
    ("trilocale almeno 90 mq a Sesto San Giovanni sotto 180 mila",
     {"min_rooms": 3, "min_area_sqm": 90, "max_price": 180000}),
    ("appartamento a Bari entro 3 mesi", {"days_ahead": 90, "province": "BA"}),
    ("negozi a Palermo max 200.000 euro rischio basso",
     {"property_type": "commercial", "max_price": 200000,
      "max_risk_grade": "low"}),
    ("appartamento a Milano sotto 1,5 milioni", {"max_price": 1500000}),
    ("bilocale con posto auto a Monza", {"has_parking": True, "min_rooms": 2}),
    ("aste in provincia di Milano roi almeno 25% rischio basso sotto 300k",
     {"province": "MI", "min_roi": 25, "max_risk_grade": "low",
      "max_price": 300000}),
]


@pytest.mark.parametrize("query,expected", EVAL)
def test_deterministic_eval(query, expected):
    result = parse_deterministic(query)
    got = result.filters.model_dump(exclude_none=True)
    for key, value in expected.items():
        assert got.get(key) == value, f"{query}: {key}={got.get(key)} != {value} ({got})"
    assert result.source == "deterministic"
    assert result.chips, "chips must mirror filters"


def test_unsupported_surfaced_not_invented():
    result = parse_deterministic("villa con piscina e vista mare in Toscana")
    assert result.filters.property_type == "villa"
    assert result.filters.province is None  # region is not a province filter
    assert any("piscina" in u for u in result.unsupported)
    assert any("toscana" in u for u in result.unsupported)


def test_no_filters_recognised_is_honest():
    result = parse_deterministic("qualcosa di bello")
    assert result.filters.model_dump(exclude_none=True) == {}
    assert "Nessun filtro" in result.interpretation


@pytest.mark.asyncio
async def test_llm_path_validates_and_drops_invented_numbers():
    provider = FakeProvider({
        "filters": {
            "province": "MI", "city": "Milano", "property_type": "apartment",
            "min_rooms": 3, "max_price": 999999,  # invented: not in query
            "min_roi": 20,
        },
        "ambiguities": [], "unsupported": ["piscina"],
    })
    result = await parse_search(
        "trilocale a Milano roi almeno 20% con piscina", provider=provider
    )
    assert result.source == "llm"
    assert result.filters.min_rooms == 3
    assert result.filters.min_roi == 20
    assert result.filters.max_price is None  # dropped by numeric verification
    assert any("max_price" in u for u in result.unsupported)


@pytest.mark.asyncio
async def test_llm_failure_falls_back_to_deterministic():
    class BrokenProvider:
        name = "broken"

        async def complete_json(self, *, system, user):
            raise RuntimeError("boom")

    result = await parse_search(
        "bilocale a Milano sotto 150k", provider=BrokenProvider()
    )
    assert result.source == "deterministic"
    assert result.filters.max_price == 150000


@pytest.mark.asyncio
async def test_llm_invalid_output_falls_back():
    provider = FakeProvider({"filters": {"province": "XX", "property_type": "castle"}})
    result = await parse_search("bilocale a Milano", provider=provider)
    assert result.source == "deterministic"
    assert result.filters.city == "Milano"
