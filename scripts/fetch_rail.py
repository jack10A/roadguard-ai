"""Download Egyptian rail from OpenStreetMap (public, no key).

Rail lines, stations and level crossings inside the same Egypt bounding box the
road extract uses. OSM rail coverage in Egypt is thinner than the road network:
track is mapped, but speed, track count and electrification are often missing, so
every attribute carries a provenance label and the missing ones are simulated
from the line's class, exactly as the road pipeline does.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OVERPASS = "https://overpass-api.de/api/interpreter"
BBOX = "(22.0,24.5,31.8,36.9)"

QUERIES = {
    "rail_lines": ('[out:json][timeout:300][maxsize:1073741824];'
                   'way["railway"~"^(rail|light_rail|subway|narrow_gauge|tram)$"]'
                   + BBOX + ';out geom tags meta;'),
    "rail_points": ('[out:json][timeout:300][maxsize:1073741824];'
                    '('
                    'node["railway"="station"]' + BBOX + ';'
                    'node["railway"~"^(level_crossing|crossing)$"]' + BBOX + ';'
                    'node["railway"="halt"]' + BBOX + ';'
                    ');out geom tags meta;'),
}


def get(name: str, query: str) -> None:
    dest = DATA / f"osm_{name}.json"
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"  {dest.name}: already present ({dest.stat().st_size/1e6:.1f} MB)")
        return
    print(f"  {dest.name}: querying Overpass ...")
    data = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(OVERPASS, data=data,
                                 headers={"User-Agent": "RoadGuardDemo/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r:
        dest.write_bytes(r.read())
    doc = json.loads(dest.read_text())
    print(f"  {dest.name}: {len(doc.get('elements', []))} elements, "
          f"{dest.stat().st_size/1e6:.1f} MB")


if __name__ == "__main__":
    import urllib.parse  # noqa: F401  (used in get)
    for name, q in QUERIES.items():
        get(name, q)
