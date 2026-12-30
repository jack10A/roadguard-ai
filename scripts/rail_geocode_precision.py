"""Tighten where each accident happened, then re-test.

Each report names something: a level crossing, a village, a station, sometimes a km post.
Placing every accident at a station throws that away. This resolves each report to the
best point the text supports and records the precision class, so the tests can be run on
the well-located subset as well as on everything.

Classes, in order of precision:
  exact           - a named level crossing (placed at the crossing nearest the named place)
  between_stations- text says between two stations (none of the current reports do)
  village         - a village or landmark name resolved in the OSM gazetteer, projected
                    onto the nearest point of the rail alignment
  station_only    - only a station is supported by the text
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from rail_exposure_index import build_index  # noqa: E402
from rail_index_metrics import poisson_fit, predict  # noqa: E402

REPORTS = ROOT / "reports"
KS = [10, 25, 50, 100, 412]


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"\b(train|railway|station|el|al)\b", " ", s)
    return re.sub(r"[^a-z0-9\u0600-\u06FF]", "", s)


def km(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def side(px, py, ax, ay, bx, by):
    return (bx - ax) * (py - ay) - (by - ay) * (px - ax)


def crossing_points(net, roads):
    grid = {}
    for s in net:
        grid.setdefault((round(s["lat"] / 0.02), round(s["lon"] / 0.02)), []).append(s)
    pts, seen = [], set()
    for r in roads:
        geom = r.get("geometry") or []
        if len(geom) < 2:
            continue
        if r.get("bridge") or r.get("tunnel"):
            continue
        for (alat, alon), (blat, blon) in zip(geom[:-1], geom[1:]):
            mlat, mlon = (alat + blat) / 2, (alon + blon) / 2
            bi, bj = round(mlat / 0.02), round(mlon / 0.02)
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    for s in grid.get((bi + di, bj + dj), ()):
                        osm = s.get("osm", {})
                        if osm.get("bridge") or osm.get("tunnel"):
                            continue
                        for (x1, y1), (x2, y2) in zip(s["geometry"][:-1], s["geometry"][1:]):
                            s1 = side(alat, alon, x1, y1, x2, y2)
                            s2 = side(blat, blon, x1, y1, x2, y2)
                            if s1 == 0 or s2 == 0 or (s1 > 0) == (s2 > 0):
                                continue
                            d = min(abs(s1), abs(s2)) / max(math.hypot(x2 - x1, y2 - y1), 1e-9) * 111.0
                            if d > 0.05:
                                continue
                            key = (round(mlat, 4), round(mlon, 4))
                            if key in seen:
                                continue
                            seen.add(key)
                            pts.append((mlat, mlon, s["segment_id"], r.get("segment_id"), r.get("highway"), r.get("aadt") or 0))
    return pts


def project_to_rail(p, net):
    best = (1e9, None)
    for s in net:
        for (x1, y1), (x2, y2) in zip(s["geometry"][:-1], s["geometry"][1:]):
            vx, vy = x2 - x1, y2 - y1
            wx, wy = p[0] - x1, p[1] - y1
            L2 = vx * vx + vy * vy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, (wx * vx + wy * vy) / L2))
            q = (x1 + t * vx, y1 + t * vy)
            d = km(p, q)
            if d < best[0]:
                best = (d, q, s["segment_id"])
    return best


def main():
    net = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    roads = json.loads((ROOT / "data/world.json").read_text())["segments"]
    cpts = crossing_points(net, roads)

    places = json.loads((ROOT / "data/osm_places_egypt.json").read_text())["elements"]
    gaz = {}
    for e in places:
        for k in (e.get("tags", {}).get("name"), e.get("tags", {}).get("name:en")):
            if k:
                gaz.setdefault(norm(k), (e["lat"], e["lon"]))

    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    stations = [(norm(t), e["lat"], e["lon"], t) for e in pts
                for t in [e.get("tags", {}).get("name")] if t and e.get("tags", {}).get("railway") in ("station", "halt", "stop")]

    incidents = json.loads((ROOT / "data/rail_incidents_expanded.json").read_text())["incidents"]
    rows = []
    for inc in incidents:
        key = norm(inc["place_ar"])
        # exact station name only: substring matching put Masturah and Sharqia on the same
        # Sinai station, which is worse than not placing them at all
        st = next((s for s in stations if s[0] == key), None)
        anchor = (st[1], st[2]) if st else gaz.get(key)
        crossing_named = "مزلقان" in (inc.get("note", "") + inc.get("place_ar", "")) or "crossing" in (inc.get("note", "")).lower()

        cls, lat, lon, seg = "unplaced", None, None, ""
        if anchor and crossing_named:
            near = sorted(((km(anchor, (c[0], c[1])), c) for c in cpts), key=lambda x: x[0])
            if near and near[0][0] <= 15:
                cls, (lat, lon, seg) = "exact", (near[0][1][0], near[0][1][1], near[0][1][2])
        if cls == "unplaced" and key in gaz:
            d, q, sid = project_to_rail(gaz[key], net)
            if d <= 15:
                cls, (lat, lon, seg) = "village", (q[0], q[1], sid)
        if cls == "unplaced" and st:
            d, q, sid = project_to_rail((st[1], st[2]), net)
            cls, (lat, lon, seg) = "station_only", (q[0], q[1], sid)
        rows.append({**inc, "precision_class": cls, "latitude": lat, "longitude": lon,
                     "segment_id": seg})

    with (ROOT / "data/rail_accidents_geocoded.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    placed = [r for r in rows if r["segment_id"]]
    better = [r for r in placed if r["precision_class"] in ("exact", "between_stations")]
    wider = [r for r in placed if r["precision_class"] in ("exact", "between_stations", "village")]
    from collections import Counter
    counts = Counter(r["precision_class"] for r in rows)

    cpts_arr = np.array([(c[0], c[1]) for c in cpts])

    def near_cross(p):
        d = np.abs(cpts_arr[:, 0] - p[0]) + np.abs(cpts_arr[:, 1] - p[1])
        idx = np.argsort(d)[:40]
        return min(km(p, tuple(cpts_arr[i])) for i in idx)

    def proximity(subset, label):
        if not subset:
            return {"label": label, "n": 0}
        d = [near_cross((r["latitude"], r["longitude"])) for r in subset]
        return {"label": label, "n": len(d), "median_km": round(float(np.median(d)), 3),
                "within_100m_pct": round(100 * float(np.mean([x <= 0.1 for x in d])), 1),
                "within_1km_pct": round(100 * float(np.mean([x <= 1.0 for x in d])), 1)}

    built = build_index()
    segs = built["segments"]; pop, traffic = built["pop"], built["traffic"]
    idx = {s["segment_id"]: (s["level_crossings"] + 1e-9) * traffic[s["segment_id"]] * pop[s["segment_id"]] / 1000.0
           for s in segs}
    order = sorted(segs, key=lambda s: -idx[s["segment_id"]])
    n = len(order)

    def metrics(subset):
        hit = {r["segment_id"] for r in subset}
        base = len(hit) / n
        out = {}
        for k in KS:
            top = {s["segment_id"] for s in order[:k]}
            h = len(top & hit)
            out[k] = {"hits": h, "precision": round(h / k, 4),
                      "lift": round((h / k) / base, 2) if base else None}
        return {"segments": len(hit), "base_rate": round(base, 5), "at_k": out}

    by_cls = {c: [r for r in placed if r["precision_class"] == c] for c in ("exact", "village", "station_only")}
    res = {"class_counts": dict(counts), "placed": len(placed),
           "moved_out_of_station_only": counts.get("exact", 0) + counts.get("village", 0),
           "proximity": [proximity(by_cls["station_only"], "station only (before)"),
                         proximity(by_cls["village"], "village or landmark"),
                         proximity(by_cls["exact"], "named crossing (placed AT a crossing: circular)"),
                         proximity(placed, "all placed"),
                         proximity(better, "exact + between-stations")],
           "metrics": {"all": metrics(placed), "better": metrics(better), "wider": metrics(wider)}}
    (REPORTS / "rail_geocode_precision.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))

    L = ["# Tightening the accident locations", "",
         f"{len(incidents)} reports, {len(placed)} placed.", "",
         "| Precision class | Count |", "|---|---|"]
    for c in ("exact", "between_stations", "village", "station_only", "unplaced"):
        L.append(f"| {c} | {counts.get(c, 0)} |")
    L += ["", f"Accidents moved out of station-only: **{res['moved_out_of_station_only']}** "
              f"({counts.get('exact', 0)} at a named crossing, {counts.get('village', 0)} at a village "
              f"or landmark).", "", "## Distance to the nearest at-grade crossing", "",
          "| Subset | n | Median km | Within 100 m | Within 1 km |", "|---|---|---|---|---|"]
    for p in res["proximity"]:
        if p.get("n"):
            L.append(f"| {p['label']} | {p['n']} | {p['median_km']} | {p['within_100m_pct']}% | {p['within_1km_pct']}% |")
    L += ["", "## Precision at k, tagged-crossing index", "",
          "| k | All placed | Lift | Better-located | Lift |", "|---|---|---|---|---|"]
    for k in KS:
        a = res["metrics"]["all"]["at_k"][k]; b = res["metrics"]["better"]["at_k"][k]
        L.append(f"| {k} | {a['hits']} | {a['lift']}x | {b['hits']} | {b['lift']}x |")
    L += ["", f"Better-located subset: {res['metrics']['better']['segments']} segments carry "
              f"{len(better)} accidents.", ""]
    (REPORTS / "rail_geocode_precision.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
