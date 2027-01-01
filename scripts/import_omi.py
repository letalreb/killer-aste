"""Import official Agenzia delle Entrate OMI quotations into the local cache.

Official public download service (no authentication since Dec 2026):
https://fornituredatiomi.agenziaentrate.gov.it/dati-omi-fe/QI
Data licence CC BY 4.0 — cite «Agenzia delle Entrate – OMI».

    # Download the latest national semester and rebuild the committed cache:
    python -m scripts.import_omi --official-latest

    # Or import a previously downloaded official ZIP/CSV:
    python -m scripts.import_omi ~/Downloads/QI_....zip --period 2026/1

The cache is normalised to the columns the estimator needs
(app/data/omi_valori.csv, committed so Render deploys carry it).
Ingestion reads only the cache — no per-auction requests to Agenzia.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.geo_it import normalize  # noqa: E402
from app.core.omi import _TYPE_KEYWORDS, DEFAULT_CACHE, read_omi_bytes  # noqa: E402

MAX_BYTES = 100 * 1024 * 1024
USER_AGENT = "KillerAsteBot/1.0 (+https://github.com/letalreb/killer-aste)"
OFFICIAL_API = (
    "https://fornituredatiomi.agenziaentrate.gov.it/dati-omi-be-rest/api/domi"
)


def _request(method: str, path: str, data: dict | None = None,
             params: dict | None = None, accept: str = "application/json") -> bytes:
    url = OFFICIAL_API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    body = json.dumps(data).encode() if data is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if body:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def download_official_latest(poll_seconds: int = 10, max_polls: int = 60) -> tuple[bytes, str]:
    """Request the latest national QI supply and download its ZIP.

    One request + bounded polling of the official async elaboration;
    raises RuntimeError if the supply never becomes available.
    """
    periods = json.loads(_request(
        "GET", "/periodi", params={"tipoFornitura": 1, "areaTipo": 1}))
    latest = max(int(p["key"]) for p in periods)
    period_label = f"{str(latest)[:4]}/{str(latest)[4:]}"
    token = json.loads(_request("POST", "/richieste", {
        "request": {
            "tipoFornitura": 1, "periodo": latest, "areaTipo": 1,
            "labelArea": "TERRITORIO NAZIONALE", "perimetriZona": False,
            "sistema": "ADE",
        },
        "token": "",
    }))
    for _ in range(max_polls):
        rows = json.loads(_request(
            "GET", "/richieste", params={"codiceFiscale": token}))
        ready = [r for r in rows if r.get("statoDettRich") == 2 and r.get("msg")]
        if ready:
            data = _request("GET", f"/rf/{ready[0]['progrRich']}", accept="*/*")
            return data, period_label
        time.sleep(poll_seconds)
    raise RuntimeError("OMI supply not ready within polling budget")


def write_cache(quotes, out: Path) -> int:
    """Aggregated cache: one row per municipality/province/category.

    Preserves the estimator inputs (median of zone midpoints, min/max
    range, zone count) at a fraction of the raw Valori size, so the file
    can be committed and shipped in the Render image.
    """
    import statistics
    from collections import defaultdict

    groups: dict[tuple[str, str, str], list] = defaultdict(list)
    for category, keywords in _TYPE_KEYWORDS.items():
        plain = [k for k in keywords if not k.startswith("categoria ")]
        for q in quotes:
            if any(k in normalize(q.typology) for k in plain):
                groups[(q.province, q.city, category)].append(q)
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Prov", "Comune_descrizione", "Categoria",
                     "Compr_med", "Compr_min", "Compr_max", "Zone"])
    for (province, city, category), rows in sorted(groups.items()):
        writer.writerow([
            province, city, category,
            f"{statistics.median(q.midpoint for q in rows):g}",
            f"{min(q.eur_sqm_min for q in rows):g}",
            f"{max(q.eur_sqm_max for q in rows):g}",
            len({q.zone for q in rows}),
        ])
    raw = buf.getvalue().encode("utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix == ".gz":
        out.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    else:
        out.write_bytes(raw)
    return len(groups)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", help="local OMI Valori CSV or official ZIP")
    ap.add_argument("--url", help="explicit direct CSV/ZIP URL (one download)")
    ap.add_argument("--official-latest", action="store_true",
                    help="download latest national semester from the official service")
    ap.add_argument("--period", help="semester label, e.g. 2026/1 (stored in sidecar)")
    ap.add_argument("--out", default=str(DEFAULT_CACHE))
    args = ap.parse_args()

    chosen = sum(bool(x) for x in (args.path, args.url, args.official_latest))
    if chosen != 1:
        ap.error("pass exactly one of PATH, --url or --official-latest")
    period = args.period
    if args.official_latest:
        data, period = download_official_latest()
    elif args.url:
        req = urllib.request.Request(
            args.url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
    else:
        data = Path(args.path).read_bytes()
    if len(data) > MAX_BYTES:
        print(f"refusing {len(data)} bytes > cap {MAX_BYTES}", file=sys.stderr)
        return 2
    quotes = read_omi_bytes(data)
    if not quotes:
        print("no OMI Valori rows parsed — wrong file?", file=sys.stderr)
        return 2
    out = Path(args.out)
    aggregated = write_cache(quotes, out)
    if period:
        out.with_suffix(".period").write_text(period + "\n", encoding="utf-8")
    cities = len({(q.city, q.province) for q in quotes})
    print(f"OMI cache: {len(quotes)} quotations, {cities} municipalities, "
          f"period {period}, {aggregated} aggregated rows -> {out} "
          f"({out.stat().st_size} bytes)")
    print("Fonte: Agenzia delle Entrate – OMI (CC BY 4.0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
