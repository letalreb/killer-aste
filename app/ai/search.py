"""
Natural-language search -> validated structured filters.

Two paths, same output contract (ParsedSearch):
1. Deterministic Italian parser (always available, covers the common cases).
2. Optional LLM provider (LLM_ENABLED): structured output validated with
   Pydantic + semantic checks; every numeric filter must be traceable to a
   number actually present in the query, otherwise it is dropped and
   reported in ``unsupported`` — the model never invents numbers.

Unsupported requests (pool, sea view, floor, condition…) are surfaced
honestly instead of being silently ignored or hallucinated into filters.
"""
from __future__ import annotations

import re
from typing import Optional

import structlog
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.ai.provider import LLMProvider, get_llm_provider
from app.core.geo_it import find_city_in_text, normalize

log = structlog.get_logger(__name__)

# Province capital / common name -> sigla (subset covering pilot areas;
# city lookup via ISTAT data handles the long tail).
_PROVINCE_NAMES = {
    "milano": "MI", "monza": "MB", "brianza": "MB", "roma": "RM",
    "napoli": "NA", "torino": "TO", "bologna": "BO", "firenze": "FI",
    "venezia": "VE", "genova": "GE", "bari": "BA", "catania": "CT",
    "palermo": "PA", "verona": "VR", "padova": "PD", "brescia": "BS",
    "bergamo": "BG", "varese": "VA", "como": "CO", "lecco": "LC",
    "pavia": "PV", "cremona": "CR", "mantova": "MN", "lodi": "LO",
    "sondrio": "SO", "savona": "SV", "sassari": "SS", "cagliari": "CA",
    "modena": "MO", "parma": "PR", "reggio emilia": "RE", "vicenza": "VI",
    "treviso": "TV", "udine": "UD", "trieste": "TS", "trento": "TN",
    "bolzano": "BZ", "aosta": "AO", "perugia": "PG", "ancona": "AN",
    "pescara": "PE", "salerno": "SA", "lecce": "LE", "taranto": "TA",
    "messina": "ME", "siracusa": "SR", "ragusa": "RG", "trapani": "TP",
    "livorno": "LI", "pisa": "PI", "siena": "SI", "lucca": "LU",
    "ravenna": "RA", "rimini": "RN", "ferrara": "FE", "piacenza": "PC",
    "alessandria": "AL", "asti": "AT", "cuneo": "CN", "novara": "NO",
    "vercelli": "VC", "biella": "BI", "verbania": "VB", "imperia": "IM",
    "la spezia": "SP", "gorizia": "GO", "pordenone": "PN", "belluno": "BL",
    "rovigo": "RO", "arezzo": "AR", "grosseto": "GR", "massa": "MS",
    "pistoia": "PT", "prato": "PO", "teramo": "TE", "chieti": "CH",
    "laquila": "AQ", "l aquila": "AQ", "campobasso": "CB", "isernia": "IS",
    "avellino": "AV", "benevento": "BN", "caserta": "CE", "foggia": "FG",
    "brindisi": "BR", "barletta": "BT", "potenza": "PZ", "matera": "MT",
    "cosenza": "CS", "catanzaro": "CZ", "crotone": "KR",
    "reggio calabria": "RC", "vibo valentia": "VV", "agrigento": "AG",
    "caltanissetta": "CL", "enna": "EN", "nuoro": "NU", "oristano": "OR",
    "olbia": "SS", "forli": "FC", "cesena": "FC", "pesaro": "PU",
    "urbino": "PU", "macerata": "MC", "ascoli piceno": "AP",
    "fermo": "FM", "rieti": "RI", "viterbo": "VT", "latina": "LT",
    "frosinone": "FR",
}
_VALID_PROVINCES = set(_PROVINCE_NAMES.values())

_PROPERTY_TYPES = {
    "appartamento": "apartment", "appartamenti": "apartment",
    "bilocale": "apartment", "trilocale": "apartment",
    "quadrilocale": "apartment", "monolocale": "apartment",
    "villa": "villa", "ville": "villa", "villetta": "villa", "villette": "villa",
    "negozio": "commercial", "negozi": "commercial", "commerciale": "commercial",
    "ufficio": "commercial", "uffici": "commercial",
    "terreno": "land", "terreni": "land",
    "capannone": "industrial", "industriale": "industrial",
    "magazzino": "industrial", "garage": "garage", "box auto": "garage",
    "posto auto": "garage",
}
_ROOMS_WORDS = {"monolocale": 1, "bilocale": 2, "trilocale": 3, "quadrilocale": 4}
_UNSUPPORTED_KEYWORDS = {
    "piscina": "piscina", "vista mare": "vista mare", "terrazzo": "terrazzo",
    "balcone": "balcone", "ristrutturato": "stato di ristrutturazione",
    "da ristrutturare": "stato di ristrutturazione",
    "piano alto": "piano", "ultimo piano": "piano", "piano terra": "piano",
    "arredato": "arredamento", "libero subito": "occupazione",
    "non occupato": "occupazione", "occupato": "occupazione",
    "mutuo": "finanziamento", "affitto": "rendimento da affitto",
    "rendita": "rendimento da affitto", "metro": "vicinanza metro",
    "stazione": "vicinanza stazione", "centro": "zona centrale",
}
_REGIONS = [
    "lombardia", "piemonte", "veneto", "toscana", "emilia romagna", "lazio",
    "campania", "sicilia", "puglia", "calabria", "liguria", "marche",
    "abruzzo", "umbria", "sardegna", "friuli", "trentino", "basilicata",
    "molise", "valle d aosta",
]


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    province: Optional[str] = Field(default=None, max_length=2)
    city: Optional[str] = Field(default=None, max_length=128)
    property_type: Optional[str] = None
    min_rooms: Optional[int] = Field(default=None, ge=1, le=20)
    min_area_sqm: Optional[float] = Field(default=None, gt=0, le=100000)
    min_price: Optional[float] = Field(default=None, gt=0)
    max_price: Optional[float] = Field(default=None, gt=0)
    min_roi: Optional[float] = Field(default=None, ge=0, le=500)
    max_risk_grade: Optional[str] = None
    has_elevator: Optional[bool] = None
    has_parking: Optional[bool] = None
    has_garden: Optional[bool] = None
    origin: Optional[str] = None
    days_ahead: Optional[int] = Field(default=None, ge=1, le=3650)

    @field_validator("province")
    @classmethod
    def _province_valid(cls, v):
        if v is not None and v.upper() not in _VALID_PROVINCES:
            raise ValueError(f"unknown province {v}")
        return v.upper() if v else v

    @field_validator("property_type")
    @classmethod
    def _type_valid(cls, v):
        allowed = {"apartment", "villa", "commercial", "land", "industrial",
                   "garage", "other"}
        if v is not None and v not in allowed:
            raise ValueError(f"unknown property_type {v}")
        return v

    @field_validator("max_risk_grade")
    @classmethod
    def _risk_valid(cls, v):
        if v is not None and v not in ("low", "medium", "high"):
            raise ValueError(f"unknown risk grade {v}")
        return v

    @field_validator("origin")
    @classmethod
    def _origin_valid(cls, v):
        if v is not None and v not in ("court", "public"):
            raise ValueError(f"unknown origin {v}")
        return v


class Chip(BaseModel):
    key: str
    label: str
    value: object


class ParsedSearch(BaseModel):
    filters: SearchFilters
    interpretation: str
    ambiguities: list[str] = []
    unsupported: list[str] = []
    source: str = "deterministic"
    chips: list[Chip] = []


_CHIP_LABELS = {
    "province": "Provincia", "city": "Comune", "property_type": "Tipologia",
    "min_rooms": "Locali min", "min_area_sqm": "Superficie min m²",
    "min_price": "Prezzo min €", "max_price": "Prezzo max €",
    "min_roi": "ROI min %", "max_risk_grade": "Rischio max",
    "has_elevator": "Ascensore", "has_parking": "Posto auto/box",
    "has_garden": "Giardino", "origin": "Origine", "days_ahead": "Entro giorni",
}
_TYPE_LABELS = {
    "apartment": "Appartamento", "villa": "Villa", "commercial": "Commerciale",
    "land": "Terreno", "industrial": "Industriale", "garage": "Box/garage",
    "other": "Altro",
}


def build_chips(filters: SearchFilters) -> list[Chip]:
    chips = []
    for key, value in filters.model_dump(exclude_none=True).items():
        label = _CHIP_LABELS.get(key, key)
        shown = _TYPE_LABELS.get(value, value) if key == "property_type" else value
        if isinstance(value, bool):
            shown = "sì" if value else "no"
        chips.append(Chip(key=key, label=f"{label}: {shown}", value=value))
    return chips


def _parse_amount(raw: str) -> Optional[float]:
    """'150.000' / '150k' / '150 mila' / '1,5 milioni' -> float euros."""
    text = raw.strip().lower()
    multiplier = 1.0
    if "milion" in text:
        multiplier = 1_000_000.0
    elif "mila" in text or text.endswith("k"):
        multiplier = 1_000.0
    number = re.search(r"\d+(?:[.,]\d+)*", text)
    if not number:
        return None
    token = number.group(0)
    if multiplier > 1 and ("," in token or token.count(".") == 1 and len(token.split(".")[1]) <= 2):
        value = float(token.replace(".", "").replace(",", ".")
                      if "," in token else token)
    else:
        value = float(token.replace(".", "").replace(",", "."))
    return value * multiplier


_AMOUNT = r"(\d+(?:[.,]\d+)*\s*(?:k|mila|milioni|milione)?)"


def parse_deterministic(query: str) -> ParsedSearch:
    text = normalize(query)
    # Raw-ish text keeping digits punctuation (50.000, 20%, €) for amounts:
    # normalize() would turn "50.000" into "50 000" and drop "%".
    import unicodedata as _ud
    raw_text = "".join(
        ch for ch in _ud.normalize("NFKD", query.lower())
        if not _ud.combining(ch)
    )
    filters: dict = {}
    ambiguities: list[str] = []
    unsupported: list[str] = []

    # ── Origin ────────────────────────────────────────────────────────────
    if re.search(r"\b(enti pubblici|vendite pubbliche|comune|demanio)\b", text) \
            and "tribunal" not in text:
        # "comune di X" is a location, not an origin: require explicit words.
        if re.search(r"\b(enti pubblici|vendite pubbliche|demanio|alienazioni)\b", text):
            filters["origin"] = "public"
    if re.search(r"\b(tribunale|giudiziarie|giudiziaria|fallimentari)\b", text):
        filters["origin"] = "court"

    # ── Property type + rooms words ───────────────────────────────────────
    for word, ptype in _PROPERTY_TYPES.items():
        if re.search(rf"\b{re.escape(word)}\b", text):
            # "con box/posto auto" is an amenity, not the property type.
            if word in ("garage", "box auto", "posto auto") and re.search(
                r"\b(con|dotato di|incluso)\b[^.]*\b(box|garage|posto auto)\b", text
            ):
                continue
            filters["property_type"] = ptype
            break
    for word, rooms in _ROOMS_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            filters["min_rooms"] = rooms
            break
    m = re.search(r"(?:almeno|minimo|min)\s*(\d+)\s*(?:locali|vani|camere|stanze)", text)
    if m:
        filters["min_rooms"] = int(m.group(1))
    else:
        m = re.search(r"\b(\d+)\s*(?:locali|vani)\b", text)
        if m:
            filters["min_rooms"] = int(m.group(1))

    # ── Area ──────────────────────────────────────────────────────────────
    m = re.search(r"(?:almeno|minimo|min|oltre|piu di)\s*(\d+(?:[.,]\d+)?)\s*(?:mq|m2|metri quadri|metri quadrati)", text)
    if not m:
        m = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:mq|m2)\b", text)
    if m:
        filters["min_area_sqm"] = float(m.group(1).replace(",", "."))

    # ── Price ─────────────────────────────────────────────────────────────
    m = re.search(rf"tra\s+{_AMOUNT}\s+e\s+{_AMOUNT}\s*(?:euro|eur|€)?", raw_text)
    if m:
        low, high = _parse_amount(m.group(1)), _parse_amount(m.group(2))
        if low and high:
            filters["min_price"], filters["max_price"] = min(low, high), max(low, high)
    if "max_price" not in filters:
        m = re.search(
            rf"(?:sotto|entro|max|massimo|fino a|non oltre|budget(?: di)?)\s*"
            rf"(?:i\s+|gli\s+|le\s+)?{_AMOUNT}(?!\s*giorni)\s*(?:euro|eur|€)?",
            raw_text,
        )
        if m:
            amount = _parse_amount(m.group(1))
            # Bare small numbers are rooms/days/percent, not a budget.
            if amount and (amount >= 1000 or "euro" in raw_text[m.start():m.end() + 6]):
                filters["max_price"] = amount
    if "min_price" not in filters:
        m = re.search(
            rf"(?:sopra|oltre|almeno|minimo|da)\s*(?:i\s+|gli\s+|le\s+)?"
            rf"{_AMOUNT}\s*(?:euro|eur|€)",
            raw_text,
        )
        if m:
            amount = _parse_amount(m.group(1))
            if amount:
                filters["min_price"] = amount

    # ── ROI / risk ────────────────────────────────────────────────────────
    m = re.search(
        r"(?:roi|rendimento|margine)[^.]*?(\d+(?:[.,]\d+)?)\s*%",
        query.lower(),
    )
    if m:
        filters["min_roi"] = float(m.group(1).replace(",", "."))
    if re.search(r"rischio\s+(basso|contenuto|minimo)", text):
        filters["max_risk_grade"] = "low"
    elif re.search(r"rischio\s+(medio|moderato)", text):
        filters["max_risk_grade"] = "medium"
    elif re.search(r"rischio\s+alto", text):
        filters["max_risk_grade"] = "high"

    # ── Amenities ─────────────────────────────────────────────────────────
    if "ascensore" in text:
        filters["has_elevator"] = not bool(
            re.search(r"senza\s+ascensore", text)
        )
    if re.search(r"\b(box|posto auto|parcheggio)\b", text) and filters.get(
        "property_type"
    ) != "garage":
        filters["has_parking"] = True
    if "giardino" in text:
        filters["has_garden"] = True

    # ── Time window ───────────────────────────────────────────────────────
    m = re.search(r"entro\s+(\d+)\s+giorni", text)
    if m:
        filters["days_ahead"] = int(m.group(1))
    elif "questo mese" in text or "entro un mese" in text:
        filters["days_ahead"] = 30
    elif "questa settimana" in text:
        filters["days_ahead"] = 7
    elif "prossimi 3 mesi" in text or "entro 3 mesi" in text:
        filters["days_ahead"] = 90

    # ── Location: explicit province, then ISTAT city ─────────────────────
    explicit_province = False
    province_match = re.search(r"provincia di\s+([a-z' ]+)", text)
    if province_match:
        name = province_match.group(1).strip()
        for candidate, sigla in _PROVINCE_NAMES.items():
            if name.startswith(candidate):
                filters["province"] = sigla
                explicit_province = True
                break
    comune, ambiguous = find_city_in_text(query)
    # Common nouns that are also comune names ("piscina" -> Piscina, TO).
    if comune is not None and normalize(comune.name) in _UNSUPPORTED_KEYWORDS:
        comune = None
    if comune is not None and not explicit_province:
        filters["city"] = comune.name
        filters["province"] = comune.province
        if ambiguous:
            ambiguities.append(
                f"'{comune.name}' esiste in più province: uso {comune.province}. "
                "Specifica la provincia per restringere."
            )
        elif comune.name.lower() in _PROVINCE_NAMES:
            ambiguities.append(
                f"'{comune.name}' interpretato come comune (provincia "
                f"{comune.province}); rimuovi il filtro Comune per tutta la provincia."
            )
    elif comune is not None and explicit_province:
        # "provincia di Monza" stays province-wide; a different comune in the
        # same province ("appartamento a Vimercate, provincia di Monza")
        # still narrows to that comune.
        if comune.province == filters.get("province") and normalize(
            comune.name
        ) not in _PROVINCE_NAMES:
            filters["city"] = comune.name
    if "province" not in filters:
        for name, sigla in _PROVINCE_NAMES.items():
            if re.search(rf"\b{re.escape(name)}\b", text):
                filters["province"] = sigla
                break
    for region in _REGIONS:
        if re.search(rf"\b{re.escape(region)}\b", text) and "province" not in filters:
            unsupported.append(f"regione ({region}): scegli una provincia")

    # ── Unsupported wishes, surfaced honestly ─────────────────────────────
    for keyword, label in _UNSUPPORTED_KEYWORDS.items():
        if keyword in text and label not in unsupported:
            if keyword == "affitto" and "min_roi" in filters:
                continue
            unsupported.append(label)

    validated = SearchFilters(**filters)
    return ParsedSearch(
        filters=validated,
        interpretation=_interpretation(validated),
        ambiguities=ambiguities,
        unsupported=unsupported,
        source="deterministic",
        chips=build_chips(validated),
    )


def _interpretation(filters: SearchFilters) -> str:
    parts = [chip.label for chip in build_chips(filters)]
    if not parts:
        return "Nessun filtro riconosciuto: prova con comune, budget o tipologia."
    return "Cerco aste con: " + "; ".join(parts) + "."


_SYSTEM_PROMPT = """Sei un parser di ricerche immobiliari in italiano.
Converti la richiesta dell'utente in JSON con questa forma esatta:
{"filters": {"province": "MI", "city": null, "property_type": "apartment",
"min_rooms": null, "min_area_sqm": null, "min_price": null, "max_price": null,
"min_roi": null, "max_risk_grade": null, "has_elevator": null,
"has_parking": null, "has_garden": null, "origin": null, "days_ahead": null},
"ambiguities": [], "unsupported": []}
Regole: usa solo valori presenti nella richiesta, non inventare numeri;
province = sigla 2 lettere; property_type in apartment/villa/commercial/
land/industrial/garage/other; max_risk_grade in low/medium/high;
origin in court/public. Ciò che non puoi esprimere va in unsupported.
Esempi:
"trilocale a Milano sotto 200k con ascensore" -> {"filters": {"province": "MI", "city": "Milano", "property_type": "apartment", "min_rooms": 3, "max_price": 200000, "has_elevator": true}, "ambiguities": [], "unsupported": []}
"ville con piscina in Toscana" -> {"filters": {"property_type": "villa"}, "ambiguities": [], "unsupported": ["piscina", "regione (toscana)"]}"""


def _numbers_in_query(query: str) -> set[float]:
    values: set[float] = set()
    text = normalize(query)
    for word, rooms in _ROOMS_WORDS.items():
        if word in text:
            values.add(float(rooms))
    if "questo mese" in text or "entro un mese" in text:
        values.add(30.0)
    if "questa settimana" in text:
        values.add(7.0)
    if "3 mesi" in text:
        values.add(90.0)
    for raw in re.findall(r"\d+(?:[.,]\d+)*\s*(?:k|mila|milioni|milione)?", normalize(query)):
        amount = _parse_amount(raw)
        if amount is not None:
            values.add(amount)
            values.add(amount / 1000 if amount >= 1000 else amount)
    return values


def _verify_llm_numbers(filters: SearchFilters, query: str) -> tuple[SearchFilters, list[str]]:
    """Drop numeric filters not traceable to the query (anti-hallucination)."""
    known = _numbers_in_query(query)
    dropped: list[str] = []
    data = filters.model_dump()
    for key in ("min_rooms", "min_area_sqm", "min_price", "max_price",
                "min_roi", "days_ahead"):
        value = data.get(key)
        if value is not None and not any(abs(value - k) < 0.51 for k in known):
            dropped.append(f"{key}={value} non presente nella richiesta")
            data[key] = None
    return SearchFilters(**data), dropped


async def parse_search(
    query: str, provider: Optional[LLMProvider] = None
) -> ParsedSearch:
    """LLM when enabled and valid; deterministic parser otherwise/always-safe."""
    provider = provider if provider is not None else get_llm_provider()
    if provider is not None:
        try:
            raw = await provider.complete_json(
                system=_SYSTEM_PROMPT, user=f"Richiesta: {query}"
            )
            filters = SearchFilters(**(raw.get("filters") or {}))
            filters, dropped = _verify_llm_numbers(filters, query)
            unsupported = [str(u) for u in raw.get("unsupported") or []] + dropped
            return ParsedSearch(
                filters=filters,
                interpretation=_interpretation(filters),
                ambiguities=[str(a) for a in raw.get("ambiguities") or []],
                unsupported=unsupported,
                source="llm",
                chips=build_chips(filters),
            )
        except Exception as exc:  # any LLM failure -> deterministic fallback
            log.warning("ai.search.llm_fallback", error=str(exc))
    return parse_deterministic(query)
