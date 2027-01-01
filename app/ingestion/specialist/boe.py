"""
Portal de Subastas BOE (subastas.boe.es) — Spanish public auctions.

Compliance (checked 2027-01-01, see compliance.py): the Agencia Estatal
BOE reuse conditions (aviso legal, licence type approved 2024-06-27)
expressly allow reuse of documents on its electronic headquarters for
commercial and non-commercial purposes, including extraction and derived
value-added services, citing "Basado en datos de la Agencia Estatal
Boletín Oficial del Estado" with a link to boe.es.  robots.txt on
subastas.boe.es is "Disallow: /" (anti-indexing); ingestion therefore
stays deliberately small and polite (few configured provinces, low
per-run cap, PoliteHTTPClient delays/daily cap, stop on 403/429) and
relies on the reuse licence, not on bulk crawling.

Hard exclusions: Registro de la Propiedad documents/certifications are
never fetched or reproduced (their incorporation into databases is
forbidden), and personal data (debtor/creditor names, exact registry
data) is not stored — only lot metadata from the public detail sheet
plus the official link.

Detail pages: /detalleSubasta.php?idSub=SUB-XX-YYYY-NNNNNN[&idLote=N]
present label/value tables (Identificador, Tipo de subasta, Fecha de
inicio/conclusión, Valor subasta, Tasación, Puja mínima, Importe del
depósito, Localidad, Provincia, Código Postal, Situación posesoria…).
The parser is label-driven like Fallco's.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import AsyncIterator, Optional
from urllib.parse import parse_qs, urljoin, urlparse
from zoneinfo import ZoneInfo

import structlog
from bs4 import BeautifulSoup

from app.ingestion.http_client import AccessDenied, DailyCap, PoliteHTTPClient, RateLimited

log = structlog.get_logger(__name__)
_TZ = ZoneInfo("Europe/Madrid")

_ID_RE = re.compile(r"^SUB-[A-Z]{2,3}-\d{4}-\d+$")
_MONEY_RE = re.compile(r"([\d.]+(?:,\d{1,2})?)")
_DATE_RE = re.compile(r"(\d{2})-(\d{2})-(\d{4})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?")
_AREA_RE = re.compile(r"([\d.]+(?:,\d+)?)\s*m(?:2|²)\b", re.IGNORECASE)

ATTRIBUTION = "Basado en datos de la Agencia Estatal Boletín Oficial del Estado"

_LABELS: dict[str, str] = {
    "identificador": "external_id",
    "tipo de subasta": "sale_type",
    "fecha de inicio": "start_date",
    "fecha de conclusión": "auction_deadline",
    "fecha de conclusion": "auction_deadline",
    "valor subasta": "base_price",
    "tasación": "market_value",
    "tasacion": "market_value",
    "puja mínima": "minimum_bid",
    "puja minima": "minimum_bid",
    "tramos entre pujas": "bid_increment",
    "importe del depósito": "deposit_required",
    "importe del deposito": "deposit_required",
    "cantidad reclamada": "claimed_amount",
    "anuncio boe": "announcement",
    "localidad": "city",
    "provincia": "province_name",
    "código postal": "postal_code",
    "codigo postal": "postal_code",
    "dirección": "address",
    "direccion": "address",
    "situación posesoria": "possession",
    "situacion posesoria": "possession",
    "cargas": "encumbrances",
    "lotes": "lots",
}

_PROPERTY_KEYWORDS: list[tuple[str, str]] = [
    ("vivienda", "apartment"), ("piso", "apartment"),
    ("apartamento", "apartment"), ("chalet", "villa"),
    ("casa", "villa"), ("local comercial", "commercial"),
    ("oficina", "commercial"), ("nave industrial", "industrial"),
    ("nave", "industrial"), ("finca rústica", "land"),
    ("finca rustica", "land"), ("solar", "land"), ("terreno", "land"),
    ("garaje", "garage"), ("plaza de garaje", "garage"),
]


@dataclass
class BoeProgress:
    fetched: int = 0
    skipped_known: int = 0
    skipped_non_real_estate: int = 0
    errors: int = 0
    notes: list[str] = field(default_factory=list)


def external_id_from_url(url: str) -> Optional[str]:
    """SUB-XX-YYYY-NNNNNN (plus -loteN) from a detalleSubasta.php URL."""
    parsed = urlparse(url)
    if "detalleSubasta.php" not in parsed.path:
        return None
    qs = parse_qs(parsed.query)
    sub = (qs.get("idSub") or [None])[0]
    if not sub or not _ID_RE.match(sub):
        return None
    lote = (qs.get("idLote") or [None])[0]
    return f"{sub}-lote{lote}" if lote and lote.isdigit() else sub


def parse_listing_links(html: str, base_url: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    found: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(base_url, a["href"])
        code = external_id_from_url(url)
        if code:
            # Strip search-session params; keep idSub/idLote only.
            parsed = urlparse(url)
            qs = parse_qs(parsed.query)
            keep = {k: qs[k][0] for k in ("idSub", "idLote") if qs.get(k)}
            clean = parsed._replace(
                query="&".join(f"{k}={v}" for k, v in keep.items())
            ).geturl()
            found.setdefault(code, clean)
    return [(url, code) for code, url in found.items()]


def _money(raw: Optional[str]) -> Optional[Decimal]:
    if not raw or "sin puja" in raw.lower() or "ver valor" in raw.lower():
        return None
    m = _MONEY_RE.search(raw.replace("\xa0", " "))
    if not m:
        return None
    try:
        return Decimal(m.group(1).replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def _date(raw: Optional[str]) -> Optional[datetime]:
    if not raw:
        return None
    m = _DATE_RE.search(raw)
    if not m:
        return None
    day, month, year, hour, minute = (int(m.group(i)) for i in range(1, 6))
    try:
        return datetime(year, month, day, hour, minute, tzinfo=_TZ)
    except ValueError:
        return None


def _label_values(soup: BeautifulSoup) -> dict[str, str]:
    pairs: dict[str, str] = {}

    def put(label: str, value: str) -> None:
        key = re.sub(r"\s+", " ", label.strip().lower()).rstrip(":")
        value = re.sub(r"\s+", " ", value).strip()
        if key in _LABELS and value and _LABELS[key] not in pairs:
            pairs[_LABELS[key]] = value

    for row in soup.find_all("tr"):
        cells = row.find_all(["th", "td"])
        if len(cells) >= 2:
            put(cells[0].get_text(" ", strip=True), cells[1].get_text(" ", strip=True))
    return pairs


def parse_detail(html: str, url: str) -> Optional[dict]:
    """One BOE detail sheet -> {property_data, auction_data} or None.

    Only metadata is kept: no Registro documents, no debtor/creditor
    names, no registry inscription data.
    """
    soup = BeautifulSoup(html, "lxml")
    text = soup.get_text(" ")
    fields = _label_values(soup)
    external_id = external_id_from_url(url)
    if not external_id:
        raw_id = fields.get("external_id", "")
        external_id = raw_id if _ID_RE.match(raw_id) else None
    if not external_id:
        return None
    if "inmueble" not in text.lower():
        return None  # vehicles / movables are out of scope

    heading = soup.find(["h2", "h3", "h4"])
    title = heading.get_text(" ", strip=True) if heading else ""
    bien = re.search(r"Bien\s+\d+\s*-\s*Inmueble\s*\(([^)]+)\)", text)
    bien_type = bien.group(1) if bien else ""
    haystack = f"{bien_type} {title}".lower()
    property_type = next(
        (t for kw, t in _PROPERTY_KEYWORDS if kw in haystack), "other"
    )
    area_m = _AREA_RE.search(text)
    area = _money(area_m.group(1)) if area_m else None
    province_name = fields.get("province_name")
    city = (fields.get("city") or "").title() or None
    possession = fields.get("possession")

    extra = {
        "country": "ES",
        "currency": "EUR",
        "language": "es",
        "source_label": "Portal de Subastas BOE (Spagna)",
        "attribution": ATTRIBUTION,
        "attribution_url": "https://www.boe.es",
        "province_name": province_name,
        "possession": possession,
        "announcement": fields.get("announcement"),
        "claimed_amount": str(_money(fields.get("claimed_amount")) or ""),
        "bid_note": "Offerte segrete; deposito e requisiti NIE/certificato "
                    "da verificare sulla scheda ufficiale BOE.",
    }
    property_data = {
        "external_id": external_id,
        "source": "boe",
        "address": fields.get("address"),
        "city": city,
        "province": None,  # Spanish province name kept in extra, not IT code
        "region": province_name,
        "postal_code": fields.get("postal_code"),
        "property_type": property_type,
        "area_sqm": area,
        "description": f"{bien_type} — {city or province_name or 'España'} "
                       f"(subasta BOE {external_id})",
        "market_value_estimate": _money(fields.get("market_value")),
        "encumbrances": fields.get("encumbrances"),
        "extra": extra,
    }
    auction_data = {
        "external_id": external_id,
        "source": "boe",
        "court": (fields.get("sale_type") or "Portal de Subastas BOE")[:256],
        "procedure_number": fields.get("announcement"),
        "auction_type": "asincrona_telematica",
        "status": "scheduled",
        "base_price": _money(fields.get("base_price")),
        "minimum_bid": _money(fields.get("minimum_bid")),
        "bid_increment": _money(fields.get("bid_increment")),
        "deposit_required": _money(fields.get("deposit_required")),
        "auction_date": _date(fields.get("auction_deadline")),
        "auction_deadline": _date(fields.get("auction_deadline")),
        "publication_date": _date(fields.get("start_date")),
        "source_url": url,
        "extra": extra,
    }
    return {"property_data": property_data, "auction_data": auction_data}


class BoeSource:
    """Configured province search pages, then unknown lots' detail sheets.

    Config (specialist_sources.boe): enabled, list_urls, max_items_per_run.
    Budget stays small: default 20 detail sheets/run inside the shared
    safe-mode daily cap alongside PVP/Fallco/public/refresh.
    """

    name = "boe"

    def __init__(self, cfg: dict) -> None:
        self._list_urls: list[str] = list(cfg.get("list_urls") or [])
        self._max_items = int(cfg.get("max_items_per_run", 20))

    async def fetch(
        self, client: PoliteHTTPClient, known_ids: set[str], progress: BoeProgress
    ) -> AsyncIterator[dict]:
        if not self._list_urls:
            progress.notes.append("boe: no list_urls configured.")
            return
        detail_links: list[tuple[str, str]] = []
        for list_url in self._list_urls:
            try:
                resp = await client.get(list_url)
                resp.raise_for_status()
            except (AccessDenied, RateLimited, DailyCap):
                raise
            except Exception as exc:
                log.warning("specialist.boe_list_error", url=list_url, error=str(exc))
                progress.errors += 1
                continue
            detail_links.extend(parse_listing_links(resp.text, list_url))

        seen: set[str] = set()
        for url, code in detail_links:
            if code in seen:
                continue
            seen.add(code)
            if code in known_ids:
                progress.skipped_known += 1
                continue
            if progress.fetched >= self._max_items:
                progress.notes.append(
                    f"boe: max_items_per_run={self._max_items} reached; "
                    "remaining lots are picked up next run."
                )
                break
            try:
                resp = await client.get(url)
                resp.raise_for_status()
            except (AccessDenied, RateLimited, DailyCap):
                raise
            except Exception as exc:
                log.warning("specialist.boe_detail_error", url=url, error=str(exc))
                progress.errors += 1
                continue
            record = parse_detail(resp.text, url)
            if record is None:
                progress.skipped_non_real_estate += 1
                continue
            progress.fetched += 1
            yield record
