"""Is the regional test failing because our regions are wrong?

The six ENR operating regions in rail_capmas_calibration.py are approximated from
latitude and longitude. egypttrains.com publishes ENR's own area for every one of its
649 stations (East Delta, Central Area, Southern Area, Middle Delta, West Delta,
Middle Area, plus a combined Central Area/Middle Delta for Menoufia). This script
assigns each of our 4,128 segments to a region by its nearest matched station's ENR
area, reports how much of the network each region gets under both mappings, and reruns
the same out-of-sample test: scale fixed on CAPMAS 2024, scored on CAPMAS 2025.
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
from rail_capmas_calibration import (CAPMAS_2024_NATIONAL, CAPMAS_2025,  # noqa: E402
                                     CAPMAS_2025_NATIONAL, REGIONS, enr_region, spearman)

REPORTS = ROOT / "reports"
MAX_KM = 30.0
AREA_TO_REGION = {"Central Area": "Central", "East Delta": "East Delta",
                  "West Delta": "West Delta", "Middle Delta": "Mid Delta",
                  "Middle Area": "Mid Region", "Southern Area": "South",
                  "Central Area|Middle Delta": "Mid Delta"}
ALIASES = {"cairo": "ramses", "misr": "alexandria", "shobraalkheima": "shobrakhemah",
           "benha": "banha", "elmansoura": "mansoura", "elmahallahelkubra": "mahallakubra",
           "itayelbarud": "itaybarud", "kafrelldawwar": "kafrdawar", "kafreldawwar": "kafrdawar",
           "damanhur": "damanhour", "bashtil": "upper-egypt"}


def norm(s: str) -> str:
    s = (s or "").lower()
    s = re.sub(r"\b(train|railway|station|el|al)\b", " ", s)
    return re.sub(r"[^a-z0-9]", "", s)


def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def main():
    stations = json.loads((ROOT / "data/rail_station_areas.json").read_text())
    by_name = {}
    for s in stations:
        by_name.setdefault(norm(s["name"]), s)
    keys = list(by_name)

    def lookup(name):
        k = norm(name)
        k = ALIASES.get(k, k)
        if k in by_name:
            return by_name[k]
        m = difflib.get_close_matches(k, keys, n=1, cutoff=0.86)
        return by_name[m[0]] if m else None

    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    matched = []
    for e in pts:
        t = e.get("tags", {})
        if t.get("railway") not in ("station", "halt", "stop"):
            continue
        n = t.get("name:en") or t.get("name")
        if not n:
            continue
        hit = lookup(n)
        if hit:
            matched.append({"lat": e["lat"], "lon": e["lon"], "daily": hit["daily"],
                            "area": hit["area"], "region": AREA_TO_REGION[hit["area"]]})

    segs = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    km_old, km_new, train_km = {}, {}, {}
    for r in REGIONS:
        km_old[r] = km_new[r] = train_km[r] = 0.0
    assigned = 0
    for s in segs:
        old = enr_region(s)
        near = min(((haversine((s["lat"], s["lon"]), (m["lat"], m["lon"])), m) for m in matched),
                   key=lambda x: x[0], default=(1e9, None))
        if near[0] <= MAX_KM:
            new, trains = near[1]["region"], near[1]["daily"]
            assigned += 1
        else:
            new, trains = old, float(np.median([m["daily"] for m in matched]))
        km_old[old] += s["length_km"]
        km_new[new] += s["length_km"]
        train_km[new] += trains * s["length_km"]

    tkm_total = sum(train_km.values()) or 1.0
    allocated = {r: CAPMAS_2024_NATIONAL * train_km[r] / tkm_total for r in REGIONS}
    actual = CAPMAS_2025
    rho = spearman([allocated[r] for r in REGIONS], [actual[r] for r in REGIONS])
    mae = float(np.mean([abs(allocated[r] - actual[r]) for r in REGIONS]))
    err = {r: round(allocated[r] - actual[r], 1) for r in REGIONS}

    out = {"stations_with_area": len(stations), "stations_matched": len(matched),
           "segments_assigned_by_station": assigned, "segments_total": len(segs),
           "km_by_region": {r: {"latitude_heuristic": round(km_old[r], 1),
                                "enr_station_area": round(km_new[r], 1)} for r in REGIONS},
           "predicted_2025": {r: round(allocated[r], 1) for r in REGIONS},
           "actual_2025": actual, "error": err,
           "spearman": round(rho, 3), "mae": round(mae, 2),
           "national_scale_error_pct": round(100 * (CAPMAS_2024_NATIONAL / CAPMAS_2025_NATIONAL - 1), 1)}
    (REPORTS / "rail_region_remap.json").write_text(json.dumps(out, indent=1))

    L = ["# Rail regions: our approximation against ENR's own area assignment", "",
         f"{len(stations)} stations carry an ENR area from egypttrains; {len(matched)} matched our "
         f"OSM stations by name, which reassigns {assigned} of {len(segs)} segments "
         f"(the rest keep the latitude/longitude heuristic).", "",
         "| Region | km, our latitude heuristic | km, ENR station area | Change |",
         "|---|---|---|---|"]
    for r in REGIONS:
        a, b = km_old[r], km_new[r]
        L.append(f"| {r} | {a:,.0f} | {b:,.0f} | {b - a:+,.0f} |")
    L += ["", "| Region | Predicted 2025 | Actual 2025 | Error |", "|---|---|---|---|"]
    for r in REGIONS:
        L.append(f"| {r} | {allocated[r]:.1f} | {actual[r]} | {err[r]:+.1f} |")
    L += ["", f"**Rank correlation with CAPMAS 2025: {rho:.2f}.** Mean absolute regional error "
              f"{mae:.1f} accidents.", "",
          "## How to read it", "",
          "- This is the same test as before with one thing changed: which region a segment "
          "belongs to. Exposure is the real station timetable count, the scale is fixed on "
          "CAPMAS 2024, and the score is 2025.",
          "- Menoufia stations carry a combined Central Area/Middle Delta label on the source "
          "site; they are assigned to Mid Delta here.", ""]
    (REPORTS / "rail_region_remap.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()


def lookup_area(seg):
    """Region of a segment, by its nearest matched station's ENR area."""
    stations = json.loads((ROOT / "data/rail_station_areas.json").read_text())
    by_name = {}
    for st in stations:
        by_name.setdefault(norm(st["name"]), st)
    keys = list(by_name)
    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    matched = []
    for e in pts:
        t = e.get("tags", {})
        if t.get("railway") not in ("station", "halt", "stop"):
            continue
        n = t.get("name:en") or t.get("name")
        if not n:
            continue
        k = norm(n)
        k = ALIASES.get(k, k)
        hit = by_name.get(k)
        if not hit:
            m = difflib.get_close_matches(k, keys, n=1, cutoff=0.86)
            hit = by_name[m[0]] if m else None
        if hit:
            matched.append((e["lat"], e["lon"], AREA_TO_REGION[hit["area"]]))
    lat, lon = seg["lat"], seg["lon"]
    best = min(matched, key=lambda m: haversine((lat, lon), (m[0], m[1])), default=None)
    if best and haversine((lat, lon), (best[0], best[1])) <= MAX_KM:
        return best[2]
    return enr_region(seg)
