"""Trains per day per segment, from real station timetables, and the same out-of-sample test.

The exposure in rail_capmas_calibration.py was allocated by OSM tags, which measure how
much railway is mapped, not how much traffic it carries. This builds exposure from real
service counts instead: egypttrains.com, an independent timetable site, publishes the
number of daily trains stopping at 649 Egyptian stations (last updated 3 December 2026).
A train that stops at both ends of a segment must run on that segment, so the segment's
service count is the lower of its two nearest stations' counts.

That gives trains per day per segment from real data, aggregated to train-km per ENR
region. The test is unchanged and stays out of sample: calibrate the national total on
CAPMAS 2024 (220 train accidents), score the six regions against CAPMAS 2025 (170).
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
MAX_MATCH_KM = 20.0
# names the two sources spell differently; only the big stations need it
ALIASES = {
    "cairo": "ramses", "misr": "alexandria", "shobraalkheima": "shobrakhemah",
    "benha": "banha", "elmansoura": "mansoura", "elmahallahelkubra": "mahallakubra",
    "itayelbarud": "itaybarud", "kafrelldawwar": "kafrdawar", "kafreldawwar": "kafrdawar",
    "sidsalim": "sidsalim", "damanhur": "damanhour", "zifta": "zifta",
    "bashtil": "upper-egypt", "elmaragha": "maragha", "nagaahammadi": "nagaahammadi",
}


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
    counts = json.loads((ROOT / "data/rail_station_counts.json").read_text())
    by_name = {}
    for c in counts:
        by_name.setdefault(norm(c["name"]), c["daily"])
    keys = list(by_name)

    def lookup(name):
        k = norm(name)
        k = ALIASES.get(k, k)
        if k in by_name:
            return by_name[k]
        m = difflib.get_close_matches(k, keys, n=1, cutoff=0.86)
        return by_name[m[0]] if m else None

    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    osm = []
    for e in pts:
        t = e.get("tags", {})
        if t.get("railway") not in ("station", "halt", "stop"):
            continue
        n = t.get("name:en") or t.get("name")
        if not n:
            continue
        osm.append({"name": n, "lat": e["lat"], "lon": e["lon"], "daily": lookup(n)})

    matched = [o for o in osm if o["daily"]]
    segs = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]

    trains_by_seg, how = {}, {"two": 0, "one": 0, "none": 0}
    default = float(np.median([m["daily"] for m in matched]))
    for s in segs:
        d = sorted(((haversine((s["lat"], s["lon"]), (m["lat"], m["lon"])), m) for m in matched),
                   key=lambda x: x[0])[:2]
        near = [m["daily"] for dist, m in d if dist <= MAX_MATCH_KM]
        if len(near) == 2:
            trains_by_seg[s["segment_id"]] = min(near)
            how["two"] += 1
        elif len(near) == 1:
            trains_by_seg[s["segment_id"]] = near[0]
            how["one"] += 1
        else:
            trains_by_seg[s["segment_id"]] = default
            how["none"] += 1

    train_km = {r: 0.0 for r in REGIONS}
    km = {r: 0.0 for r in REGIONS}
    crossings = {r: 0 for r in REGIONS}
    for s in segs:
        r = enr_region(s)
        km[r] += s["length_km"]
        crossings[r] += s["level_crossings"]
        train_km[r] += trains_by_seg[s["segment_id"]] * s["length_km"]

    actual = CAPMAS_2025
    # structural variant: risk follows traffic AND how many places road users cross it
    cpd = {r: crossings[r] / max(km[r], 1e-9) for r in REGIONS}
    index = {r: train_km[r] * (1.0 + 0.35 * cpd[r]) for r in REGIONS}
    idx_total = sum(index.values()) or 1.0
    allocated_x = {r: CAPMAS_2024_NATIONAL * index[r] / idx_total for r in REGIONS}
    rho_x = spearman([allocated_x[r] for r in REGIONS], [actual[r] for r in REGIONS])
    mae_x = float(np.mean([abs(allocated_x[r] - actual[r]) for r in REGIONS]))

    total_km = sum(km.values())
    implied = sum(train_km.values()) / total_km          # km-weighted mean trains/day
    tkm_total = sum(train_km.values()) or 1.0
    allocated = {r: CAPMAS_2024_NATIONAL * train_km[r] / tkm_total for r in REGIONS}
    rho = spearman([allocated[r] for r in REGIONS], [actual[r] for r in REGIONS])
    mae = float(np.mean([abs(allocated[r] - actual[r]) for r in REGIONS]))
    err = {r: round(allocated[r] - actual[r], 1) for r in REGIONS}

    out = {"source": ("egypttrains.com station pages, 649 stations with daily train counts, "
                      "last updated 3 Dec 2026; independent timetable site, not ENR"),
           "stations_listed": len(counts), "stations_matched_to_osm": len(matched),
           "segments": {k: v for k, v in how.items()},
           "implied_mean_trains_per_day": round(implied, 1),
           "regional": {r: {"km": round(km[r], 1), "train_km_per_day": round(train_km[r], 1),
                            "predicted_2025": round(allocated[r], 1), "actual_2025": actual[r],
                            "error": err[r]} for r in REGIONS},
           "spearman": round(rho, 3), "mae": round(mae, 2),
           "crossing_variant": {"spearman": round(rho_x, 3), "mae": round(mae_x, 2),
                                "predicted_2025": {r: round(allocated_x[r], 1) for r in REGIONS},
                                "crossings_per_km": {r: round(cpd[r], 4) for r in REGIONS}},
           "national_scale_error_pct": round(100 * (CAPMAS_2024_NATIONAL / CAPMAS_2025_NATIONAL - 1), 1)}

    (REPORTS / "rail_station_exposure.json").write_text(json.dumps(out, indent=1))

    L = ["# Trains per day per line, from real station timetables", "",
         f"Source: egypttrains.com station pages, {len(counts)} stations with a daily train count "
         f"(site last updated 3 Dec 2026). {len(matched)} of them matched an OSM station by name.",
         "", f"Segments with two matched endpoints: {how['two']}, one: {how['one']}, "
         f"none (median fallback): {how['none']}.", "",
         f"Implied mean trains per day across the network: **{implied:.1f}** "
         f"(the national figure from ENR is 894 trips/day, so this counts services per segment, "
         f"not departures).", "",
         "| ENR region | km | train-km/day | Predicted 2025 | Actual 2025 | Error |",
         "|---|---|---|---|---|---|"]
    for r in REGIONS:
        d = out["regional"][r]
        L.append(f"| {r} | {d['km']:.0f} | {d['train_km_per_day']:,.0f} | "
                 f"{d['predicted_2025']:.1f} | {d['actual_2025']} | {d['error']:+.1f} |")
    L += ["", f"**Rank correlation with the 2025 regional counts: {rho:.2f}.** "
              f"Mean absolute regional error {mae:.1f} accidents. National scale fixed on 2024, "
              f"so the national error is the year-on-year drop ({out['national_scale_error_pct']:+.1f}%).", "",
          "", "### Adding level-crossing density", "",
          "| ENR region | crossings/km | Predicted 2025 | Actual 2025 |", "|---|---|---|---|"]
    for r in REGIONS:
        L.append(f"| {r} | {cpd[r]:.3f} | {allocated_x[r]:.1f} | {actual[r]} |")
    L += ["", f"Rank correlation with crossing density added: **{rho_x:.2f}**, "
              f"mean absolute regional error {mae_x:.1f}.", "",
          "## How to read it", "",
          "- The station counts are real published timetables, not a model. A segment's service "
          "count is the lower of its two nearest stations, because a train stopping at both must "
          "run between them.",
          "- Station counts include all services that stop, so a busy commuter station on a short "
          "line can outrank a long-distance trunk station. That is the correct measure of traffic "
          "on the segment, not of distance travelled.",
          "- The regional test is unchanged and still out of sample: one parameter fixed on 2024, "
          "scored on 2025.", ""]
    (REPORTS / "rail_station_exposure.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
