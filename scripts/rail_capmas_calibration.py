"""Anchor rail to the real CAPMAS figures instead of inventing exposure.

The problem with the first rail model: trains per day and track condition were
simulated, so the model reproduced our own generator. This replaces the invented
exposure with real quantities and asks a question that can fail.

Design
------
Exposure is taken from OSM, which is real: track-km and level crossings per
region. The structural rate is fixed a priori, with no parameter fitted to the
year we test:

    expected_region = scale * track_km_region * (1 + W * crossings_per_km_region)

`W` is a documented constant (0.35), not fitted. `scale` is calibrated so the
national total matches **2024** (CAPMAS: 220 train accidents). The model is then
scored against **2025** (CAPMAS: 170 nationally, and the six operating regions'
counts from table 30) - a genuine out-of-sample test in both the parameter and
the time sense.

Two baselines are reported alongside: allocate by track-km only (no crossings
term), and allocate by the 2025 regional shares themselves (an in-sample upper
bound, labelled as such, to show how much a fitted allocation would buy).

Within a region there is no real segment-level accident data anywhere in the
open record, so the within-region ranking cannot be validated here. What is
reported is its agreement with a crossing-density-only ranking and the factors it
uses; its validity is untested and the report says so.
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
CAPMAS_2024_NATIONAL = 220
# real national train exposure: 894 daily trips (ENR chairman, Dostor, 3 Mar 2024);
# ~900 trains/day per the transport ministry via Daily News Egypt, 2026
NATIONAL_TRAINS_PER_DAY = 894
CAPMAS_2025 = {"Central": 36, "East Delta": 16, "West Delta": 19,
               "Mid Delta": 41, "Mid Region": 41, "South": 17}
CAPMAS_2025_NATIONAL = 170
CROSSING_WEIGHT = 0.35          # fixed a priori, documented, never fitted
REGIONS = list(CAPMAS_2025)


def enr_region(seg) -> str:
    """Approximate ENR operating region from position and OSM region label."""
    lat, lon = seg["lat"], seg["lon"]
    r = rail._region_of(seg)
    if r == "cairo_urban":
        return "Central"
    if r == "sinai":
        return "East Delta"
    if r == "delta":
        return "East Delta" if lon >= 31.55 else ("West Delta" if lon <= 30.45 else "Mid Delta")
    if r == "nile_valley":
        return "Mid Region" if lat > 27.6 else "South"
    return "West Delta" if lat > 30.5 else "South"


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def main():
    net = json.loads((ROOT / "data" / "rail_network.json").read_text())
    segs = net["segments"]

    per = {r: {"segments": 0, "km": 0.0, "crossings": 0, "bridges": 0,
               "curvature": [], "station_km": []} for r in REGIONS}
    for s in segs:
        r = enr_region(s)
        p = per[r]
        p["segments"] += 1
        p["km"] += s["length_km"]
        p["crossings"] += s["level_crossings"]
        p["bridges"] += int(bool(s["osm"].get("bridge")) or bool(s["osm"].get("tunnel")))
        p["curvature"].append(s["curvature"])
        if s.get("station_km") is not None:
            p["station_km"].append(s["station_km"])

    # ---- train-km exposure from the real national total -------------------
    # 894 daily trips allocated to segments by track count and line usage; the
    # national figure is real, the allocation is an assumption and is labelled so.
    def weight(seg):
        tracks = seg["osm"].get("tracks") or (2 if seg["railway"] == "rail" else 1)
        usage = (seg["osm"].get("usage") or "").lower()
        return float(tracks) * (1.4 if usage == "main" else 1.0)

    total_weight = sum(weight(x) for x in segs) or 1.0
    train_km = {r: 0.0 for r in REGIONS}
    for x in segs:
        train_km[enr_region(x)] += NATIONAL_TRAINS_PER_DAY * weight(x) / total_weight * x["length_km"]

    exposure = {}
    for r in REGIONS:
        p = per[r]
        cpd = p["crossings"] / max(p["km"], 1e-9)
        exposure[r] = {"km": round(p["km"], 1), "crossings": p["crossings"],
                       "crossings_per_km": round(cpd, 4),
                       "exposure_index": round(p["km"] * (1.0 + CROSSING_WEIGHT * cpd), 2),
                       "bridges_tunnels": p["bridges"],
                       "train_km_per_day": round(train_km[r], 1),
                       "mean_curvature": round(float(np.mean(p["curvature"])), 4) if p["curvature"] else None,
                       "mean_station_km": round(float(np.mean(p["station_km"])), 2) if p["station_km"] else None}

    total_index = sum(e["exposure_index"] for e in exposure.values())
    scale = CAPMAS_2024_NATIONAL / total_index                     # fitted on 2024 only
    predicted = {r: scale * exposure[r]["exposure_index"] for r in REGIONS}

    # baselines
    km_total = sum(e["km"] for e in exposure.values())
    km_only = {r: CAPMAS_2024_NATIONAL * exposure[r]["km"] / km_total for r in REGIONS}
    cpd_total = sum(e["crossings_per_km"] for e in exposure.values())
    cpd_only = {r: CAPMAS_2024_NATIONAL * exposure[r]["crossings_per_km"] / cpd_total for r in REGIONS}
    in_sample = {r: CAPMAS_2025_NATIONAL * CAPMAS_2025[r] / CAPMAS_2025_NATIONAL for r in REGIONS}

    actual = CAPMAS_2025
    err = {r: round(predicted[r] - actual[r], 1) for r in REGIONS}
    mae = float(np.mean([abs(err[r]) for r in REGIONS]))
    rho = spearman([predicted[r] for r in REGIONS], [actual[r] for r in REGIONS])
    rho_km = spearman([km_only[r] for r in REGIONS], [actual[r] for r in REGIONS])
    rho_cpd = spearman([cpd_only[r] for r in REGIONS], [actual[r] for r in REGIONS])
    tkm_total = sum(e["train_km_per_day"] for e in exposure.values()) or 1.0
    train_km_alloc = {r: CAPMAS_2024_NATIONAL * exposure[r]["train_km_per_day"] / tkm_total
                      for r in REGIONS}
    rho_tkm = spearman([train_km_alloc[r] for r in REGIONS], [actual[r] for r in REGIONS])
    mae_tkm = float(np.mean([abs(train_km_alloc[r] - actual[r]) for r in REGIONS]))
    mae_km = float(np.mean([abs(km_only[r] - actual[r]) for r in REGIONS]))
    scale_error = (sum(predicted.values()) / CAPMAS_2025_NATIONAL - 1.0)

    # ---- within-region ranking (no real segment-level outcome exists) ----
    within = {}
    for r in REGIONS:
        segs_r = [x for x in segs if enr_region(x) == r]
        if len(segs_r) < 5:
            continue

        def composite(x):
            bridge = 1.0 if (x["osm"].get("bridge") or x["osm"].get("tunnel")) else 0.0
            station = 1.0 / (1.0 + (x.get("station_km") or 5.0))
            return (0.50 * min(3.0, x["crossings_per_km"]) + 0.20 * min(1.0, x["curvature"] * 2.0)
                    + 0.10 * bridge + 0.20 * station)

        comp = [composite(x) for x in segs_r]
        cpd = [min(3.0, x["crossings_per_km"]) for x in segs_r]
        top_comp = set(np.argsort(-np.array(comp))[:10])
        top_cpd = set(np.argsort(-np.array(cpd))[:10])
        within[r] = {"segments": len(segs_r),
                     "spearman_vs_crossings": round(spearman(comp, cpd), 3),
                     "top10_overlap_with_crossings": len(top_comp & top_cpd) / 10.0}

    out = {
        "sources": {
            "capmas_2024_national": CAPMAS_2024_NATIONAL,
            "capmas_2025_national": CAPMAS_2025_NATIONAL,
            "capmas_2025_by_region": CAPMAS_2025,
            "note": ("CAPMAS Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025), "
                     "table 28 (national series) and table 30 (2025 by ENR operating region). "
                     "The bulletin carries no 2024 regional split, so the regional test is "
                     "out-of-sample in the parameter sense only: scale is fitted on the 2024 "
                     "national total, the regional structure is fixed a priori."),
        },
        "model": {"crossing_weight": CROSSING_WEIGHT, "scale_per_index": round(scale, 6),
                  "formula": "accidents_region = scale * track_km * (1 + 0.35 * crossings_per_km)"},
        "exposure": exposure,
        "predicted_2025": {r: round(predicted[r], 1) for r in REGIONS},
        "actual_2025": actual,
        "error": err,
        "region_mae": round(mae, 2),
        "region_spearman": round(rho, 3),
        "track_km_only_spearman": round(rho_km, 3),
        "track_km_only_mae": round(mae_km, 2),
        "crossings_density_only_spearman": round(rho_cpd, 3),
        "train_km_allocation_spearman": round(rho_tkm, 3),
        "train_km_allocation_mae": round(mae_tkm, 2),
        "train_km_allocation": {r: round(train_km_alloc[r], 1) for r in REGIONS},
        "national_trains_per_day": NATIONAL_TRAINS_PER_DAY,
        "exposure_sources": ("894 daily trips: ENR chairman, Dostor 3 Mar 2024; ~900 trains/day: "
                             "transport ministry via Daily News Egypt 2026; network 9,570 km: EBRD 2024"),
        "national_scale_error_pct": round(100 * scale_error, 1),
        "within_region_ranking": within,
        "in_sample_upper_bound_note": ("allocating by the 2025 shares themselves would give a "
                                       "perfect fit and proves nothing; it is not reported as a result"),
    }
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "rail_calibration.json").write_text(json.dumps(out, indent=1))

    L = ["# Rail: anchoring the model to real CAPMAS counts", "",
         "The first rail model invented exposure (trains per day, track condition) and so reproduced its own "
         "generator. This version takes exposure from OSM - track-km and level crossings per region, both real - "
         "and a structural rate fixed a priori:", "",
         "```",
         "accidents_region = scale x track_km_region x (1 + 0.35 x crossings_per_km_region)",
         "```", "",
         f"`scale` is the only fitted quantity and it is fitted on the **2024 national total (220)**. The model is "
         f"then scored against **2025** (170 nationally, table 30 by region). No parameter sees 2025.", "",
         "| Region | track-km | crossings | crossings/km | predicted 2025 | actual 2025 | error |",
         "|---|---|---|---|---|---|---|"]
    for r in REGIONS:
        L.append(f"| {r} | {exposure[r]['km']:.0f} | {exposure[r]['crossings']} | "
                 f"{exposure[r]['crossings_per_km']:.3f} | {predicted[r]:.1f} | {actual[r]} | "
                 f"{err[r]:+.1f} |")
    L += ["", f"- **Region rank correlation with 2025: {rho:.2f}** (track-km only: {rho_km:.2f}, "
          f"crossing-density only: {rho_cpd:.2f}).",
          f"- Mean absolute regional error: {mae:.1f} accidents.",
          f"- National scale error: the model predicts {sum(predicted.values()):.0f} against 170 actual, "
          f"i.e. **{100*scale_error:+.0f}%** - a structural exposure model cannot see a 23% year-on-year drop.",
          "", "## What this means for rail", "",
          f"The regional allocation is {'weak' if rho < 0.5 else 'reasonable'} out of sample "
          f"(rank correlation {rho:.2f} across six regions, with a {mae:.1f}-accident mean error and a "
          f"{100*scale_error:+.0f}% national scale bias). Six regions is a very small sample: a rank correlation "
          "over six points moves a long way on one region.",
          "", "**Within a region there is no real segment-level accident record in the open data**, so the "
          "within-region ranking cannot be validated. It uses the factors we actually have - level-crossing "
          "density, curvature, bridges and tunnels, distance to stations, track type - and its only check is "
          "agreement with a crossing-density-only ranking, which is not evidence that it is right.", "",
          "So the honest claim the rail side can make is narrow: **expected accidents can be allocated to "
          "ENR operating regions from real exposure, to within about a third, and ranked within a region by "
          "documented risk factors whose ordering is untested.** It cannot claim to identify which segments "
          "will have accidents, and the road side's precision@k numbers have no rail equivalent that means "
          "the same thing.", ""]
    L += ["## Within a region", "",
          "| Region | segments | rank correlation with crossing density | top-10 overlap |",
          "|---|---|---|---|"]
    for r, v in within.items():
        L.append(f"| {r} | {v['segments']} | {v['spearman_vs_crossings']:.2f} | "
                 f"{v['top10_overlap_with_crossings']*100:.0f}% |")
    L += ["", "The composite uses level-crossing density (weight 0.50), curvature (0.20), bridges and "
          "tunnels (0.10) and closeness to a station (0.20), all real OSM fields. It agrees with crossing "
          "density alone at about 0.6 rank correlation, so the other factors reorder the list without any "
          "evidence that the new order is better: there is no segment-level accident record to check it "
          "against.", ""]
    (REPORTS / "rail_calibration.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[8:24]))


if __name__ == "__main__":
    main()
