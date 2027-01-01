"""Import official Agenzia delle Entrate OMI quotations into the local cache.

Download the Valori CSV/ZIP from the official public service
https://fornituredatiomi.agenziaentrate.gov.it/dati-omi-fe/QI
(CC BY 4.0, cite «Agenzia delle Entrate – OMI»), then:

    python -m scripts.import_omi ~/Downloads/QI_....zip --period 2026/1

or pass an explicit direct CSV/ZIP URL with --url (single capped download,
identifiable User-Agent; no scraping of the consultation UI).  Ingestion
then reads app/data/omi_valori.csv locally — no per-auction requests.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.omi import DEFAULT_CACHE, read_omi_bytes  # noqa: E402

MAX_BYTES = 100 * 1024 * 1024


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", help="local OMI Valori CSV or official ZIP")
    ap.add_argument("--url", help="explicit direct CSV/ZIP URL (one download)")
    ap.add_argument("--period", help="semester label, e.g. 2026/1 (stored in sidecar)")
    ap.add_argument("--out", default=str(DEFAULT_CACHE))
    args = ap.parse_args()

    if bool(args.path) == bool(args.url):
        ap.error("pass exactly one of PATH or --url")
    if args.url:
        import httpx

        resp = httpx.get(
            args.url, timeout=60, follow_redirects=True,
            headers={"User-Agent": "KillerAsteBot/1.0 (+https://github.com/letalreb/killer-aste)"},
        )
        resp.raise_for_status()
        data = resp.content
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
    out.parent.mkdir(parents=True, exist_ok=True)
    # Normalised cache: keep the original CSV text when possible.
    if data[:2] == b"PK":
        import io
        import zipfile

        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
            valori = [n for n in names if "valori" in n.lower()] or names
            data = zf.read(valori[0])
    out.write_bytes(data)
    if args.period:
        out.with_suffix(".period").write_text(args.period + "\n", encoding="utf-8")
    cities = len({(q.city, q.province) for q in quotes})
    print(f"OMI cache: {len(quotes)} quotations, {cities} municipalities -> {out}")
    print("Fonte: Agenzia delle Entrate – OMI (CC BY 4.0)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
