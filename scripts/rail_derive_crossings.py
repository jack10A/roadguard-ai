"""Find level crossings from road and rail geometry, instead of trusting OSM tags.

OSM tags 4,670 level crossings on the Egyptian network, and that coverage is unknown.
This derives crossing candidates directly: where a road segment crosses the rail line,
the two road endpoints fall on opposite sides of the rail alignment and both are close
to it. Output feeds the exposure index in place of the tagged count.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def side(px, py, ax, ay, bx, by):
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def main():
    net = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    roads = json.loads((ROOT / "data/world.json").read_text())["segments"]

    grid = {}
    for s in net:
        lat, lon = s["lat"], s["lon"]
        grid.setdefault((round(lat / 0.02), round(lon / 0.02)), []).append(s)

    derived = {}
    seen = set()
    n_cross = 0
    for r in roads:
        geom = r.get("geometry") or []
        if len(geom) < 2:
            continue
        for (alat, alon), (blat, blon) in zip(geom[:-1], geom[1:]):
            mid_lat, mid_lon = (alat + blat) / 2, (alon + blon) / 2
            bi, bj = round(mid_lat / 0.02), round(mid_lon / 0.02)
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    for s in grid.get((bi + di, bj + dj), ()):
                        g = s["geometry"]
                        for (x1, y1), (x2, y2) in zip(g[:-1], g[1:]):
                            s1 = side(alat, alon, x1, y1, x2, y2)
                            s2 = side(blat, blon, x1, y1, x2, y2)
                            if s1 == 0 or s2 == 0 or (s1 > 0) == (s2 > 0):
                                continue
                            # the road chord must be near the rail chord
                            d = min(abs(s1), abs(s2)) / max(
                                math.hypot(x2 - x1, y2 - y1), 1e-9) * 111.0
                            if d > 0.05:
                                continue
                            key = (round(mid_lat, 4), round(mid_lon, 4), s["segment_id"])
                            if key in seen:
                                continue
                            seen.add(key)
                            derived[s["segment_id"]] = derived.get(s["segment_id"], 0) + 1
                            n_cross += 1

    tagged = sum(s["level_crossings"] for s in net)
    per_seg_tagged = sum(1 for s in net if s["level_crossings"] > 0)
    out = {"derived_crossings": n_cross, "tagged_crossings": tagged,
           "segments_with_derived": len(derived), "segments_with_tagged": per_seg_tagged,
           "segments_total": len(net)}
    (REPORTS / "rail_derived_crossings.json").write_text(json.dumps(out, indent=1))
    (ROOT / "data/rail_derived_crossings.json").write_text(json.dumps(derived, indent=0))
    print(out)


if __name__ == "__main__":
    main()
