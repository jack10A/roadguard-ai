"""Build the RoadGuard road network from real OpenStreetMap geometry.

Input:  data/osm_ways.json   (Overpass API response, ways with geometry)
Output: data/network.json    (~240 linear segments with real coordinates)

Data provenance: road geometry (c) OpenStreetMap contributors, ODbL 1.0.
Everything else in RoadGuard (condition, traffic, incidents, costs, crews)
is simulated and labelled as such in the UI and README.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

R_EARTH = 6371.0
TARGET_LEN_KM = 1.2
MIN_LEN_KM = 0.45
TARGET_SEGMENTS = 480
GRID = 6  # spatial strata so the network is not clumped in one district


def haversine_km(a, b):
    lat1, lon1 = a
    lat2, lon2 = b
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dlmb = math.radians(lon2 - lon1)
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(h))


def way_length_km(geom):
    return sum(haversine_km((geom[i]["lat"], geom[i]["lon"]),
                            (geom[i + 1]["lat"], geom[i + 1]["lon"]))
               for i in range(len(geom) - 1))


def split_way(way, start_index):
    """Cut a way into ~TARGET_LEN_KM chunks on node boundaries."""
    geom = way["geometry"]
    if len(geom) < 3:
        return []
    tags = way["tags"]
    total = way_length_km(geom)
    if total < MIN_LEN_KM:
        return []
    n_chunks = max(1, round(total / TARGET_LEN_KM))
    chunk_len = total / n_chunks
    out = []
    # walk nodes, closing a chunk when it has accumulated chunk_len
    cur = [geom[0]]
    acc = 0.0
    km = 0.0
    for i in range(1, len(geom)):
        d = haversine_km((geom[i - 1]["lat"], geom[i - 1]["lon"]),
                         (geom[i]["lat"], geom[i]["lon"]))
        acc += d
        km += d
        cur.append(geom[i])
        if acc >= chunk_len and i < len(geom) - 1:
            seg_len = acc
            if seg_len >= MIN_LEN_KM:
                out.append(_mk(way, cur, km - seg_len, km, start_index + len(out), tags))
            cur = [geom[i]]
            acc = 0.0
    if len(cur) >= 2 and acc >= MIN_LEN_KM:
        out.append(_mk(way, cur, km - acc, km, start_index + len(out), tags))
    return out


def _mk(way, geom, km_start, km_end, idx, tags):
    mid = geom[len(geom) // 2]
    lanes_raw = tags.get("lanes")
    try:
        lanes = int(str(lanes_raw).split(";")[0])
    except (TypeError, ValueError):
        lanes = {"motorway": 3, "trunk": 3, "primary": 2}.get(tags.get("highway"), 2)
    return {
        "segment_id": f"SEG-{idx + 1:04d}",
        "osm_way_id": way["id"],
        "name": tags.get("name") or "Unnamed corridor",
        "name_en": tags.get("name:en") or "",
        "highway": tags.get("highway"),
        "lanes": lanes,
        "maxspeed_kph": _speed(tags),
        "bridge": tags.get("bridge") == "yes",
        "tunnel": tags.get("tunnel") == "yes",
        "oneway": tags.get("oneway") in ("yes", "1", "true"),
        "km_start": round(km_start, 3),
        "km_end": round(km_end, 3),
        "length_km": round(km_end - km_start, 3),
        "lat": mid["lat"],
        "lon": mid["lon"],
        "geometry": [[n["lat"], n["lon"]] for n in geom],
    }


def _speed(tags):
    raw = tags.get("maxspeed", "")
    for tok in str(raw).replace(";", " ").split():
        if tok.isdigit():
            return int(tok)
    return {"motorway": 100, "trunk": 80, "primary": 60}.get(tags.get("highway"), 60)


def build():
    src = DATA / "osm_ways.json"
    ways = json.loads(src.read_text())["elements"]
    ways.sort(key=lambda w: -way_length_km(w["geometry"]))
    segs = []
    for w in ways:
        segs.extend(split_way(w, len(segs)))
    # spatial stratification: bucket by grid cell, then round-robin so every
    # district of the city is represented
    lats = [s["lat"] for s in segs]
    lons = [s["lon"] for s in segs]
    lat0, lat1, lon0, lon1 = min(lats), max(lats), min(lons), max(lons)
    buckets = {}
    for s in segs:
        gy = min(GRID - 1, int((s["lat"] - lat0) / (lat1 - lat0 + 1e-9) * GRID))
        gx = min(GRID - 1, int((s["lon"] - lon0) / (lon1 - lon0 + 1e-9) * GRID))
        buckets.setdefault((gy, gx), []).append(s)
    rng = random.Random(7)
    for b in buckets.values():
        rng.shuffle(b)
    chosen, keys = [], sorted(buckets)
    i = 0
    while len(chosen) < TARGET_SEGMENTS and any(buckets[k] for k in keys):
        k = keys[i % len(keys)]
        if buckets[k]:
            chosen.append(buckets[k].pop())
        i += 1
    chosen.sort(key=lambda s: (s["name"], s["km_start"]))
    for n, s in enumerate(chosen, 1):
        s["segment_id"] = f"SEG-{n:04d}"
    network = {
        "source": "OpenStreetMap via Overpass API (ways: highway=motorway|trunk|primary, named, Cairo bbox 29.98,31.15,30.12,31.40)",
        "license": "Road geometry (c) OpenStreetMap contributors, ODbL 1.0",
        "generated_segments": len(chosen),
        "segments": chosen,
    }
    (DATA / "network.json").write_text(json.dumps(network, ensure_ascii=False))
    print(f"segments={len(chosen)} total_km={sum(s['length_km'] for s in chosen):.1f} "
          f"corridors={len({s['name'] for s in chosen})}")


if __name__ == "__main__":
    build()
