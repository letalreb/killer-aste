"""
Compliance gate for specialist auction portals.

Checked 2026-12-27 (robots.txt + published terms of use).  Three of the four
requested portals forbid automated collection, so NO scraper exists for them
in this codebase and enabling them in config is refused at runtime.  Their
lots are court sales that must also be published on the Portale Vendite
Pubbliche (PVP), which this project already ingests, so coverage is not lost:
what is missing is only each portal's own presentation of the same lots.

Re-check robots.txt and the terms before changing any status here; a status
flip needs the portal's written permission or a terms change, recorded in
docs/fonti-specializzate.md.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SourceCompliance:
    name: str
    label: str
    scraping_allowed: bool
    evidence: str          # what robots.txt / terms say (checked 2026-12-27; foreign sources 2027-01-01)
    lawful_alternative: str


SOURCES: dict[str, SourceCompliance] = {
    "astalegale": SourceCompliance(
        name="astalegale",
        label="Astalegale",
        scraping_allowed=False,
        evidence=(
            "robots.txt (www.astalegale.net/robots.txt): 'User-agent: *' / "
            "'Disallow: /' — every automated agent is excluded from the whole site."
        ),
        lawful_alternative=(
            "Lots are already covered via PVP ingestion. For Astalegale-only "
            "extras (e.g. Astalegale PRO) ask Astalegale.net S.p.A. for a data "
            "feed / API agreement; until then, manual link-out to the portal "
            "search page only."
        ),
    ),
    "astegiudiziarie": SourceCompliance(
        name="astegiudiziarie",
        label="Aste Giudiziarie",
        scraping_allowed=False,
        evidence=(
            "robots.txt allows crawling, but the Condizioni generali d'uso "
            "(www.astegiudiziarie.it/condizioni-generali, art. 4) limit use to "
            "personal purposes and expressly forbid connecting 'tramite "
            "strumenti di automatizzazione (ad esempio programmi, bot, script) "
            "per il prelievo massivo della documentazione'."
        ),
        lawful_alternative=(
            "Lots are already covered via PVP ingestion (the portal itself is "
            "fed by the PVP flow). Ask Aste Giudiziarie Inlinea S.p.A. for a "
            "licensed feed; until then, manual link-out only."
        ),
    ),
    "gobid": SourceCompliance(
        name="gobid",
        label="Gobid",
        scraping_allowed=False,
        evidence=(
            "Condizioni d'uso (www.gobid.it/01/cundizioni-d-uso): copying, "
            "downloading, publishing or distributing site information is "
            "forbidden without Gobid Group's written permission; the general "
            "sale conditions also forbid reproducing the site or making it "
            "available to third parties (including deep links) without prior "
            "written authorisation. robots.txt itself answered with a "
            "Cloudflare 403 challenge, i.e. automated access is refused."
        ),
        lawful_alternative=(
            "Request written permission / a feed from Gobid Group (contact in "
            "their Condizioni d'uso). Judicial lots sold via Gobid also appear "
            "on PVP; non-judicial Gobid Real lots stay manual link-out to the "
            "homepage (no deep links) until permission arrives."
        ),
    ),
    "fallco": SourceCompliance(
        name="fallco",
        label="Fallco Aste",
        scraping_allowed=True,
        evidence=(
            "robots.txt (www.fallcoaste.it/robots.txt): only 'Disallow: "
            "/admin/'. The Condizioni generali di utilizzo della piattaforma "
            "regulate participation in telematic sales and contain no ban on "
            "automated reading of public listings (checked full text for "
            "robot/automatizzat*/copiare clauses, 2026-12-27)."
        ),
        lawful_alternative=(
            "Polite ingestion of public listing/detail pages only, via "
            "PoliteHTTPClient (identifiable UA, delays, daily cap, stop on "
            "403/429), disabled by default until list URLs and selectors are "
            "verified live."
        ),
    ),
    "boe": SourceCompliance(
        name="boe",
        label="Portal de Subastas BOE (Spagna)",
        scraping_allowed=True,
        evidence=(
            "Aviso legal BOE (boe.es/informacion/aviso_legal), reuse "
            "conditions licence type 2024-06-27: reuse of documents on "
            "the Agencia Estatal BOE electronic headquarters is allowed "
            "for commercial and non-commercial purposes, including "
            "extraction and derived value-added services, citing "
            "'Basado en datos de la Agencia Estatal Boletín Oficial del "
            "Estado' with link to boe.es (checked 2027-01-01). "
            "robots.txt on subastas.boe.es is 'Disallow: /', so "
            "ingestion stays small/polite under the reuse licence, "
            "metadata only: Registro de la Propiedad documents are "
            "never fetched (database incorporation forbidden) and no "
            "personal data is stored."
        ),
        lawful_alternative=(
            "Polite metadata ingestion via PoliteHTTPClient (few "
            "provinces, low per-run cap, daily cap, stop on 403/429), "
            "attribution on every record, link to official sheet."
        ),
    ),
    "fina": SourceCompliance(
        name="fina",
        label="FINA e-Dražba (Croazia)",
        scraping_allowed=False,
        evidence=(
            "FINA Terms of Use (fina.hr/eng/info/terms-of-use, "
            "published 2023-10-09, checked 2027-01-01): content may "
            "only be used for private and non-commercial purposes and "
            "shall not be modified, copied, displayed, transmitted or "
            "distributed without prior written approval of Fina. "
            "Incompatible with a subscription product; no adapter."
        ),
        lawful_alternative=(
            "Ask FINA for written approval / data feed for the public "
            "register (ponip.fina.hr); until then manual link-out only."
        ),
    ),
}


class ScrapingNotAllowed(Exception):
    """Raised when a source whose terms/robots forbid scraping is enabled."""


def assert_scraping_allowed(name: str) -> SourceCompliance:
    """Return the compliance record, or raise if scraping is not allowed."""
    record = SOURCES.get(name)
    if record is None:
        raise ScrapingNotAllowed(f"Unknown specialist source: {name!r}")
    if not record.scraping_allowed:
        raise ScrapingNotAllowed(
            f"{record.label}: automated collection is not allowed. "
            f"{record.evidence} Alternative: {record.lawful_alternative}"
        )
    return record
