"""Download the external inputs the pipeline needs.

Everything here is public and needs no key:
  * OpenStreetMap motorway/trunk ways for Egypt, with metadata (last-edit times)
  * geoBoundaries EGY ADM0 (country outline, used to clip the network)
  * geoBoundaries EGY ADM1 (governorates, used by the CAPMAS check)

Optional:
  * Mapillary frames for the real-image work (`--mapillary N` tiles, ~200 MB each)

Usage:  python3 scripts/fetch_data.py [--mapillary 4]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OVERPASS = "https://overpass-api.de/api/interpreter"
QUERY = ('[out:json][timeout:180][maxsize:1073741824];'
         'way["highway"~"^(motorway|trunk)$"](22.0,24.5,31.8,36.9);'
         'out geom tags meta;')
GB = ("https://www.geoboundaries.org/data/snapshots/"
      "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/EGY")


def get(url, dest: Path, data=None):
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"  {dest.name}: already present ({dest.stat().st_size/1e6:.1f} MB)")
        return
    print(f"  {dest.name}: downloading ...")
    req = urllib.request.Request(url, data=data,
                                 headers={"User-Agent": "RoadGuardDemo/1.0"})
    with urllib.request.urlopen(req, timeout=240) as r:
        dest.write_bytes(r.read())
    print(f"  {dest.name}: {dest.stat().st_size/1e6:.1f} MB")


def derive_tfc_aadt(csv_path: Path):
    """Turn 20-minute classified counts into one AADT per OSM way.

    Each row is a 20-minute interval on one directional survey segment; summing
    the vehicle classes and averaging over the survey days gives vehicles per
    day. Where a way has two directions they are summed, which is the closest
    thing to the two-way AADT the model wants.
    """
    import collections
    import csv
    if not csv_path.exists():
        print("  traffic counts missing, skipping AADT derivation")
        return
    rows = list(csv.DictReader(csv_path.open()))
    classes = [c for c in rows[0] if c not in
               ("osm_id", "Day", "Date", "road_name", "direction", "hour_start",
                "hour_end", "segmentId")]
    total, days = collections.Counter(), collections.defaultdict(set)
    for r in rows:
        v = sum(int(r[c] or 0) for c in classes)
        total[r["osm_id"]] += v
        days[r["osm_id"]].add(r["Date"])
    aadt = {k: round(v / max(len(days[k]), 1)) for k, v in total.items()}
    out = DATA / "tfc_aadt_2024.json"
    out.write_text(json.dumps({"source": "Transport for Cairo, 2024 Greater Cairo traffic counts "
                                         "(data.transportforcairo.com), joinable by osm_id",
                               "aadt_by_osm_id": aadt}, indent=0))
    print(f"  AADT derived for {len(aadt)} OSM ways -> {out.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapillary", type=int, default=0,
                    help="also download N Mapillary tiles for the real-image work")
    args = ap.parse_args()
    DATA.mkdir(exist_ok=True)

    print("OpenStreetMap (motorway + trunk, Egypt):")
    get(OVERPASS, DATA / "osm_egypt.json",
        data=urllib.parse.urlencode({"data": QUERY}).encode())

    print("geoBoundaries (CC BY 4.0):")
    get(f"{GB}/ADM0/geoBoundaries-EGY-ADM0.geojson", DATA / "egy_adm0.geojson")
    get(f"{GB}/ADM1/geoBoundaries-EGY-ADM1.geojson", DATA / "egy_adm1.geojson")

    print("Transport for Cairo 2024 traffic counts (open data, joinable by osm_id):")
    counts = DATA / "tfc_traffic_counts_2024.csv"
    get("https://data.transportforcairo.com/catalog/cairo/traffic-survey-locations/"
        "2024_traffic_counts.csv", counts)
    derive_tfc_aadt(counts)

    if args.mapillary:
        tiles = json.loads((DATA / "mapillary" / "tiles.json").read_text())["tiles"]
        (DATA / "mapillary").mkdir(parents=True, exist_ok=True)
        print(f"Mapillary frames: {args.mapillary} tiles")
        for tile in tiles[:args.mapillary]:
            d = DATA / "mapillary" / tile
            d.mkdir(parents=True, exist_ok=True)
            get(f"https://huggingface.co/datasets/masterofaudio2077/egyptian-streets/"
                f"resolve/main/data/{tile}/r.tar", d / "r.tar")
    print("done")


if __name__ == "__main__":
    sys.exit(main())
