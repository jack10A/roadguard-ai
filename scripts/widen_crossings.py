"""Derive level crossings from every road class, with a correct segment-intersection test.

Earlier versions tested against the infinite line of a rail chord, which produced
intersections on extensions far from the railway. This one requires the intersection to
fall inside both chords, and indexes rail chords over every cell they touch so long road
chords are not missed.
"""
from __future__ import annotations

import json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = Path("/tmp/roads_rail.json")
CELL = 0.005


def side(px, py, ax, ay, bx, by):
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def main():
    net = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    grid = {}
    for s in net:
        osm = s.get("osm", {})
        if osm.get("bridge") or osm.get("tunnel"):
            continue
        if (osm.get("service") or "") in ("yard", "siding", "spur", "crossover"):
            continue
        for (x1, y1), (x2, y2) in zip(s["geometry"][:-1], s["geometry"][1:]):
            for ci in range(int(min(x1, x2) / CELL), int(max(x1, x2) / CELL) + 1):
                for cj in range(int(min(y1, y2) / CELL), int(max(y1, y2) / CELL) + 1):
                    grid.setdefault((ci, cj), []).append((x1, y1, x2, y2, s["segment_id"]))

    d = json.loads(SRC.read_text())
    out, pairs, seen = [], set(), set()
    for w in d["elements"]:
        t = w.get("tags", {})
        if t.get("bridge") or t.get("tunnel") or t.get("layer") not in (None, "0"):
            continue
        g = w.get("geometry") or []
        if len(g) < 2:
            continue
        klass = t.get("highway")
        for a, b in zip(g[:-1], g[1:]):
            (alat, alon), (blat, blon) = (a["lat"], a["lon"]), (b["lat"], b["lon"])
            cands = set()
            for ci in range(int(min(alat, blat) / CELL), int(max(alat, blat) / CELL) + 1):
                for cj in range(int(min(alon, blon) / CELL), int(max(alon, blon) / CELL) + 1):
                    for c in grid.get((ci, cj), ()):
                        cands.add(c)
            for x1, y1, x2, y2, sid in cands:
                s1 = side(alat, alon, x1, y1, x2, y2)
                s2 = side(blat, blon, x1, y1, x2, y2)
                if (s1 > 0) == (s2 > 0):
                    continue
                tpar = s1 / (s1 - s2)
                ix, iy = alat + tpar * (blat - alat), alon + tpar * (blon - alon)
                vx, vy = x2 - x1, y2 - y1
                u = ((ix - x1) * vx + (iy - y1) * vy) / max(vx * vx + vy * vy, 1e-12)
                if not (0.0 <= u <= 1.0):
                    continue
                pair = (w["id"], sid)
                if pair in pairs:
                    continue
                pairs.add(pair)
                k = (round(ix, 4), round(iy, 4))
                if k in seen:
                    continue
                seen.add(k)
                out.append({"lat": ix, "lon": iy, "segment_id": sid,
                            "road_class": klass, "road_way_id": w["id"]})
    (ROOT / "data/crossings_widened.json").write_text(json.dumps(out))
    from collections import Counter
    print("crossings", len(out), Counter(c["road_class"] for c in out).most_common())


if __name__ == "__main__":
    main()
