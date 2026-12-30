"""Export the rail dataset as one file that opens on a phone: three sheets.

Segments: every segment with its exposure inputs, index score, rank and accident flag.
Accidents: every located accident with coordinates, what happened and its source URL.
README: where each column comes from, its licence, and whether it is real or a proxy.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from rail_exposure_index import build_index  # noqa: E402

OUT_XLSX = Path("/downloads/roadguard_rail_dataset.xlsx")


def norm(s):
    s = (s or "").lower()
    s = re.sub(r"\b(train|railway|station|el|al)\b", " ", s)
    return re.sub(r"[^a-z0-9\u0600-\u06FF]", "", s)


def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def main():
    built = build_index()
    segs = built["segments"]
    pop, traffic, region = built["pop"], built["traffic"], built["region"]
    derived = json.loads((ROOT / "data/rail_derived_crossings.json").read_text())
    classified = json.loads((ROOT / "data/rail_crossings_classified.json").read_text())
    metrics = json.loads((REPORTS_M / "rail_index_metrics.json").read_text()) if (REPORTS_M := ROOT / "reports").exists() else {}

    incidents = json.loads((ROOT / "data/rail_incidents_expanded.json").read_text())["incidents"]
    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    stations = [{"names": [t for t in (e.get("tags", {}).get("name"), e.get("tags", {}).get("name:en"),
                                       e.get("tags", {}).get("name:ar")) if t],
                 "lat": e["lat"], "lon": e["lon"]}
                for e in pts if e.get("tags", {}).get("railway") in ("station", "halt", "stop")]
    names = [(norm(n), st) for st in stations for n in st["names"] if n]

    # accidents come from the precision geocoding pass
    geo = list(csv.DictReader((ROOT / "data/rail_accidents_geocoded.csv").open()))
    rows = []
    for g in geo:
        lat = float(g["latitude"]) if g["latitude"] not in ("", "None") else None
        lon = float(g["longitude"]) if g["longitude"] not in ("", "None") else None
        rows.append({"date": g["date"], "place_en": g["place_en"], "place_ar": g["place_ar"],
                     "note": g["note"], "precision_class": g["precision_class"],
                     "latitude": lat, "longitude": lon,
                     "segment_id": g["segment_id"] or "",
                     "source": g["source"]})

    acc_by_seg = {}
    for r in rows:
        if r["segment_id"]:
            acc_by_seg.setdefault(r["segment_id"], []).append(r["date"])

    idx = {}
    for s in segs:
        sid = s["segment_id"]
        idx[sid] = (s["level_crossings"] + 1e-9) * traffic[sid] * pop[sid] / 1000.0
    order = sorted(segs, key=lambda s: -idx[s["segment_id"]])
    rank = {s["segment_id"]: i + 1 for i, s in enumerate(order)}
    idx2 = {s["segment_id"]: (classified.get(s["segment_id"], {}).get("level", 0) + 1e-9)
            * traffic[s["segment_id"]] * pop[s["segment_id"]] / 1000.0 for s in segs}
    order2 = sorted(segs, key=lambda s: -idx2[s["segment_id"]])
    rank2 = {s["segment_id"]: i + 1 for i, s in enumerate(order2)}

    seg_rows = []
    for s in segs:
        sid = s["segment_id"]
        seg_rows.append({
            "segment_id": sid,
            "enr_region": region[sid],
            "length_km": round(s["length_km"], 3),
            "crossings_osm_tagged": s["level_crossings"],
            "crossings_derived_geometry": derived.get(sid, 0),
            "crossings_derived_at_grade": classified.get(sid, {}).get("level", 0),
            "crossings_derived_grade_separated": classified.get(sid, {}).get("separated", 0),
            "population_within_1km": round(pop[sid]),
            "road_traffic_proxy": round(traffic[sid], 3),
            "index_score_tagged_crossings": round(idx[sid], 6),
            "index_rank_tagged_crossings": rank[sid],
            "index_score_at_grade_crossings": round(idx2[sid], 6),
            "index_rank_at_grade_crossings": rank2[sid],
            "real_accident_on_segment": 1 if sid in acc_by_seg else 0,
            "accident_dates": ";".join(sorted(acc_by_seg.get(sid, []))),
            "latitude": round(s["lat"], 6),
            "longitude": round(s["lon"], 6),
        })

    # CSV copies in the repo
    with (ROOT / "data/rail_segment_scores.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(seg_rows[0]))
        w.writeheader(); w.writerows(seg_rows)
    with (ROOT / "data/rail_accidents_located.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    wb = Workbook()
    ws = wb.active; ws.title = "Segments"
    ws.append(list(seg_rows[0]))
    for r in seg_rows:
        ws.append([r[k] for k in seg_rows[0]])
    for c in range(1, len(seg_rows[0]) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 18
    for cell in ws[1]:
        cell.font = Font(bold=True)
    ws.freeze_panes = "A2"

    wa = wb.create_sheet("Accidents")
    cols = ["date", "place_en", "place_ar", "note", "precision_class", "latitude", "longitude",
            "segment_id", "source"]
    wa.append(cols)
    for r in rows:
        wa.append([r.get(c) for c in cols])
    for cell in wa[1]:
        cell.font = Font(bold=True)
    wa.freeze_panes = "A2"

    wr = wb.create_sheet("README")
    readme = [
        ["RoadGuard AI - rail exposure dataset"],
        [""],
        ["What this is", "Every rail segment in the model with the inputs behind its exposure score, and every real accident we could locate with a source."],
        ["Segments", f"{len(seg_rows)} rows, one per OSM rail segment."],
        ["Accidents", f"{len(rows)} located accidents, 2014-2026."],
        [""],
        ["Column", "Where it comes from / licence / real or proxy"],
        ["segment_id", "OSM way id, from OpenStreetMap via Overpass. Real. ODbL 1.0, (c) OpenStreetMap contributors."],
        ["enr_region", "ENR operating area of the nearest matched station (egypttrains.com station pages, free to read). Real assignment, matched by name."],
        ["length_km", "Computed from OSM geometry. Real."],
        ["crossings_osm_tagged", "Count of railway=level_crossing nodes tagged on that segment in OSM. Real but incomplete coverage."],
        ["crossings_derived_geometry", "Count of places where a road segment crosses the rail alignment, derived from OSM road and rail geometry (opposite sides, within 50 m). Derived, not verified against imagery."],
        ["crossings_derived_at_grade", "Of those, the ones where neither the road nor the rail is tagged bridge or tunnel - treated as level crossings."],
        ["crossings_derived_grade_separated", "Of those, the ones where the road or rail carries a bridge or tunnel tag."],
        ["population_within_1km", "WorldPop 2020 Egypt, 1 km grid (CC BY 4.0), summed over the 1 km cells the segment passes through. Real."],
        ["road_traffic_proxy", "Max AADT of a road segment within 1 km, divided by 10,000; where no counted road is near, an OSM highway-class weight is used. PROXY, not a measurement."],
        ["index_score_tagged_crossings", "OSM tagged crossings x road_traffic_proxy x population/1000. Model output. This is the variant that scored best."],
        ["index_rank_tagged_crossings", "Rank of that score, 1 = highest of 4,128."],
        ["index_score_at_grade_crossings", "Same index using the geometry-derived at-grade crossings instead of tagged ones."],
        ["index_rank_at_grade_crossings", "Rank of that score."],
        ["real_accident_on_segment", "1 if a located accident was matched to this segment. Real."],
        ["accident_dates", "Dates of those accidents, where known to the day."],
        ["latitude / longitude", "Segment midpoint, from OSM."],
        ["Accidents: date", "Date as published; where the day is unknown the year is given."],
        ["Accidents: note", "What happened, from the report headline."],
        ["Accidents: precision_class", "exact = report names a level crossing and the point is that crossing; village = report names a village or landmark found in the OSM gazetteer, projected onto the nearest rail point; station_only = only a station name is supported; unplaced = no usable location."],
        ["Accidents: latitude / longitude", "The point the text supports, not a station by default. Exact placements sit on a crossing by construction."],
        ["Accidents: source", "URL of the report each accident came from."],
        [""],
        ["Honest limits", "Neither index locates accidents at the scale an engineer needs. With 44 placed accidents on 32 segments, the tagged-crossing index puts 8 incidents in the top decile (chance 4.4) but only 1 of the top 100 segments carries an accident; a Poisson model with exposure as an offset does better at k=100 (3 hits, 3.9x lift) and worse in the top 25-50, where nothing is found. Crossings carry almost no weight in the fitted model (coefficient -0.045) while population does (0.299). See reports/rail_index_metrics.md."],
        ["", "OSM crossing coverage is incomplete: geometry finds 4,642 crossings where 2,251 are tagged on segments."],
        ["", "Derived crossings are geometric candidates and have not each been checked against satellite imagery."],
    ]
    for row in readme:
        wr.append(row)
    wr.column_dimensions["A"].width = 34
    wr.column_dimensions["B"].width = 120
    for cell in wr["A"]:
        cell.font = Font(bold=True)

    OUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT_XLSX)
    print("wrote", OUT_XLSX, "segments", len(seg_rows), "accidents", len(rows))
    print("accident rows with a segment:", sum(1 for r in rows if r["segment_id"]))


if __name__ == "__main__":
    main()
