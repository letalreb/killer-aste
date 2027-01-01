"""Agenzia delle Entrate OMI quotations: local cache + market-value estimate.

Source/terms (verified 2027-01-01): OMI consultation/download services are
CC BY 4.0; reuse must cite «Agenzia delle Entrate – OMI».  The official
download service produces a ZIP with Zone/Valori CSV files (semester,
municipality, OMI zone, typology, min/max €/m²).  This module never scrapes
the consultation UI: operators import that official CSV/ZIP once with
``scripts/import_omi.py`` (or point ``OMI_QUOTATIONS_PATH`` at it), and
ingestion reads only the local cache — zero requests to Agenzia per auction.

Estimate = median of zone midpoints for the municipality (province fallback)
× known area.  It is a larga-massima indication, not a perizia: metadata
carries source, period, €/m² range and confidence, and callers must keep the
declared ×factor fallback when no quotation/area/city is available.
"""
from __future__ import annotations

import csv
import io
import os
import statistics
import zipfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.core.geo_it import normalize

SOURCE_LABEL = "Agenzia delle Entrate – OMI"
DEFAULT_CACHE = Path(__file__).resolve().parents[1] / "data" / "omi_valori.csv"

# killer-aste property_type -> keywords in OMI Descr_Tipologia
_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "apartment": ("abitazioni civili", "abitazioni di tipo economico", "abitazioni signorili"),
    "villa": ("ville e villini", "abitazioni civili"),
    "commercial": ("negoz", "centri commerciali", "uffici"),
    "industrial": ("capannoni industriali", "capannoni tipici", "laboratori"),
    "garage": ("box", "posti auto", "autorimesse"),
    "other": ("abitazioni civili", "abitazioni di tipo economico"),
    # land: OMI has no buildable-land quotations -> declared fallback.
}


@dataclass(frozen=True)
class OmiQuote:
    city: str
    province: str
    zone: str
    typology: str
    eur_sqm_min: float
    eur_sqm_max: float

    @property
    def midpoint(self) -> float:
        return (self.eur_sqm_min + self.eur_sqm_max) / 2


@dataclass(frozen=True)
class MarketEstimate:
    value: float
    eur_sqm: float
    eur_sqm_min: float
    eur_sqm_max: float
    zones: int
    scope: str  # comune | provincia
    confidence: str  # medium | low
    period: str | None

    def assumptions(self) -> dict:
        return {
            "market_value_source": SOURCE_LABEL,
            "market_value_estimated": True,
            "market_value_period": self.period,
            "market_value_eur_sqm": round(self.eur_sqm, 2),
            "market_value_eur_sqm_min": round(self.eur_sqm_min, 2),
            "market_value_eur_sqm_max": round(self.eur_sqm_max, 2),
            "market_value_zones": self.zones,
            "market_value_scope": self.scope,
            "market_value_confidence": self.confidence,
        }


def _num(value: str | None) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(".", "").replace(",", ".") if "," in str(value) else str(value).strip()
    try:
        out = float(text)
    except ValueError:
        return None
    return out if out > 0 else None


def _pick(row: dict, *names: str) -> str:
    lowered = {str(k).strip().lower(): (v or "") for k, v in row.items() if k}
    for name in names:
        if lowered.get(name):
            return str(lowered[name]).strip()
    return ""


def parse_omi_csv(text: str) -> list[OmiQuote]:
    """Parse an official OMI Valori CSV (semicolon or comma, either casing)."""
    sample = text[:4096]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    quotes: list[OmiQuote] = []
    for row in reader:
        lo = _num(_pick(row, "compr_min", "comprmin"))
        hi = _num(_pick(row, "compr_max", "comprmax"))
        city = _pick(row, "comune_descrizione", "comune")
        if lo is None or hi is None or not city:
            continue
        quotes.append(OmiQuote(
            city=city,
            province=_pick(row, "prov", "provincia").upper(),
            zone=_pick(row, "zona"),
            typology=_pick(row, "descr_tipologia", "tipologia"),
            eur_sqm_min=min(lo, hi),
            eur_sqm_max=max(lo, hi),
        ))
    return quotes


def read_omi_bytes(data: bytes) -> list[OmiQuote]:
    """CSV bytes or the official ZIP (uses the Valori CSV inside)."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            valori = [n for n in names if "valori" in n.lower()] or names
            if not valori:
                return []
            data = zf.read(valori[0])
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            return parse_omi_csv(data.decode(encoding))
        except UnicodeDecodeError:
            continue
    return []


def cache_path(config: dict | None = None) -> Path:
    env = os.environ.get("OMI_QUOTATIONS_PATH")
    if env:
        return Path(env)
    cfg = ((config or {}).get("market_value") or {}).get("omi") or {}
    return Path(cfg.get("cache_path") or DEFAULT_CACHE)


@lru_cache(maxsize=4)
def _load_cached(path_str: str, mtime: float) -> tuple[OmiQuote, ...]:
    path = Path(path_str)
    if not path.exists():
        return ()
    return tuple(read_omi_bytes(path.read_bytes()))


def load_quotes(config: dict | None = None) -> tuple[OmiQuote, ...]:
    path = cache_path(config)
    mtime = path.stat().st_mtime if path.exists() else 0.0
    return _load_cached(str(path), mtime)


class OmiEstimator:
    def __init__(self, quotes, period: str | None = None) -> None:
        self._quotes = list(quotes)
        self._period = period or os.environ.get("OMI_QUOTATIONS_PERIOD")

    @classmethod
    def from_config(cls, config: dict | None = None) -> "OmiEstimator":
        cfg = ((config or {}).get("market_value") or {}).get("omi") or {}
        period = cfg.get("period")
        if not period:
            sidecar = cache_path(config).with_suffix(".period")
            if sidecar.exists():
                period = sidecar.read_text(encoding="utf-8").strip() or None
        return cls(load_quotes(config), period=period)

    @property
    def available(self) -> bool:
        return bool(self._quotes)

    def estimate(self, *, city: str | None, province: str | None,
                 area_sqm: float, property_type: str) -> MarketEstimate | None:
        keywords = _TYPE_KEYWORDS.get(property_type or "other")
        if not keywords or not city or not area_sqm or area_sqm <= 0 or not self._quotes:
            return None
        typed = [q for q in self._quotes
                 if any(k in normalize(q.typology) for k in keywords)]
        city_key = normalize(city)
        rows = [q for q in typed if normalize(q.city) == city_key
                and (not province or q.province == province.upper())]
        scope, confidence = "comune", "medium"
        if not rows and province:
            rows = [q for q in typed if q.province == province.upper()]
            scope, confidence = "provincia", "low"
        if not rows:
            return None
        eur_sqm = statistics.median(q.midpoint for q in rows)
        return MarketEstimate(
            value=round(eur_sqm * area_sqm, 2),
            eur_sqm=eur_sqm,
            eur_sqm_min=min(q.eur_sqm_min for q in rows),
            eur_sqm_max=max(q.eur_sqm_max for q in rows),
            zones=len({(q.city, q.zone) for q in rows}),
            scope=scope,
            confidence=confidence,
            period=self._period,
        )
