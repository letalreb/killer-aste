"""
Fallco Aste (fallcoaste.it) — public real-estate auction listings.

Compliance (checked 2026-12-27, see compliance.py): robots.txt disallows only
/admin/ and the platform terms contain no ban on automated reading of public
listings.  This adapter therefore exists, but ships DISABLED: the list URLs
in config.yaml are empty until someone verifies the live search/listing page
and the detail markup, then flips specialist_sources.fallco.enabled.

Detail pages live at /vendita/<slug>-<codice-vendita>.html and present the lot
as label/value pairs ("Prezzo base", "Offerta minima", "Procedura n.",
"Data vendita", "ID Lotto", "Codice lotto", "Mq", "Indirizzo", …).  The
parser is label-driven (table rows, definition lists and "Label: value" text
lines) rather than tied to CSS classes, so cosmetic markup changes should not
break it; every field is best-effort and unparsed fields stay None.

Fetching goes through PoliteHTTPClient: identifiable User-Agent, randomised
delays, shared daily request cap, and 403/429 abort the run (those exceptions
are deliberately NOT swallowed here).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import AsyncIterator, Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from zoneinfo import ZoneInfo

import structlog
from bs4 import BeautifulSoup

from app.ingestion.http_client import AccessDenied, DailyCap, PoliteHTTPClient, RateLimited
from app.ingestion.parser import _province_code  # full name -> 2-letter code

log = structlog.get_logger(__name__)
_TZ = ZoneInfo("Europe/Rome")

_DETAIL_RE = re.compile(r"/(?:avviso-)?vendita/[^?#]*-(\d+)\.html(?:[?#].*)?$")
_MONEY_RE = re.compile(r"([\d.]+(?:,\d{1,2})?)")
_DATE_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})(?:\s+(\d{1,2})[:.](\d{2}))?")
_ADDRESS_TAIL_RE = re.compile(
    r",\s*(\d{5})\s+([^,]+?)\s+([A-Z]{2})(?:,|\s+Italia|$)"
)
_COURT_RE = re.compile(r"\bTrib(?:unale|\.)?\s+(?:di\s+)?([A-ZÀ-Þ][\w' ]{1,40})")

# Label (normalised) -> record field.  Fallco uses several spellings for the
# same fact across sale types, hence the aliases.
_LABELS: dict[str, str] = {
    "codice vendita": "external_id",
    "id lotto": "id_lotto",
    "codice lotto": "lot_code",
    "codice": "lot_code",
    "prezzo base": "base_price",
    "prezzo base (€)": "base_price",
    "offerta minima": "minimum_bid",
    "offerta minima (€)": "minimum_bid",
    "rialzo minimo": "bid_increment",
    "rialzo minimo (€)": "bid_increment",
    "scatti minimi in aumento": "bid_increment",
    "cauzione": "deposit_required",
    "deposito cauzionale": "deposit_required",
    "valore di stima": "market_value",
    "valore di perizia": "market_value",
    "data vendita": "auction_date",
    "data e ora vendita": "auction_date",
    "termine vendita": "auction_deadline",
    "termine presentazione offerte": "auction_deadline",
    "data pubblicazione": "publication_date",
    "procedura n.": "procedure_number",
    "procedura n": "procedure_number",
    "procedura": "procedure_number",
    "tribunale": "court",
    "tipo vendita": "sale_type",
    "modalità vendita": "sale_type",
    "tipologia vendita": "sale_type",
    "genere": "genre",
    "categoria": "category",
    "mq": "area_sqm",
    "superficie": "area_sqm",
    "indirizzo": "address",
    "ubicazione": "address",
    "stato asta": "status_text",
    "descrizione it": "description",
}

_PROPERTY_KEYWORDS: list[tuple[str, str]] = [
    ("villa", "villa"), ("villetta", "villa"), ("villino", "villa"),
    ("appartamento", "apartment"), ("abitazione", "apartment"),
    ("residenziale", "apartment"), ("ufficio", "commercial"),
    ("negozio", "commercial"), ("commerciale", "commercial"),
    ("capannone", "industrial"), ("industriale", "industrial"),
    ("terreno", "land"), ("garage", "garage"), ("box", "garage"),
    ("posto auto", "garage"), ("autorimessa", "garage"),
]

_STATUS_KEYWORDS: list[tuple[str, str]] = [
    ("aggiudicat", "completed"), ("chiusa", "completed"),
    ("sospes", "suspended"), ("annullat", "cancelled"),
    ("deserta", "failed"), ("non aggiudicat", "failed"),
]


@dataclass
class FallcoProgress:
    fetched: int = 0
    skipped_known: int = 0
    skipped_non_real_estate: int = 0
    errors: int = 0
    notes: list[str] = field(default_factory=list)


def external_id_from_url(url: str) -> Optional[str]:
    """Codice vendita from a /vendita/ or /avviso-vendita/ <slug>-<id>.html URL."""
    m = _DETAIL_RE.search(urlparse(url).path)
    return m.group(1) if m else None


def parse_listing_links(html: str, base_url: str) -> list[tuple[str, str]]:
    """[(detail_url, codice_vendita)] for every lot link on a listing page."""
    soup = BeautifulSoup(html, "lxml")
    found: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        url = urljoin(base_url, a["href"])
        code = external_id_from_url(url)
        if code:
            found.setdefault(code, url)
    return [(url, code) for code, url in found.items()]


def _money(raw: Optional[str]) -> Optional[Decimal]:
    if not raw:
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
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    hour, minute = int(m.group(4) or 0), int(m.group(5) or 0)
    try:
        return datetime(year, month, day, hour, minute, tzinfo=_TZ)
    except ValueError:
        return None


def _label_values(soup: BeautifulSoup) -> dict[str, str]:
    """Collect label -> value from tables, definition lists and text lines."""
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
    for dt in soup.find_all("dt"):
        dd = dt.find_next_sibling("dd")
        if dd:
            put(dt.get_text(" ", strip=True), dd.get_text(" ", strip=True))
    for line in soup.get_text("\n").splitlines():
        if ":" in line:
            label, _, value = line.partition(":")
            if len(label) <= 40:
                put(label, value)
    return pairs


def _property_type(category: str, title: str) -> str:
    haystack = f"{category} {title}".lower()
    for keyword, prop_type in _PROPERTY_KEYWORDS:
        if keyword in haystack:
            return prop_type
    return "other"


def _status(status_text: str) -> str:
    lowered = status_text.lower()
    for keyword, status in _STATUS_KEYWORDS:
        if keyword in lowered:
            return status
    return "scheduled"


def _auction_type(sale_type: str) -> str:
    lowered = sale_type.lower()
    if "mista" in lowered:
        return "mista"
    if "sincrona" in lowered and "asincrona" not in lowered:
        return "sincrona_telematica"
    if "senza incanto" in lowered:
        return "senza_incanto"
    return "asincrona_telematica"


def parse_detail(html: str, url: str) -> Optional[dict]:
    """
    One Fallco detail page -> {property_data, auction_data} record, or None
    when the page is not a real-estate lot (Genere present and not IMMOBILI)
    or carries no identifiable codice vendita.
    """
    soup = BeautifulSoup(html, "lxml")
    fields = _label_values(soup)
    external_id = external_id_from_url(url) or fields.get("external_id")
    if external_id and not external_id.isdigit():
        external_id = None
    if not external_id:
        return None
    genre = (fields.get("genre") or "").upper()
    if genre and "IMMOBIL" not in genre:
        return None

    title_node = soup.find("h1")
    title = title_node.get_text(" ", strip=True) if title_node else ""
    description = fields.get("description") or title or None

    address = fields.get("address")
    city = province = postal_code = None
    if address:
        m = _ADDRESS_TAIL_RE.search(address)
        if m:
            postal_code, city, province = m.group(1), m.group(2).strip(), m.group(3)
    if not province:
        # Title often ends with "... sito in Modena (MO)".
        m = re.search(r"\(([A-Z]{2})\)", title)
        province = m.group(1) if m else None
    if province and len(province) > 2:
        province = _province_code(province)

    court = fields.get("court")
    if not court:
        m = _COURT_RE.search(soup.get_text(" "))
        court = f"Tribunale di {m.group(1).strip()}" if m else None

    area = _money(fields.get("area_sqm"))  # same Italian number format

    property_data = {
        "external_id": external_id,
        "source": "fallco",
        "address": address,
        "city": city,
        "province": province,
        "postal_code": postal_code,
        "property_type": _property_type(fields.get("category", ""), title),
        "area_sqm": area,
        "description": description,
        "market_value_estimate": _money(fields.get("market_value")),
        "extra": {"lot_code": fields.get("lot_code"), "id_lotto": fields.get("id_lotto")},
    }
    auction_data = {
        "external_id": external_id,
        "source": "fallco",
        "court": court[:256] if court else None,
        "procedure_number": fields.get("procedure_number"),
        "auction_type": _auction_type(fields.get("sale_type", "")),
        "status": _status(fields.get("status_text", "")),
        "base_price": _money(fields.get("base_price")),
        "minimum_bid": _money(fields.get("minimum_bid")),
        "bid_increment": _money(fields.get("bid_increment")),
        "deposit_required": _money(fields.get("deposit_required")),
        "auction_date": _date(fields.get("auction_date")),
        "auction_deadline": _date(fields.get("auction_deadline")),
        "publication_date": _date(fields.get("publication_date")),
        "source_url": url,
        "extra": {"lot_code": fields.get("lot_code"), "id_lotto": fields.get("id_lotto")},
    }
    return {"property_data": property_data, "auction_data": auction_data}


def _page_url(list_url: str, page: int) -> str:
    if page <= 1:
        return list_url
    parts = urlparse(list_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["page"] = str(page)
    return urlunparse(parts._replace(query=urlencode(query)))


def _interleave(groups: list[list[tuple[str, str]]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for i in range(max((len(g) for g in groups), default=0)):
        for group in groups:
            if i < len(group):
                out.append(group[i])
    return out


class FallcoSource:
    """
    Reads configured listing pages, then each unknown lot's detail page.

    Config (config.yaml → specialist_sources.fallco):
      enabled: false            # flip only after live verification
      list_urls: [...]          # search/listing pages to read each run
      max_items_per_run: 20     # detail pages per run (request budget)
    """

    name = "fallco"

    def __init__(self, cfg: dict) -> None:
        self._list_urls: list[str] = list(cfg.get("list_urls") or [])
        self._max_items = int(cfg.get("max_items_per_run", 20))
        self._pages_per_list = max(1, int(cfg.get("pages_per_list", 1)))

    async def fetch(
        self,
        client: PoliteHTTPClient,
        known_ids: set[str],
        progress: FallcoProgress,
    ) -> AsyncIterator[dict]:
        """
        Yield parsed records for lots not in known_ids (codici vendita already
        stored).  AccessDenied / RateLimited / DailyCap from the polite
        client propagate and abort the run, as for every other source.
        """
        if not self._list_urls:
            progress.notes.append(
                "fallco: no list_urls configured; verify the live listing "
                "page, add it to config.yaml, then enable the source."
            )
            log.warning("specialist.fallco_no_list_urls")
            return

        # One group per court, pages_per_list deep. Detail budget is then
        # spent round-robin across courts: sequential order starved the
        # last courts (Roma/Torino) whenever max_items bound first.
        groups: list[list[tuple[str, str]]] = []
        for list_url in self._list_urls:
            group: list[tuple[str, str]] = []
            for page in range(1, self._pages_per_list + 1):
                url = _page_url(list_url, page)
                try:
                    resp = await client.get(url)
                    resp.raise_for_status()
                except (AccessDenied, RateLimited, DailyCap):
                    raise
                except Exception as exc:
                    log.warning("specialist.fallco_list_error", url=url, error=str(exc))
                    progress.errors += 1
                    continue
                links = parse_listing_links(resp.text, url)
                group.extend(links)
                if not links:
                    break
            groups.append(group)
        detail_links = _interleave(groups)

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
                    f"fallco: max_items_per_run={self._max_items} reached; "
                    "remaining lots are picked up next run."
                )
                break
            try:
                resp = await client.get(url)
                resp.raise_for_status()
            except (AccessDenied, RateLimited, DailyCap):
                raise
            except Exception as exc:
                log.warning("specialist.fallco_detail_error", url=url, error=str(exc))
                progress.errors += 1
                continue
            record = parse_detail(resp.text, url)
            if record is None:
                progress.skipped_non_real_estate += 1
                continue
            progress.fetched += 1
            yield record
