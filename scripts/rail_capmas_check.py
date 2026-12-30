"""External check for rail: CAPMAS 2025 train accidents by ENR region.

The bulletin (Annual Bulletin of Car and Train Accidents 2025, ref 71-21121-2025,
table 30) reports 170 train accidents in 2025, distributed over Egyptian
National Railways' six operating regions:

    Central 36, East Delta 16, West Delta 19, Mid Delta 41, Mid Region 41, South 17
    (39 deaths, 139 injured nationally)

Our segments are geographic, not ENR operating districts, so each segment is
mapped to the nearest operating region by position and OSM region label. The
mapping is approximate and the numbers below are reported with that caveat: this
is a directional check, not a calibration.

What it asks: does a ranking built from OSM geometry and simulated history put
its top segments where the railway actually has its accidents?
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import rail  # noqa: E402

REPORTS = ROOT / "reports"

CAPMAS_2025 = {  # table 30, train accidents by ENR operating region
    "Central": 36, "East Delta": 16, "West Delta": 19,
    "Mid Delta": 41, "Mid Region": 41, "South": 17,
}
CAPMAS_TOTAL = 170
CAPMAS_DEATHS = 39
CAPMAS_INJURED = 139


def enr_region(seg) -> str:
    """Approximate ENR operating region from position and OSM region label."""
    lat, lon = seg["lat"], seg["lon"]
    region = rail._region_of(seg)
    if region == "cairo_urban":
        return "Central"
    if region == "sinai":
        return "East Delta"
    if region == "delta":
        if lon >= 31.55:
            return "East Delta"
        if lon <= 30.45:
            return "West Delta"
        return "Mid Delta"
    if region == "nile_valley":
        return "Mid Region" if lat > 27.6 else "South"
    # coastal and desert corridors: north coast belongs to the Delta districts,
    # the Red Sea and Upper Egypt corridors to the South
    if lat > 30.5:
        return "West Delta"
    return "South"


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def main(seed=20261230):
    world = rail.build_world(seed)
    model = rail.fit(world)
    rows = rail.score(world, model)
    seg_by = {s["segment_id"]: s for s in world["segments"]}

    per_region = {r: {"segments": 0, "km": 0.0, "scores": []} for r in CAPMAS_2025}
    for r in rows:
        reg = enr_region(seg_by[r["segment_id"]])
        per_region[reg]["segments"] += 1
        per_region[reg]["km"] += r["length_km"]
        per_region[reg]["scores"].append(r["score"])

    top25 = sorted(rows, key=lambda r: -r["score"])[:25]
    top_regions = [enr_region(seg_by[r["segment_id"]]) for r in top25]
    share_top25 = {reg: top_regions.count(reg) / len(top25) for reg in CAPMAS_2025}
    share_network = {reg: per_region[reg]["segments"] / len(rows) for reg in CAPMAS_2025}

    regions = list(CAPMAS_2025)
    capmas_share = {r: CAPMAS_2025[r] / CAPMAS_TOTAL for r in regions}
    lift = {r: (share_top25[r] / share_network[r]) if share_network[r] else None for r in regions}
    rho = spearman([CAPMAS_2025[r] for r in regions], [float(np.mean(per_region[r]["scores"])) for r in regions])

    # how well does the model's own expected-accident total compare to the bulletin?
    model_total_6m = float(sum(r["score"] for r in rows))
    out = {
        "source": ("CAPMAS Annual Bulletin of Car and Train Accidents 2025 "
                   "(ref 71-21121-2025), table 30; figures cited, not redistributed"),
        "capmas_2025": {"train_accidents": CAPMAS_TOTAL, "deaths": CAPMAS_DEATHS,
                        "injured": CAPMAS_INJURED, "by_region": CAPMAS_2025},
        "mapping_note": ("ENR operating regions are not geographic districts; each segment is "
                         "assigned by position and OSM region label. Directional check only."),
        "regions": {r: {"segments": per_region[r]["segments"],
                        "km": round(per_region[r]["km"], 1),
                        "mean_score": round(float(np.mean(per_region[r]["scores"])), 3),
                        "share_network": round(share_network[r], 4),
                        "share_top25": round(share_top25[r], 4),
                        "lift": round(lift[r], 3) if lift[r] else None,
                        "capmas_share": round(capmas_share[r], 4)} for r in regions},
        "spearman_score_vs_capmas_region": round(rho, 3),
        "top25_lift_central_and_mid_regions": round(
            (share_top25["Central"] + share_top25["Mid Region"] + share_top25["Mid Delta"]) /
            max(share_network["Central"] + share_network["Mid Region"] + share_network["Mid Delta"], 1e-9), 3),
        "model_expected_accidents_6m": round(model_total_6m, 1),
        "capmas_expected_accidents_6m": round(CAPMAS_TOTAL / 2.0, 1),
    }
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "rail_capmas_check.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("spearman_score_vs_capmas_region",
                                          "top25_lift_central_and_mid_regions",
                                          "model_expected_accidents_6m",
                                          "capmas_expected_accidents_6m")}, indent=1))
    print(json.dumps(out["regions"], indent=1))


if __name__ == "__main__":
    main()
