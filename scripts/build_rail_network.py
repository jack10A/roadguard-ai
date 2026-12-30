"""Build the Egyptian rail network from the OSM extract.

Segments are ~2 km of track, clipped to the Egypt boundary, with the attributes a
rail risk model needs and OSM actually records:

  real      railway type, track count, electrification, gauge, usage, maxspeed,
            bridge/tunnel, name, geometry
  derived   curvature, distance to the nearest station, level crossings per km
            (counted from the crossing nodes within 120 m of the segment)
  missing   whatever OSM does not tag on that segment; left as None here and
            simulated downstream, never silently invented at build time

Output: data/rail_network.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np  # noqa: E402

from build_network_national import (_egypt_polygon, curvature_of, hav, in_egypt,  # noqa: E402
                                    region_of, way_len)

DATA = ROOT / "data"
TARGET_LEN_KM = 2.0
MIN_LEN_KM = 0.25
KEEP = {"rail", "light_rail", "narrow_gauge", "subway"}


def num(tags, key, default=None):
    raw = tags.get(key)
    if raw is None:
        return default
    for tok in str(raw).replace(";", " ").split():
        try:
            return float(tok)
        except ValueError:
            continue
    return default


def split(way, idx):
    geom = way["geometry"]
    if len(geom) < 3:
        return []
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
                out.append((cur, km - acc, km))
            cur, acc = [geom[i]], 0.0
    if len(cur) >= 2 and acc >= MIN_LEN_KM:
        out.append((cur, km - acc, km))
    return out


def hav_matrix(lat, lon, arr):
    """Vectorised haversine from one point to an (N,2) array of lat/lon."""
    if arr is None or len(arr) == 0:
        return None
    lats, lons = np.radians(arr[:, 0]), np.radians(arr[:, 1])
    la, lo = math.radians(lat), math.radians(lon)
    dlat, dlon = lats - la, lons - lo
    h = np.sin(dlat / 2) ** 2 + math.cos(la) * np.cos(lats) * np.sin(dlon / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def main():
    lines = json.loads((DATA / "osm_rail_lines.json").read_text())["elements"]
    points = json.loads((DATA / "osm_rail_points.json").read_text())["elements"]

    stations, crossings = [], []
    for n in points:
        if n.get("type") != "node":
            continue
        tags = n.get("tags", {})
        rw = tags.get("railway")
        if rw in ("station", "halt"):
            stations.append((n["lat"], n["lon"], tags.get("name") or "", rw))
        elif rw in ("level_crossing", "crossing"):
            crossings.append((n["lat"], n["lon"]))

    polys = _egypt_polygon()
    st_arr = np.array([[s[0], s[1]] for s in stations], float) if stations else None
    cr_arr = np.array([[c[0], c[1]] for c in crossings], float) if crossings else None

    segs = []
    for way in lines:
        if way.get("type") != "way":
            continue
        tags = way.get("tags", {})
        rw = tags.get("railway")
        if rw not in KEEP:
            continue
        mid = way["geometry"][len(way["geometry"]) // 2]
        if not in_egypt(mid["lon"], mid["lat"], polys):
            continue
        for geom, km0, km1 in split(way, len(segs)):
            mid = geom[len(geom) // 2]
            lat, lon = mid["lat"], mid["lon"]
            region, city = region_of(lat, lon, tags)
            d_cross = hav_matrix(lat, lon, cr_arr)
            xs = int((d_cross <= 0.12).sum()) if d_cross is not None else 0
            length = max(km1 - km0, 0.01)
            segs.append({
                "segment_id": f"EGR-{len(segs) + 1:04d}",
                "osm_way_id": way["id"],
                "name": tags.get("name") or tags.get("ref") or "Unnamed line",
                "railway": rw,
                "region": region,
                "city": city,
                "km_start": round(km0, 3), "km_end": round(km1, 3),
                "length_km": round(length, 3),
                "lat": lat, "lon": lon,
                "geometry": [[p["lat"], p["lon"]] for p in geom],
                "curvature": round(curvature_of([[p["lat"], p["lon"]] for p in geom]), 4),
                "level_crossings": xs,
                "crossings_per_km": round(xs / length, 3),
                "station_km": (round(float(hav_matrix(lat, lon, st_arr).min()), 3)
                               if st_arr is not None else None),
                "osm": {
                    "tracks": num(tags, "tracks"),
                    "maxspeed_kph": num(tags, "maxspeed"),
                    "electrified": tags.get("electrified"),
                    "gauge_mm": num(tags, "gauge"),
                    "usage": tags.get("usage"),
                    "service": tags.get("service"),
                    "bridge": tags.get("bridge") == "yes",
                    "tunnel": tags.get("tunnel") == "yes",
                },
            })

    km = sum(s["length_km"] for s in segs)
    out = {
        "asset_type": "rail",
        "source": "OpenStreetMap, ODbL (railway=rail/light_rail/narrow_gauge/subway ways, "
                  "stations, halts and level crossings), Egypt bounding box",
        "built_from": "data/osm_rail_lines.json, data/osm_rail_points.json",
        "segments": segs,
        "summary": {
            "segments": len(segs), "km": round(km, 1),
            "lines": len({s["name"] for s in segs}),
            "stations": len(stations), "level_crossings": len(crossings),
            "by_type": {t: sum(1 for s in segs if s["railway"] == t) for t in sorted(KEEP)},
            "with_speed_tag": sum(1 for s in segs if s["osm"]["maxspeed_kph"]),
            "with_tracks_tag": sum(1 for s in segs if s["osm"]["tracks"]),
            "with_gauge_tag": sum(1 for s in segs if s["osm"]["gauge_mm"]),
            "electrified_tagged": sum(1 for s in segs if s["osm"]["electrified"]),
            "segments_with_crossings": sum(1 for s in segs if s["level_crossings"]),
        },
    }
    (DATA / "rail_network.json").write_text(json.dumps(out))
    print(json.dumps(out["summary"], indent=1))


if __name__ == "__main__":
    main()
