"""Offline geocoding fallback for lots without source coordinates.

Cascade, always declared via ``coordinate_precision`` so the UI never
fakes precision:

1. ``exact``        — latitude/longitude from the source, untouched.
2. ``municipality`` — centroid of the comune (name+province match,
   accent/case-insensitive; a nationally unique name also matches when
   the province is missing or stale, e.g. pre-reform Sardinian siglas).
3. ``province``     — centroid of the provincia (sigla or full name).
4. ``None``         — no position; the lot stays off the map and is
   counted as such.

Data: committed centroid caches in ``app/data/centroidi_*.csv``
(ISTAT boundaries via geojson-italy, CC BY 4.0 — see
``app/data/centroidi_README.txt``).  Pure local lookup, cached after
first load: zero requests to Nominatim/Google per auction or per user.
Coverage is Italy only; foreign sources (Spain BOE) are never matched
against Italian comuni, so a Spanish city that shares a name with an
Italian comune cannot land on the wrong side of the Mediterranean.
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from app.core.geo_it import normalize

_DATA_DIR = Path(__file__).resolve().parents[1] / "data"

Precision = Literal["exact", "municipality", "province"]

# Sources whose lots are outside Italy: never Italian-geocode them.
FOREIGN_SOURCES = frozenset({"boe"})

# Province names as they appear in notices vs the ISTAT prov_name.
_PROVINCE_ALIASES = {
    "monza e brianza": "MB",
    "monza brianza": "MB",
    "forli cesena": "FC",
    "pesaro urbino": "PU",
    "reggio emilia": "RE",
    "reggio nell emilia": "RE",
    "reggio calabria": "RC",
    "verbano cusio ossola": "VB",
    "barletta andria trani": "BT",
    "massa carrara": "MS",
    "sud sardegna": "CI",
    "medio campidano": "VS",
    "ogliastra": "OG",
    "gallura": "OT",
}


@dataclass(frozen=True)
class GeocodeResult:
    latitude: float
    longitude: float
    precision: Precision


@dataclass(frozen=True)
class _Centroid:
    name: str
    province: str  # sigla
    latitude: float
    longitude: float


@lru_cache(maxsize=1)
def _comuni() -> dict[str, list[_Centroid]]:
    idx: dict[str, list[_Centroid]] = {}
    path = _DATA_DIR / "centroidi_comuni.csv"
    if not path.exists():
        return idx
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            centroid = _Centroid(
                name=row["comune"], province=row["provincia"],
                latitude=float(row["lat"]), longitude=float(row["lon"]),
            )
            # Bilingual names ("Bolzano/Bozen") indexed under each part.
            for variant in {row["comune"], *row["comune"].split("/")}:
                idx.setdefault(_key(variant), []).append(centroid)
    return idx


@lru_cache(maxsize=1)
def _province() -> dict[str, _Centroid]:
    """Keyed by sigla and by normalised full name."""
    idx: dict[str, _Centroid] = {}
    path = _DATA_DIR / "centroidi_province.csv"
    if not path.exists():
        return idx
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter=";"):
            centroid = _Centroid(
                name=row["provincia"], province=row["sigla"],
                latitude=float(row["lat"]), longitude=float(row["lon"]),
            )
            idx[row["sigla"]] = centroid
            idx[normalize(row["provincia"])] = centroid
    return idx


def province_sigla(province: Optional[str]) -> Optional[str]:
    """'MI', 'Milano', 'Monza e della Brianza' -> sigla, else None."""
    if not province:
        return None
    text = province.strip()
    idx = _province()
    if len(text) == 2 and text.upper() in idx:
        return text.upper()
    key = normalize(text)
    if key in idx:
        return idx[key].province
    return _PROVINCE_ALIASES.get(key)


def _key(name: str) -> str:
    """Index/query key: geo_it normalisation, apostrophes dropped so
    "CITTA'" (typed accent) matches "Città" and "D Ezzelino" matches
    "d'Ezzelino"."""
    return normalize(name).replace("'", "").replace("  ", " ").strip()


def _clean_city(city: str) -> str:
    """'Comune di Como (CO)' -> 'Como'."""
    text = re.sub(r"\([^)]*\)", " ", city)
    text = re.sub(r"^\s*comune\s+di\s+", "", text, flags=re.IGNORECASE)
    return text.strip(" ,;-")


def resolve(
    *,
    city: Optional[str] = None,
    province: Optional[str] = None,
    latitude=None,
    longitude=None,
    source: Optional[str] = None,
) -> Optional[GeocodeResult]:
    """Declared-precision position for a lot, or None if unlocatable."""
    if latitude is not None and longitude is not None:
        return GeocodeResult(float(latitude), float(longitude), "exact")
    if source in FOREIGN_SOURCES:
        return None

    sigla = province_sigla(province)
    if city:
        matches = _comuni().get(_key(_clean_city(city)), [])
        chosen = None
        if sigla:
            chosen = next((c for c in matches if c.province == sigla), None)
        if chosen is None and len({(c.name, c.province) for c in matches}) == 1:
            chosen = matches[0]
        if chosen is not None:
            return GeocodeResult(
                chosen.latitude, chosen.longitude, "municipality")

    if sigla:
        centroid = _province()[sigla]
        return GeocodeResult(centroid.latitude, centroid.longitude, "province")
    return None
