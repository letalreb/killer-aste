"""Build the committed municipality/province centroid cache (offline geocoding).

Source: ISTAT administrative boundaries (1 Jan 2026 vintage) redistributed
as GeoJSON by github.com/guglielmo/geojson-italy under CC BY 4.0
(derived from ISTAT, cite «ISTAT»).  This script is operator-run only:
it computes the area centroid of every comune/provincia polygon once and
writes the small CSV caches the API reads at runtime
(app/data/centroidi_comuni.csv, app/data/centroidi_province.csv).
No geocoding request is ever made per auction or per user.

    # Download the two boundary files and rebuild the caches:
    python -m scripts.import_centroidi --download

    # Or from previously downloaded GeoJSON files:
    python -m scripts.import_centroidi comuni.geojson province.geojson
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "app" / "data"
BASE_URL = "https://raw.githubusercontent.com/guglielmo/geojson-italy/main/geojson"
USER_AGENT = "KillerAsteBot/1.0 (+https://github.com/letalreb/killer-aste)"


def _ring_centroid(ring: list) -> tuple[float, float, float]:
    """Signed area + centroid of one ring (shoelace)."""
    area2 = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        cross = x1 * y2 - x2 * y1
        area2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if area2 == 0:
        return 0.0, 0.0, 0.0
    return area2 / 2, cx / (3 * area2), cy / (3 * area2)


def geometry_centroid(geometry: dict) -> tuple[float, float] | None:
    """Area-weighted centroid of a Polygon/MultiPolygon (holes subtract)."""
    polygons = (
        [geometry["coordinates"]]
        if geometry["type"] == "Polygon"
        else geometry["coordinates"]
        if geometry["type"] == "MultiPolygon"
        else []
    )
    total = cx = cy = 0.0
    for polygon in polygons:
        for i, ring in enumerate(polygon):
            area, x, y = _ring_centroid(ring)
            weight = abs(area) if i == 0 else -abs(area)
            total += weight
            cx += x * weight
            cy += y * weight
    if total <= 0:
        return None
    return cy / total, cx / total  # lat, lon


def _rows(features: list, name_key: str) -> list[tuple[str, str, float, float]]:
    rows = []
    for feature in features:
        props = feature["properties"]
        centroid = geometry_centroid(feature["geometry"])
        if centroid is None:
            continue
        lat, lon = centroid
        rows.append((props[name_key], props["prov_acr"], lat, lon))
    return sorted(rows)


def write_cache(comuni_geojson: dict, province_geojson: dict) -> tuple[int, int]:
    comuni = _rows(comuni_geojson["features"], "name")
    province = _rows(province_geojson["features"], "prov_name")
    with open(DATA_DIR / "centroidi_comuni.csv", "w", newline="",
              encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["comune", "provincia", "lat", "lon"])
        for name, sigla, lat, lon in comuni:
            writer.writerow([name, sigla, f"{lat:.5f}", f"{lon:.5f}"])
    with open(DATA_DIR / "centroidi_province.csv", "w", newline="",
              encoding="utf-8") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["provincia", "sigla", "lat", "lon"])
        for name, sigla, lat, lon in province:
            writer.writerow([name, sigla, f"{lat:.5f}", f"{lon:.5f}"])
    return len(comuni), len(province)


def _download(filename: str) -> dict:
    req = urllib.request.Request(
        f"{BASE_URL}/{filename}", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("comuni", nargs="?", help="municipalities GeoJSON")
    parser.add_argument("province", nargs="?", help="provinces GeoJSON")
    parser.add_argument("--download", action="store_true",
                        help="download both boundary files from geojson-italy")
    args = parser.parse_args(argv)
    if args.download:
        comuni = _download("limits_IT_municipalities.geojson")
        province = _download("limits_IT_provinces.geojson")
    elif args.comuni and args.province:
        comuni = json.loads(Path(args.comuni).read_text(encoding="utf-8"))
        province = json.loads(Path(args.province).read_text(encoding="utf-8"))
    else:
        parser.error("pass --download or both GeoJSON paths")
    n_comuni, n_province = write_cache(comuni, province)
    print(f"centroidi: {n_comuni} comuni, {n_province} province")
    return 0


if __name__ == "__main__":
    sys.exit(main())
