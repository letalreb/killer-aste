"""
Deduplication of specialist-portal lots against lots already ingested from PVP.

The same court sale is published on PVP and mirrored by the specialist
portals, so a Fallco lot whose procedure already exists as a PVP auction must
not become a second Property/Auction row (it would double-count in the ROI
ranking).  Portals format the same facts differently ("Trib. Modena" vs
"Tribunale di Modena", "244/2024" vs "244/2024 R.G.E."), so matching uses
normalised keys, in decreasing strength:

1. procedure number + normalised street address (street name + civic number)
2. procedure number + city + base price (fallback when an address is missing)

A lot that matches neither key is treated as new.  This is deliberately
conservative: a missed duplicate is visible and mergeable by hand, while a
false merge would silently hide a distinct lot of the same procedure.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Iterable, Optional

_PROCEDURE_RE = re.compile(r"(\d{1,6})\s*/\s*(\d{4})")
_STREET_RE = re.compile(
    r"\b(?:via|viale|piazza|corso|largo|strada|localita|loc|contrada|frazione)\s+"
    r"([a-z' ]+?)\s+(\d{1,5}[a-z]?)\b"
)


def _fold(text: Optional[str]) -> str:
    """Lowercase, strip accents and punctuation, collapse whitespace."""
    if not text:
        return ""
    folded = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    folded = re.sub(r"[^a-z0-9/ ]+", " ", folded.lower())
    return re.sub(r"\s+", " ", folded).strip()


def normalize_procedure(raw: Optional[str]) -> Optional[str]:
    """'R.G.E. 244/2024' / '244 / 2024' -> '244/2024'; None if not a procedure."""
    if not raw:
        return None
    m = _PROCEDURE_RE.search(raw)
    return f"{int(m.group(1))}/{m.group(2)}" if m else None


def normalize_address(raw: Optional[str]) -> Optional[str]:
    """'Via Nonantolana n. 1289/5, Modena' -> 'nonantolana 1289' (street+civic)."""
    folded = _fold(raw)
    if not folded:
        return None
    m = _STREET_RE.search(folded)
    if not m:
        return None
    street = re.sub(r"\s+", " ", m.group(1)).strip()
    street = re.sub(r"\s+n$", "", street)  # "Via X n. 10" -> street "x"
    civic = m.group(2).strip()
    if len(civic) == 5 and civic.isdigit():
        return None  # that was the CAP, not a civic number: no street number
    return f"{street} {civic}".strip() or None


def dedup_keys(
    *,
    procedure_number: Optional[str],
    address: Optional[str],
    city: Optional[str],
    base_price: Optional[Decimal],
) -> set[str]:
    """All match keys for one lot; empty when the procedure is unknown."""
    procedure = normalize_procedure(procedure_number)
    if not procedure:
        return set()
    keys: set[str] = set()
    street = normalize_address(address)
    if street:
        keys.add(f"proc-addr:{procedure}|{street}")
    if city and base_price:
        keys.add(f"proc-city-price:{procedure}|{_fold(city)}|{Decimal(base_price):.0f}")
    return keys


def record_keys(record: dict) -> set[str]:
    """Dedup keys for a {property_data, auction_data} ingestion record."""
    prop, auction = record["property_data"], record["auction_data"]
    return dedup_keys(
        procedure_number=auction.get("procedure_number"),
        address=prop.get("address"),
        city=prop.get("city"),
        base_price=auction.get("base_price"),
    )


def is_duplicate(record: dict, known_keys: Iterable[str]) -> bool:
    """True when any of the record's keys is already known (e.g. from PVP)."""
    return bool(record_keys(record) & set(known_keys))
