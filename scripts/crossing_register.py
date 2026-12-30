"""Crossing-level risk register: which at-grade crossings are busy and unprotected.

Unit of analysis is the crossing, not the segment. Each at-grade crossing carries the
road class and traffic proxy at that point, population within 1 km, distance to the
nearest station, ENR region and the rail line it sits on. Protection is a separate,
imagery-derived field and is left unknown where the imagery does not show it.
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
from rail_exposure_index import build_index  # noqa: E402
from rail_geocode_precision import crossing_points, km  # noqa: E402

REPORTS = ROOT / "reports"
ROAD_CLASS_WEIGHT = {"motorway": 1.0, "trunk": 0.9, "primary": 0.75, "secondary": 0.5,
                     "tertiary": 0.3, "residential": 0.12, "unclassified": 0.15}


def main():
    net = json.loads((ROOT / "data/rail_network.json").read_text())["segments"]
    roads = json.loads((ROOT / "data/world.json").read_text())["segments"]
    built = build_index()
    pop, region = built["pop"], built["region"]

    cpts = crossing_points(net, roads)
    rail_by_seg = {s["segment_id"]: s for s in net}

    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    stations = [(e["lat"], e["lon"]) for e in pts
                if e.get("tags", {}).get("railway") in ("station", "halt", "stop")]

    # road segment nearest each crossing gives class and traffic
    rows = []
    for lat, lon, seg, road_id, road_class, road_aadt in cpts:
        aadt = road_aadt or 0
        klass = road_class or "unknown"
        traffic = aadt / 10000.0 if aadt > 0 else ROAD_CLASS_WEIGHT.get(klass, 0.15)
        near_st = min((km((lat, lon), s) for s in stations), default=None)
        rows.append({
            "crossing_id": f"X-{len(rows)+1:04d}",
            "latitude": round(lat, 6), "longitude": round(lon, 6),
            "segment_id": seg, "road_segment_id": road_id, "enr_region": region.get(seg, ""),
            "road_class": klass,
            "road_aadt_if_counted": int(aadt) if aadt else "",
            "traffic_proxy": round(traffic, 3),
            "population_within_1km": round(pop.get(seg, 0.0)),
            "distance_to_nearest_station_km": round(near_st, 2) if near_st is not None else "",
            "protection": "unknown",
            "exposure_score": round(traffic * (pop.get(seg, 0.0) / 1000.0), 4),
        })
    rows.sort(key=lambda r: -r["exposure_score"])
    for i, r in enumerate(rows, 1):
        r["exposure_rank"] = i

    with (ROOT / "data/crossing_register.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    (REPORTS / "crossing_register.json").write_text(json.dumps(rows[:400], indent=1))
    print("crossings", len(rows), "top score", rows[0]["exposure_score"])
    print(rows[0])


if __name__ == "__main__":
    main()
