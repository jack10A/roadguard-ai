"""Split derived crossings into level crossings and grade-separated ones, then ask the
question the index depends on: do real accidents happen at crossings at all?

Classification uses the OSM tags we already hold: a crossing is grade-separated if the
road there is tagged bridge or tunnel, or the rail segment is. Everything else is treated
as at-grade. No imagery is used yet, and that limitation is reported.

The hypothesis test compares the distance from each located accident to the nearest
at-grade crossing against the same distance for random points on the network.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
R = 6371.0


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def side(px, py, ax, ay, bx, by):
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def main():
    net = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    roads = json.loads((ROOT / "data/world.json").read_text())["segments"]
    rail_by_id = {s["segment_id"]: s for s in net}

    grid = {}
    for s in net:
        grid.setdefault((round(s["lat"] / 0.02), round(s["lon"] / 0.02)), []).append(s)

    level_pts, sep_pts = [], []
    per_seg = {}
    seen = set()
    for r in roads:
        geom = r.get("geometry") or []
        if len(geom) < 2:
            continue
        road_grade = bool(r.get("bridge")) or bool(r.get("tunnel"))
        for (alat, alon), (blat, blon) in zip(geom[:-1], geom[1:]):
            mlat, mlon = (alat + blat) / 2, (alon + blon) / 2
            bi, bj = round(mlat / 0.02), round(mlon / 0.02)
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    for s in grid.get((bi + di, bj + dj), ()):
                        for (x1, y1), (x2, y2) in zip(s["geometry"][:-1], s["geometry"][1:]):
                            s1 = side(alat, alon, x1, y1, x2, y2)
                            s2 = side(blat, blon, x1, y1, x2, y2)
                            if s1 == 0 or s2 == 0 or (s1 > 0) == (s2 > 0):
                                continue
                            d = min(abs(s1), abs(s2)) / max(math.hypot(x2 - x1, y2 - y1), 1e-9) * 111.0
                            if d > 0.05:
                                continue
                            key = (round(mlat, 4), round(mlon, 4), s["segment_id"])
                            if key in seen:
                                continue
                            seen.add(key)
                            osm = s.get("osm", {})
                            rail_grade = bool(osm.get("bridge")) or bool(osm.get("tunnel")) or s.get("railway") == "tunnel"
                            pt = (round(mlat, 5), round(mlon, 5))
                            rec = per_seg.setdefault(s["segment_id"], {"level": 0, "separated": 0})
                            if road_grade or rail_grade:
                                rec["separated"] += 1
                                sep_pts.append(pt)
                            else:
                                rec["level"] += 1
                                level_pts.append(pt)

    # --- do accidents sit near at-grade crossings? --------------------------
    rows = list(__import__("csv").DictReader((ROOT / "data/rail_accidents_located.csv").open()))
    acc = [(float(r["latitude"]), float(r["longitude"])) for r in rows
           if r["latitude"] and r["latitude"] != "None"]
    pts = np.array(level_pts)

    def nearest_km(p, arr):
        d = np.abs(arr[:, 0] - p[0]) + np.abs(arr[:, 1] - p[1])
        idx = np.argsort(d)[:40]
        return min(km(p, tuple(arr[i])) for i in idx)

    acc_d = [nearest_km(p, pts) for p in acc]

    rng = random.Random(20261230)
    null_med = []
    for _ in range(200):
        sample = []
        for _ in range(len(acc)):
            s = rng.choice(net)
            g = s["geometry"]
            a, b = g[0], g[-1]
            t = rng.random()
            sample.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        null_med.append(float(np.median([nearest_km(p, pts) for p in sample])))
    obs = float(np.median(acc_d))
    p_val = float(np.mean([m <= obs for m in null_med]))

    out = {"crossings": {"level": len(level_pts), "separated": len(sep_pts),
                         "segments_with_level": len(per_seg)},
           "distance_to_nearest_level_crossing_km": {
               "accidents_median": round(obs, 3),
               "accidents_within_100m": round(100 * float(np.mean([d <= 0.1 for d in acc_d])), 1),
               "accidents_within_500m": round(100 * float(np.mean([d <= 0.5 for d in acc_d])), 1),
               "accidents_within_1km": round(100 * float(np.mean([d <= 1.0 for d in acc_d])), 1),
               "null_median_median": round(float(np.median(null_med)), 3),
               "null_median_p05": round(float(np.percentile(null_med, 5)), 3),
               "null_median_p95": round(float(np.percentile(null_med, 95)), 3),
               "p_value_permutation": round(p_val, 3),
               "n_accidents": len(acc)}}
    (REPORTS / "rail_crossing_test.json").write_text(json.dumps(out, indent=1))
    (ROOT / "data/rail_crossings_classified.json").write_text(json.dumps(per_seg, indent=0))

    L = ["# Do real rail accidents happen at level crossings?", "",
         f"Derived crossings: {len(level_pts):,} at grade, {len(sep_pts):,} grade-separated "
         f"(road or rail tagged bridge/tunnel). {len(per_seg):,} segments carry at least one "
         f"at-grade crossing.", "",
         f"Distance from each of {len(acc)} located accidents to the nearest at-grade crossing:",
         f"median **{obs:.2f} km**; {out['distance_to_nearest_level_crossing_km']['accidents_within_100m']}% "
         f"within 100 m, {out['distance_to_nearest_level_crossing_km']['accidents_within_500m']}% within "
         f"500 m, {out['distance_to_nearest_level_crossing_km']['accidents_within_1km']}% within 1 km.", "",
         f"Null: random points on the network give a median of {out['distance_to_nearest_level_crossing_km']['null_median_median']:.2f} km "
         f"(90% of draws between {out['distance_to_nearest_level_crossing_km']['null_median_p05']:.2f} and "
         f"{out['distance_to_nearest_level_crossing_km']['null_median_p95']:.2f}). "
         f"Permutation p = {p_val:.3f}.", "",
         "## How to read it", "",
         "- A p value near 1 means real accidents are no closer to crossings than random points, and "
         "no crossing-based index can work; a small p means they cluster, and the index has something "
         "to rank on.",
         "- Classification uses OSM bridge/tunnel tags only. A grade-separated crossing whose bridge "
         "is untagged is counted as at grade, which makes the at-grade layer noisier, not cleaner.", ""]
    (REPORTS / "rail_crossing_test.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
