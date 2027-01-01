"""Offline geocoding fallback: declared-precision cascade (no network)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from app.api.schemas import PropertyOut
from app.core.geocoding import province_sigla, resolve


class TestResolve:
    def test_exact_coordinates_untouched(self):
        result = resolve(city="Como", province="CO",
                         latitude=Decimal("45.1"), longitude=Decimal("9.2"))
        assert result.precision == "exact"
        assert (result.latitude, result.longitude) == (45.1, 9.2)

    def test_municipality_centroid_name_and_province(self):
        result = resolve(city="Como", province="CO")
        assert result.precision == "municipality"
        assert abs(result.latitude - 45.80) < 0.05
        assert abs(result.longitude - 9.08) < 0.05

    def test_normalisation_accents_case_and_prefix(self):
        result = resolve(city="comune di CITTA' DI CASTELLO", province="pg")
        assert result.precision == "municipality"
        assert abs(result.latitude - 43.44) < 0.05

    def test_bilingual_name_matches_each_part(self):
        assert resolve(city="Bozen", province="BZ").precision == "municipality"
        assert resolve(city="Bolzano", province="BZ").precision == "municipality"

    def test_unique_name_without_province(self):
        assert resolve(city="Aprica").precision == "municipality"

    def test_ambiguous_name_needs_province(self):
        # "San Giorgio" exists in several provinces: without a matching
        # province it must not guess a comune.
        assert resolve(city="San Giorgio") is None
        result = resolve(city="San Giorgio", province="MI")
        assert result.precision == "province"

    def test_province_fallback_sigla_and_full_name(self):
        by_sigla = resolve(city="Comune Inesistente", province="MI")
        by_name = resolve(city=None, province="Milano")
        assert by_sigla.precision == by_name.precision == "province"
        assert by_sigla.latitude == by_name.latitude

    def test_unknown_everything_stays_unmapped(self):
        assert resolve(city="Nowhere", province="XX") is None
        assert resolve() is None

    def test_foreign_source_never_italian_geocoded(self):
        # BOE lots: even a city sharing an Italian comune name stays out.
        assert resolve(city="Como", province="CO", source="boe") is None
        exact = resolve(source="boe", latitude=40.4, longitude=-3.7)
        assert exact.precision == "exact"


class TestProvinceSigla:
    def test_sigla_name_and_aliases(self):
        assert province_sigla("mi") == "MI"
        assert province_sigla("Milano") == "MI"
        assert province_sigla("Monza e della Brianza") == "MB"
        assert province_sigla("Forlì-Cesena") == "FC"
        assert province_sigla("Reggio Emilia") == "RE"
        assert province_sigla("Madrid") is None
        assert province_sigla(None) is None


def _property(**overrides) -> PropertyOut:
    base = dict(
        id=uuid.uuid4(), external_id="x1", source="pvp",
        property_type="apartment",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    return PropertyOut(**{**base, **overrides})


class TestPropertyOutFallback:
    def test_missing_coordinates_filled_with_declared_precision(self):
        prop = _property(city="Como", province="CO")
        assert prop.coordinate_precision == "municipality"
        assert prop.latitude is not None and prop.longitude is not None

    def test_source_coordinates_stay_exact(self):
        prop = _property(city="Como", province="CO",
                         latitude=Decimal("45.1"), longitude=Decimal("9.2"))
        assert prop.coordinate_precision == "exact"
        assert prop.latitude == Decimal("45.1")

    def test_unlocatable_stays_none(self):
        prop = _property(city="Nowhere", province="XX")
        assert prop.coordinate_precision is None
        assert prop.latitude is None and prop.longitude is None

    def test_boe_property_not_filled_from_italian_dataset(self):
        prop = _property(source="boe", city="Como", province="CO")
        assert prop.coordinate_precision is None
        assert prop.latitude is None
