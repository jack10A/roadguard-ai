"""Build the national (Egypt) RoadGuard network from real OpenStreetMap data.

Fetch it once with (no key needed):

    curl -s -A "RoadGuardDemo/1.0" -X POST --data-urlencode 'data=
      [out:json][timeout:180][maxsize:1073741824];
      way["highway"~"^(motorway|trunk)$"](22.0,24.5,31.8,36.9);
      out geom tags;' https://overpass-api.de/api/interpreter -o data/osm_egypt.json

Output: data/network_national.json
  ~2,000 segments of the motorway/trunk network with, per segment:
    * real OSM attributes (geometry, highway class, lanes, maxspeed, surface, lit, ref)
    * a region label used by the risk model (urban, delta_rural, desert_highway,
      nile_valley, coastal, sinai)
    * per-field provenance so the app can show what is real and what is simulated
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

R_EARTH = 6371.0
TARGET_LEN_KM = 2.0
MIN_LEN_KM = 0.8
TARGET_SEGMENTS = 2000

CITIES = {
    "cairo": (30.045, 31.235, 0.30),
    "giza": (30.013, 31.208, 0.18),
    "alexandria": (31.200, 29.918, 0.22),
    "portsaid": (31.259, 32.301, 0.14),
    "suez": (29.966, 32.549, 0.14),
    "ismailia": (30.604, 32.271, 0.12),
    "aswan": (24.088, 32.899, 0.10),
    "luxor": (25.687, 32.639, 0.10),
    "asyut": (27.180, 31.183, 0.10),
    "minya": (28.109, 30.750, 0.10),
    "sohag": (26.556, 31.694, 0.10),
    "qena": (26.155, 32.716, 0.10),
    "benisuef": (29.074, 31.097, 0.10),
    "fayoum": (29.308, 30.842, 0.10),
    "mansoura": (31.043, 31.380, 0.10),
    "tanta": (30.788, 31.001, 0.10),
    "zagazig": (30.587, 31.502, 0.10),
    "damanhour": (31.034, 30.470, 0.10),
    "kafrelsheikh": (31.110, 30.940, 0.10),
    "hurghada": (27.257, 33.812, 0.12),
    "sharm": (27.915, 34.330, 0.12),
}


def _egypt_polygon():
    """geoBoundaries EGY ADM0 (CC BY 4.0), used to keep only Egyptian roads."""
    gj = json.loads((DATA / "egy_adm0.geojson").read_text())
    g = gj["features"][0]["geometry"]
    return g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]


def in_egypt(lon, lat, polys=None):
    polys = polys or _egypt_polygon()
    cnt = 0
    for poly in polys:
        ring = poly[0]
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
                cnt += 1
            j = i
    return cnt % 2 == 1


def hav(a, b):
    lat1, lon1 = a
    lat2, lon2 = b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(h))


def way_len(geom):
    return sum(hav((geom[i]["lat"], geom[i]["lon"]), (geom[i + 1]["lat"], geom[i + 1]["lon"]))
               for i in range(len(geom) - 1))


def near_city(lat, lon):
    for name, (clat, clon, r) in CITIES.items():
        if abs(lat - clat) < r and abs(lon - clon) < r * 1.15:
            return name
    return None


def region_of(lat, lon, tags):
    """Coarse but explicit regional classification for the risk model."""
    city = near_city(lat, lon)
    if city:
        return "urban", city
    # Sinai (east of the Gulf of Suez)
    if lon > 32.6 and lat > 28.4 and not (lat < 30.1 and lon > 32.4 and lat > 29.8):
        return "sinai", None
    # Red Sea coast
    if lon > 33.0 and lat < 28.4:
        return "coastal", None
    # North coast / Alexandria-Cairo desert road belt
    if lat > 30.6:
        return ("coastal" if lon < 30.4 else "delta_rural"), None
    # Nile valley south of Cairo
    if lat < 29.9 and 30.4 < lon < 33.2:
        return "nile_valley", None
    # Western desert corridors (Cairo-Alex desert road, Fayoum, Upper Egypt desert)
    if lon < 30.4:
        return "desert_highway", None
    return "delta_rural", None


def split_way(way, start_idx):
    geom = way["geometry"]
    if len(geom) < 3:
        return []
    tags = way["tags"]
    total = way_len(geom)
    if total < MIN_LEN_KM:
        return []
    n = max(1, round(total / TARGET_LEN_KM))
    chunk = total / n
    out, cur, acc, km = [], [geom[0]], 0.0, 0.0
    for i in range(1, len(geom)):
        d = hav((geom[i - 1]["lat"], geom[i - 1]["lon"]), (geom[i]["lat"], geom[i]["lon"]))
        acc += d
        km += d
        cur.append(geom[i])
        if acc >= chunk and i < len(geom) - 1:
            if acc >= MIN_LEN_KM:
                out.append(_mk(way, cur, km - acc, km, start_idx + len(out), tags))
            cur, acc = [geom[i]], 0.0
    if len(cur) >= 2 and acc >= MIN_LEN_KM:
        out.append(_mk(way, cur, km - acc, km, start_idx + len(out), tags))
    return out


def _num(tags, key, default=None):
    raw = tags.get(key)
    if raw is None:
        return default
    for tok in str(raw).replace(";", " ").split():
        if tok.isdigit():
            return int(tok)
    return default


def _mk(way, geom, km0, km1, idx, tags):
    mid = geom[len(geom) // 2]
    lat, lon = mid["lat"], mid["lon"]
    region, city = region_of(lat, lon, tags)
    lanes = _num(tags, "lanes")
    surface = (tags.get("surface") or "").lower()
    lit = tags.get("lit")
    seg = {
        "segment_id": f"EG-{idx + 1:04d}",
        "osm_way_id": way["id"],
        "name": tags.get("name") or tags.get("ref") or "Unnamed corridor",
        "name_en": tags.get("name:en") or "",
        "ref": tags.get("ref") or "",
        "highway": tags.get("highway"),
        "region": region,
        "city": city,
        "km_start": round(km0, 3), "km_end": round(km1, 3),
        "length_km": round(km1 - km0, 3),
        "lat": lat, "lon": lon,
        "geometry": [[n["lat"], n["lon"]] for n in geom],
        # real OSM attributes (None where OSM does not record them)
        "osm": {
            "lanes": lanes,
            "maxspeed_kph": _num(tags, "maxspeed"),
            "surface": surface or None,
            "lit": lit,
            "bridge": tags.get("bridge") == "yes",
            "tunnel": tags.get("tunnel") == "yes",
            "oneway": tags.get("oneway") in ("yes", "1", "true"),
            "toll": tags.get("toll") == "yes",
            "lanes_from_osm": lanes is not None,
        },
    }
    return seg


def curvature_of(geometry):
    if len(geometry) < 3:
        return 0.0
    lat0 = sum(p[0] for p in geometry) / len(geometry)
    kplat, kplon = 110.57, 111.32 * math.cos(math.radians(lat0))
    path = sum(math.hypot((b[0] - a[0]) * kplat, (b[1] - a[1]) * kplon)
               for a, b in zip(geometry, geometry[1:]))
    a, b = geometry[0], geometry[-1]
    straight = math.hypot((b[0] - a[0]) * kplat, (b[1] - a[1]) * kplon)
    return float(min(1.0, max(0.0, (path / max(straight, 0.05) - 1.0) / 0.8)))


def build():
    ways = json.loads((DATA / "osm_egypt.json").read_text())["elements"]
    # the bounding box reaches into Israel, Jordan, Libya and Sudan, so clip to
    # the actual country outline before anything else
    polys = _egypt_polygon()
    before = len(ways)
    ways = [w for w in ways
            if w.get("geometry") and in_egypt(w["geometry"][len(w["geometry"]) // 2]["lon"],
                                              w["geometry"][len(w["geometry"]) // 2]["lat"], polys)]
    print(f"ways in bbox {before}, inside Egypt {len(ways)}")
    ways.sort(key=lambda w: -way_len(w["geometry"]))
    segs = []
    for w in ways:
        segs.extend(split_way(w, len(segs)))
    # stratified sample: keep the network spread over regions
    buckets = {}
    for s in segs:
        buckets.setdefault(s["region"], []).append(s)
    rng = random.Random(11)
    for b in buckets.values():
        rng.shuffle(b)
    total = sum(len(b) for b in buckets.values())
    chosen = []
    for reg, b in buckets.items():
        take = max(1, round(TARGET_SEGMENTS * len(b) / total))
        chosen.extend(b[:take])
    chosen.sort(key=lambda s: (s["region"], s["name"], s["km_start"]))
    for i, s in enumerate(chosen, 1):
        s["segment_id"] = f"EG-{i:04d}"
        s["curvature"] = round(curvature_of(s["geometry"]), 3)
    net = {
        "source": "OpenStreetMap via Overpass API, highway=motorway|trunk, Egypt bbox",
        "license": "Road geometry and attributes (c) OpenStreetMap contributors, ODbL 1.0",
        "generated_segments": len(chosen),
        "regions": {r: sum(1 for s in chosen if s["region"] == r) for r in {s["region"] for s in chosen}},
        "segments": chosen,
    }
    (DATA / "network_national.json").write_text(json.dumps(net, ensure_ascii=False))
    km = sum(s["length_km"] for s in chosen)
    print(f"segments={len(chosen)} km={km:.0f} regions={net['regions']}")
    for k in ("maxspeed_kph", "lanes", "surface", "lit"):
        have = sum(1 for s in chosen if s["osm"].get(k) not in (None, ""))
        print(f"  real OSM {k}: {have}/{len(chosen)} ({100*have/len(chosen):.0f}%)")


if __name__ == "__main__":
    build()
