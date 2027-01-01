"""OMI market-value estimate: parse, median, fallbacks, ROI confidence."""
import io
import zipfile

from app.core.omi import OmiEstimator, parse_omi_csv, read_omi_bytes
from app.core.roi_engine import ROIEngine
from app.config.settings import load_yaml_config

CSV = """Area_territoriale;Regione;Prov;Comune_descrizione;Zona;Descr_Tipologia;Compr_min;Compr_max
Nord;Lombardia;MI;Milano;B1;Abitazioni civili;3000;4000
Nord;Lombardia;MI;Milano;C1;Abitazioni civili;2000;3000
Nord;Lombardia;MI;Milano;B1;Negozio;4000;6000
Nord;Lombardia;MB;Monza;B1;Abitazioni civili;1800;2200
"""


def test_parse_official_valori_csv():
    quotes = parse_omi_csv(CSV)
    assert len(quotes) == 4
    assert quotes[0].midpoint == 3500


def test_parse_official_zip_prefers_valori():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("Zone.csv", "a;b\n1;2\n")
        zf.writestr("Valori.csv", CSV)
    assert len(read_omi_bytes(buf.getvalue())) == 4


def test_estimate_city_median_times_area():
    est = OmiEstimator(parse_omi_csv(CSV), period="2026/1").estimate(
        city="Milano", province="MI", area_sqm=80, property_type="apartment")
    assert est is not None
    assert est.eur_sqm == 3000  # median of 3500, 2500
    assert est.value == 240_000
    assert est.scope == "comune" and est.confidence == "medium"
    assert est.assumptions()["market_value_source"] == "Agenzia delle Entrate – OMI"
    assert est.assumptions()["market_value_period"] == "2026/1"


def test_estimate_province_fallback_low_confidence():
    est = OmiEstimator(parse_omi_csv(CSV)).estimate(
        city="Cusano Milanino", province="MI", area_sqm=50, property_type="apartment")
    assert est is not None and est.scope == "provincia" and est.confidence == "low"


def test_estimate_none_without_area_city_or_land():
    est = OmiEstimator(parse_omi_csv(CSV))
    assert est.estimate(city="Milano", province="MI", area_sqm=0, property_type="apartment") is None
    assert est.estimate(city=None, province="MI", area_sqm=80, property_type="apartment") is None
    assert est.estimate(city="Milano", province="MI", area_sqm=80, property_type="land") is None
    assert OmiEstimator([]).estimate(
        city="Milano", province="MI", area_sqm=80, property_type="apartment") is None


def test_roi_omi_source_medium_not_assumed_factor():
    engine = ROIEngine(load_yaml_config()["roi"])
    result = engine.calculate(
        base_price=100_000, area_sqm=80, market_value=240_000,
        market_value_assumptions={"market_value_source": "Agenzia delle Entrate – OMI"})
    assert result.assumptions["market_value_assumed"] is False
    assert result.assumptions["market_value_source"].endswith("OMI")
    assert result.assumptions["confidence"] == "medium"
    assert "market_value_omi_estimate" in result.assumptions["confidence_reasons"]


def test_parse_official_csv_with_title_line():
    titled = "Quotazioni Immobiliari : Valori di Mercato - Semestre 2026/1\n" + CSV
    assert len(parse_omi_csv(titled)) == 4


def test_read_gzip_cache():
    import gzip

    assert len(read_omi_bytes(gzip.compress(CSV.encode()))) == 4


def test_committed_cache_available_for_render():
    """The gz cache ships in the repo/image: estimator must load it."""
    from app.core.omi import OmiEstimator

    estimator = OmiEstimator.from_config(load_yaml_config())
    assert estimator.available
    est = estimator.estimate(
        city="Milano", province="MI", area_sqm=80, property_type="apartment")
    assert est is not None and est.value > 0
    assert est.period == "2026/1"
    assert est.assumptions()["market_value_source"] == "Agenzia delle Entrate – OMI"
