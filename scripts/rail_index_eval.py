"""Exposure index with derived crossings, tested on both incident sets.

Two changes over the first index: level crossings come from road/rail geometry rather
than OSM tags (4,642 derived against 2,251 tagged on segments), and the incident set is
the enlarged one - 60 located accidents 2014-2026 from Arabic news archives, against the
14 of the first pass.
"""
from __future__ import annotations

import difflib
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

REPORTS = ROOT / "reports"


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"\b(train|railway|station|el|al)\b", " ", s)
    return re.sub(r"[^a-z0-9\u0600-\u06FF]", "", s)


def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def place_station(places, stations):
    out = []
    names = [(norm(n), st) for st in stations for n in st["names"] if n]
    for p in places:
        keys = [norm(p.get("place_ar")), norm(p.get("place_en"))]
        hit = None
        for k in keys:
            if not k:
                continue
            exact = [(sn, st) for sn, st in names if sn == k and len(sn) >= 3]
            if exact:
                hit = exact[0][1]
                break
            part = sorted(((len(sn), st) for sn, st in names
                           if len(sn) >= 3 and len(k) >= 5 and (k in sn or sn in k)), key=lambda x: x[0])
            if part:
                hit = part[0][1]
                break
        out.append({**p, "station": hit["names"][0] if hit else None,
                    "lat": hit["lat"] if hit else None, "lon": hit["lon"] if hit else None})
    return out


def main():
    built = build_index()
    segs = built["segments"]
    pop, traffic = built["pop"], built["traffic"]
    derived = json.loads((ROOT / "data/rail_derived_crossings.json").read_text())

    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    stations = [{"names": [t for t in (e.get("tags", {}).get("name"),
                                       e.get("tags", {}).get("name:en"),
                                       e.get("tags", {}).get("name:ar")) if t],
                 "lat": e["lat"], "lon": e["lon"]}
                for e in pts if e.get("tags", {}).get("railway") in ("station", "halt", "stop")]

    sets = {
        "first_pass_14": json.loads((REPORTS / "rail_incident_check.json").read_text())["placed_incidents"],
        "expanded_60": json.loads((ROOT / "data/rail_incidents_expanded.json").read_text())["incidents"],
    }

    results = {}
    for name, items in sets.items():
        placed = []
        for p in place_station(items, stations):
            if p.get("lat") is None:
                continue
            best, bd = None, 1e9
            for s in segs:
                d = haversine((p["lat"], p["lon"]), (s["lat"], s["lon"]))
                if d < bd:
                    best, bd = s["segment_id"], d
            placed.append({**p, "segment_id": best, "dist_km": round(bd, 2)})

        def score(cross_source):
            idx = {}
            for s in segs:
                sid = s["segment_id"]
                c = (derived.get(sid, 0) if cross_source == "derived" else s["level_crossings"]) + 1e-9
                idx[sid] = c * traffic[sid] * pop[sid] / 1000.0
            order = sorted(segs, key=lambda s: -idx[s["segment_id"]])
            rank = {s["segment_id"]: i + 1 for i, s in enumerate(order)}
            n = len(order)
            dec = n // 10
            ranks = [rank[p["segment_id"]] for p in placed]
            return {"n_placed": len(ranks), "decile_cut": dec,
                    "in_top_decile": sum(1 for r in ranks if r <= dec),
                    "in_top_100": sum(1 for r in ranks if r <= 100),
                    "median_rank": float(np.median(ranks)),
                    "median_percentile": round(100 * float(np.median(ranks)) / n, 1),
                    "expected_by_chance": round(0.1 * len(ranks), 1)}

        results[name] = {"placed": len(placed), "unplaced": len(items) - len(placed),
                         "tagged_crossings": score("tagged"),
                         "derived_crossings": score("derived"),
                         "sample": [{k: p[k] for k in ("date", "place_en", "segment_id", "dist_km")}
                                    for p in placed[:8]]}

    out = {"derived_vs_tagged": json.loads((REPORTS / "rail_derived_crossings.json").read_text()),
           "results": results}
    (REPORTS / "rail_index_eval.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))

    L = ["# Exposure index: derived crossings, enlarged incident set", "",
         f"Derived crossings from road/rail geometry: {out['derived_vs_tagged']['derived_crossings']:,} "
         f"against {out['derived_vs_tagged']['tagged_crossings']:,} tagged on segments "
         f"({out['derived_vs_tagged']['segments_with_derived']:,} segments carry at least one "
         f"against {out['derived_vs_tagged']['segments_with_tagged']:,}).", ""]
    for name, r in results.items():
        L += [f"## {name.replace('_', ' ')} - {r['placed']} placed, {r['unplaced']} not placeable", "",
              "| Crossings source | In top decile | In top 100 | Median percentile | Chance |",
              "|---|---|---|---|---|"]
        for src in ("tagged", "derived"):
            s = r[f"{src}_crossings"]
            L.append(f"| {src} | {s['in_top_decile']}/{s['n_placed']} | {s['in_top_100']}/{s['n_placed']} | "
                     f"{s['median_percentile']} | {s['expected_by_chance']} |")
        L.append("")
    L += ["## How to read it", "",
          "- Top decile is the 412 highest-scoring of 4,128 segments. Chance would put 10% of "
          "the real accident sites there.",
          "- Incidents are placed at the station named in the report; village and crossing names "
          "that are not stations are matched by name where possible and otherwise dropped, so the "
          "placed count is lower than the collected count.", ""]
    (REPORTS / "rail_index_eval.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
