"""Rebuild the crossing register on every road class, with a corrected geometry test."""
from __future__ import annotations

import csv, json, math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
CLASS_WEIGHT = {"motorway": 1.0, "trunk": 0.9, "primary": 0.75, "secondary": 0.5, "tertiary": 0.3,
                "unclassified": 0.15, "residential": 0.12, "service": 0.05, "track": 0.03,
                "path": 0.01, "living_street": 0.05, "footpath": 0.01}
FORMAL = {"primary", "secondary", "tertiary"}


def km(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def main():
    import sys
    sys.path.insert(0, str(ROOT))
    from rail_exposure_index import build_index
    built = build_index()
    pop, region = built["pop"], built["region"]

    new = json.loads((ROOT / "data/crossings_widened.json").read_text())
    old = list(csv.DictReader((ROOT / "data/crossing_register.csv").open()))
    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    stations = [(e["lat"], e["lon"]) for e in pts
                if e.get("tags", {}).get("railway") in ("station", "halt", "stop")]

    rows = []
    for c in new:
        klass = c["road_class"]
        near_st = min((km((c["lat"], c["lon"]), s) for s in stations), default=None)
        rows.append({"crossing_id": "", "latitude": round(c["lat"], 6), "longitude": round(c["lon"], 6),
                     "segment_id": c["segment_id"], "enr_region": region.get(c["segment_id"], ""),
                     "road_class": klass,
                     "crossing_type": "formal" if klass in FORMAL else "informal",
                     "traffic_proxy": round(CLASS_WEIGHT.get(klass, 0.1), 3),
                     "population_within_1km": round(pop.get(c["segment_id"], 0.0)),
                     "distance_to_nearest_station_km": round(near_st, 2) if near_st is not None else "",
                     "protection": "unknown"})
    for r in rows:
        r["exposure_score"] = round(r["traffic_proxy"] * (r["population_within_1km"] / 1000.0), 4)
    rows.sort(key=lambda r: -r["exposure_score"])
    for i, r in enumerate(rows, 1):
        r["crossing_id"] = f"XC-{i:04d}"
        r["exposure_rank"] = i

    with (ROOT / "data/crossing_register_widened.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    acc = list(csv.DictReader((ROOT / "data/rail_accidents_geocoded.csv").open()))
    placed = [a for a in acc if a["latitude"] not in ("", "None")]
    old_pts = [(float(o["latitude"]), float(o["longitude"])) for o in old]
    new_pts = [(r["latitude"], r["longitude"]) for r in rows]

    def dists(subset, pts_):
        out = []
        for a in subset:
            p = (float(a["latitude"]), float(a["longitude"]))
            out.append(min(km(p, q) for q in pts_))
        return out

    d_old, d_new = dists(placed, old_pts), dists(placed, new_pts)
    moved = sum(1 for a, b in zip(d_old, d_new) if a > 1.0 and b <= 0.1)

    out = {"crossings": len(rows),
           "formal": sum(1 for r in rows if r["crossing_type"] == "formal"),
           "informal": sum(1 for r in rows if r["crossing_type"] == "informal"),
           "accidents": {"n": len(placed),
                         "median_km_before": round(float(__import__("numpy").median(d_old)), 3),
                         "median_km_after": round(float(__import__("numpy").median(d_new)), 3),
                         "within_100m_before": sum(1 for d in d_old if d <= 0.1),
                         "within_100m_after": sum(1 for d in d_new if d <= 0.1),
                         "within_1km_before": sum(1 for d in d_old if d <= 1.0),
                         "within_1km_after": sum(1 for d in d_new if d <= 1.0),
                         "moved_from_far_to_near": moved}}
    (REPORTS / "crossing_register_widened.json").write_text(json.dumps(out, indent=1))

    informal = [r for r in rows if r["crossing_type"] == "informal"][:10]
    L = ["# Crossing register, widened to every road class", "",
         f"**{out['crossings']:,} crossings**: {out['formal']:,} formal (primary, secondary, tertiary) "
         f"and {out['informal']:,} informal (residential, service, track, path, unclassified).", "",
         "Protection: **unknown for all of them.** Nothing here is a risk score; the ranking is "
         "exposure only.", "",
         "## Do the accidents sit near crossings that were missing before?", "",
         "| Measure | Old register (trunk only) | Widened register |", "|---|---|---|",
         f"| Median distance, accident to nearest crossing | {out['accidents']['median_km_before']} km | "
         f"{out['accidents']['median_km_after']} km |",
         f"| Accidents within 100 m | {out['accidents']['within_100m_before']}/{out['accidents']['n']} | "
         f"{out['accidents']['within_100m_after']}/{out['accidents']['n']} |",
         f"| Accidents within 1 km | {out['accidents']['within_1km_before']}/{out['accidents']['n']} | "
         f"{out['accidents']['within_1km_after']}/{out['accidents']['n']} |",
         "", f"Accidents that moved from more than 1 km away to within 100 m: "
             f"**{moved}**.", "",
         "## The worst informal crossings by exposure", "",
         "| Rank | Crossing | Road class | Traffic proxy | Population within 1 km | Nearest station |",
         "|---|---|---|---|---|---|"]
    for r in informal:
        L.append(f"| {r['exposure_rank']} | {r['crossing_id']} | {r['road_class']} | {r['traffic_proxy']} | "
                 f"{int(r['population_within_1km']):,} | {r['distance_to_nearest_station_km']} km |")
    L += ["", "## A correction", "",
          "The first register (2,335 crossings) was derived with a test against the infinite line of "
          "each rail chord, which counted intersections on extensions far from the railway: its top "
          "entry sat 49 km from the nearest chord of its own rail segment. That register is "
          "superseded by this one, which requires the intersection to fall inside both chords and "
          "indexes rail chords over every cell they touch. The numbers above compare against the old "
          "layer only to answer the coverage question.", "",
          "## Limits", "",
          "- Traffic is a road-class proxy for every crossing here; the counted AADT belongs to the "
          "separate trunk layer and is not carried across.",
          "- Rail yard, siding and spur tracks are excluded, so a street crossing a yard is not counted.",
          "- Protection remains unknown: free satellite at 0.3-0.6 m/pixel does not separate a barrier "
          "from tarmac, and street-level coverage of crossings is three crossings with no local frames.", ""]
    (REPORTS / "crossing_register_widened.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
