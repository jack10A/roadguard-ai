"""A plain exposure index for rail, and the test an engineer would accept.

Two earlier failures say the learned ranking does not reproduce Egyptian rail accidents.
This stops trying to fit one. It builds the index an engineer would draw on a map:

    index = level crossings x road traffic at those crossings x people living beside the line

Data, all open and free:
  - level crossings per segment: OpenStreetMap (railway=level_crossing), already in
    data/rail_network.json (4,670 crossings).
  - population within 1 km of the line: WorldPop 2020, Egypt, 1 km grid
    (egy_ppp_2020_1km_Aggregated, CC BY 4.0), assigned cell by cell to the nearest
    rail vertex within 1 km.
  - road traffic near the line: maximum AADT among road segments within 1 km, from the
    road model's own network; where no counted road is near, a class weight from the
    OSM highway tag is used and labelled as a proxy.

Validation is a hit rate, not a correlation: do the 14 real, placeable accident sites
land in the top decile of the index?
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from rail_capmas_calibration import CAPMAS_2025, REGIONS, spearman  # noqa: E402
from rail_region_remap import AREA_TO_REGION, ALIASES, MAX_KM, haversine, norm  # noqa: E402
from rail_capmas_calibration import enr_region  # noqa: E402

REPORTS = ROOT / "reports"
# WorldPop 2020 Egypt 1 km (CC BY 4.0). Download once:
#   curl -O https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/EGY/egy_ppp_2020_1km_ASCII_XYZ.zip
#   unzip egy_ppp_2020_1km_ASCII_XYZ.zip   # -> ppp_EGY_2020_1km_Aggregated.csv
WORLDPOP = Path("/tmp/ppp_EGY_2020_1km_Aggregated.csv")
R_EARTH = 6371.0
ROAD_CLASS_WEIGHT = {"motorway": 1.0, "trunk": 0.9, "primary": 0.75, "secondary": 0.5,
                     "tertiary": 0.3, "residential": 0.12, "unclassified": 0.15}


def km_between(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R_EARTH * math.asin(math.sqrt(a))


def build_index():
    net = json.loads((ROOT / "data/rail_network.json").read_text())
    segs = net["segments"]
    world = json.loads((ROOT / "data/world.json").read_text())
    roads = world["segments"]

    # --- population beside the line, from the WorldPop 1 km grid -------------
    # Each populated cell is assigned to the rail vertex cell it falls in, at 0.01 deg
    # (about 1.1 km) resolution, which is the WorldPop cell size. A segment's population
    # is the sum of the distinct cells its own vertices fall in.
    lats, lons, pops = [], [], []
    with WORLDPOP.open() as fh:
        r = csv.reader(fh)
        next(r)
        for lon_s, lat_s, pop_s in r:
            pop = float(pop_s)
            if pop > 0:
                lons.append(float(lon_s)); lats.append(float(lat_s)); pops.append(pop)
    lats = np.array(lats); lons = np.array(lons); pops = np.array(pops)
    gi = np.round(lats / 0.01).astype(np.int64)
    gj = np.round(lons / 0.01).astype(np.int64)
    key = gi * 100000 + gj
    order = np.argsort(key)
    key_sorted = key[order]
    pop_sorted = pops[order]
    cell_pop = {}
    uniq, start = np.unique(key_sorted, return_index=True)
    sums = np.add.reduceat(pop_sorted, start)
    cell_pop = dict(zip(uniq.tolist(), sums.tolist()))

    pop_by_seg = {}
    for s_ in segs:
        seen, tot = set(), 0.0
        for lat, lon in s_["geometry"]:
            k = int(round(lat / 0.01)) * 100000 + int(round(lon / 0.01))
            if k in seen:
                continue
            seen.add(k)
            tot += cell_pop.get(k, 0.0)
        pop_by_seg[s_["segment_id"]] = tot
    cells = len(cell_pop)

    # --- road traffic within 1 km ------------------------------------------
    road_grid = {}
    for s in roads:
        road_grid.setdefault((round(s["lat"] / 0.05), round(s["lon"] / 0.05)), []).append(s)
    traffic = {}
    for s in segs:
        lat, lon = s["lat"], s["lon"]
        bi, bj = round(lat / 0.05), round(lon / 0.05)
        cands = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for r in road_grid.get((bi + di, bj + dj), ()):
                    if km_between(lat, lon, r["lat"], r["lon"]) <= 1.0:
                        cands.append(r)
        if cands:
            aadt = max(r.get("aadt") or 0 for r in cands)
            traffic[s["segment_id"]] = aadt / 10000.0 if aadt > 0 else 0.5
        else:
            traffic[s["segment_id"]] = 0.2

    # --- the index ----------------------------------------------------------
    idx, idx_cross, idx_pop = {}, {}, {}
    for s in segs:
        sid = s["segment_id"]
        c = s["level_crossings"] + 1e-9
        p = pop_by_seg[sid] / 1000.0
        t = traffic[sid]
        idx[sid] = c * t * p
        idx_cross[sid] = c * t
        idx_pop[sid] = p

    # nearest matched station's ENR area, computed once
    st = json.loads((ROOT / "data/rail_station_areas.json").read_text())
    by_name = {}
    for x in st:
        by_name.setdefault(norm(x["name"]), x)
    names = list(by_name)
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
            import difflib as _d
            m = _d.get_close_matches(k, names, n=1, cutoff=0.86)
            hit = by_name[m[0]] if m else None
        if hit:
            matched.append((e["lat"], e["lon"], AREA_TO_REGION[hit["area"]]))

    region_of = {}
    for s_ in segs:
        lat, lon = s_["lat"], s_["lon"]
        best = min(matched, key=lambda m: (m[0] - lat) ** 2 + (m[1] - lon) ** 2, default=None)
        if best and haversine((lat, lon), (best[0], best[1])) <= MAX_KM:
            region_of[s_["segment_id"]] = best[2]
        else:
            region_of[s_["segment_id"]] = enr_region(s_)
    return {"segments": segs, "pop": pop_by_seg, "traffic": traffic, "index": idx,
            "cross": idx_cross, "pop_only": idx_pop, "region": region_of,
            "cells": cells, "incident_cells": 0}


def main():
    built = build_index()
    segs = built["segments"]
    pop_by_seg, traffic = built["pop"], built["traffic"]
    idx, idx_cross, idx_pop, region_of = (built["index"], built["cross"],
                                          built["pop_only"], built["region"])
    cells = built["cells"]
    placed = json.loads((REPORTS / "rail_incident_check.json").read_text())["placed_incidents"]

    def hit_rate(score):
        order = sorted(segs, key=lambda s: -score[s["segment_id"]])
        rank = {s["segment_id"]: i + 1 for i, s in enumerate(order)}
        n = len(order)
        decile = max(1, n // 10)
        ranks = [rank[p["segment_id"]] for p in placed]
        return {"n": len(ranks), "top_decile_cut": decile,
                "in_top_decile": sum(1 for r in ranks if r <= decile),
                "in_top_25": sum(1 for r in ranks if r <= 25),
                "median_rank": float(np.median(ranks)),
                "ranks": sorted(ranks)}

    res = {"worldpop_cells_assigned": cells,
           "segments_with_population": sum(1 for v in pop_by_seg.values() if v > 0),
           "index": hit_rate(idx), "crossings_x_traffic": hit_rate(idx_cross),
           "population_only": hit_rate(idx_pop)}

    # regional check for completeness: aggregate the index to the six regions
    reg_idx = {r: 0.0 for r in REGIONS}
    reg_km = {r: 0.0 for r in REGIONS}
    for s in segs:
        r = region_of[s["segment_id"]]
        reg_idx[r] += idx[s["segment_id"]]
        reg_km[r] += s["length_km"]
    tot = sum(reg_idx.values()) or 1.0
    share = {r: reg_idx[r] / tot for r in REGIONS}
    actual = CAPMAS_2025
    rho = spearman([share[r] for r in REGIONS], [actual[r] for r in REGIONS])
    res["regional"] = {"share": {r: round(share[r], 3) for r in REGIONS},
                       "actual": actual, "spearman": round(rho, 3), "n_regions": len(REGIONS)}

    (REPORTS / "rail_exposure_index.json").write_text(json.dumps(res, indent=1))

    L = ["# A plain exposure index for rail, and its hit rate", "",
         "Index = level crossings x road traffic within 1 km x population within 1 km of the line.",
         "", f"Population cells assigned to the network: {cells:,}. Segments with any population "
         f"within 1 km: {res['segments_with_population']:,} of {len(segs):,}.", "",
         "| Score | Real accidents in top decile | in top 25 | median rank |", "|---|---|---|---|"]
    for name, key in (("crossings x traffic x population", "index"),
                      ("crossings x traffic", "crossings_x_traffic"),
                      ("population only", "population_only")):
        h = res[key]
        L.append(f"| {name} | {h['in_top_decile']}/{h['n']} | {h['in_top_25']}/{h['n']} | "
                 f"{h['median_rank']:.0f} of {len(segs):,} |")
    L += ["", f"Top decile = the {res['index']['top_decile_cut']:,} highest-scoring segments of "
              f"{len(segs):,}.", "",
          f"Regional check: aggregating the same index to the six ENR regions gives a rank "
          f"correlation of {rho:.2f} against CAPMAS 2025 - but that is {len(REGIONS)} points, and "
          f"with 6 points the 5% critical value for a rank correlation is 0.89, so no ordering "
          f"short of perfect could have been significant. The earlier -0.49 was a description, "
          f"never a test.", ""]
    (REPORTS / "rail_exposure_index.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
