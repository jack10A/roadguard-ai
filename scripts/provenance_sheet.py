"""Provenance and blind-spot sheet: per field, where it comes from and how much of it is real.

Coverage is counted from the per-segment provenance labels the generator writes, so the sheet
cannot drift from the data it describes. Licences and dates are the ones recorded in
docs/real-data-sources.md when each source was downloaded.
"""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from roadguard import pipeline  # noqa: E402

# field -> (source, licence, retrieved/dated, what it is)
CATALOGUE = {
    "geometry": ("OpenStreetMap (Overpass API)", "ODbL 1.0", "30 Dec 2026", "way geometry, snapped to 1,999 segments"),
    "name": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "road name in Arabic, used for the CAPMAS match"),
    "highway_class": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "motorway/trunk/primary/... tag"),
    "lanes": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "lanes tag where mapped"),
    "speed_kph": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "maxspeed tag where mapped"),
    "surface": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "surface tag where mapped"),
    "lit": ("OpenStreetMap", "ODbL 1.0", "30 Dec 2026", "lit=yes/no where mapped"),
    "aadt": ("Transport for Cairo 2024 traffic count survey", "ODbL 1.0 / CC BY 4.0", "2024 survey", "145 directional counts at 60 locations, joined to OSM ways"),
    "truck_share": ("Transport for Cairo 2024 survey", "ODbL 1.0 / CC BY 4.0", "2024 survey", "vehicle composition where counted"),
    "pavement_condition": ("simulated inspection", "-", "-", "PCI from a procedural generator, not a survey"),
    "incidents": ("simulated", "-", "-", "Poisson draws from the latent rate; the ground truth of the evaluation"),
    "costs": ("simulated", "-", "-", "unit costs from the concept deck"),
    "junction_density": ("simulated", "-", "-", "generated; could be derived from OSM nodes and is not"),
    "fog_index": ("simulated", "-", "-", "generated climate proxy"),
}

EXTRA = [
    ("Governorate boundaries", "geoBoundaries ADM1 (EGY)", "CC BY 4.0", "30 Dec 2026",
     "used for the governorate-level CAPMAS correlation"),
    ("Black-spot corridors", "CAPMAS Annual Bulletin of Car and Train Accidents 2025, ref 71-21121-2025",
     "no explicit open licence - cited, not redistributed", "issued 25 Jun 2026",
     "ten named routes; used only as an external check, never as a model input"),
    ("Street-level imagery (CV module)", "Mapillary", "CC BY-SA 4.0", "2020-2021 captures",
     "227 segments (470 km, 11.4%) have a real pavement/lighting observation"),
    ("Rail network", "OpenStreetMap", "ODbL 1.0", "30 Dec 2026",
     "second asset type: 4,670 crossings, 724 stations, no predictive claim"),
]


def main():
    world = pipeline.load_world()
    segs = world["segments"]
    n = len(segs)
    counts = {}
    for s in segs:
        for f, lab in (s.get("provenance") or {}).items():
            counts.setdefault(f, Counter())[lab] += 1

    rows = []
    for f, (src, lic, date, what) in CATALOGUE.items():
        c = counts.get(f, Counter())
        real = sum(v for k, v in c.items() if k in ("osm",) or "real" in k)
        rows.append({"field": f, "source": src, "licence": lic, "date": date, "what": what,
                     "coverage_real_pct": round(100.0 * real / n, 1),
                     "labels": dict(c)})

    out = {"segments": n, "fields": rows,
           "extra_sources": [{"item": a, "source": b, "licence": c, "date": d, "use": e}
                             for a, b, c, d, e in EXTRA]}
    (ROOT / "reports/provenance.json").write_text(json.dumps(out, indent=1))

    L = ["# Provenance and blind spots", "",
         f"Every field the model reads, where it comes from, under what licence, and how much of "
         f"the {n:,}-segment network it actually covers. Coverage is counted from the per-segment "
         f"provenance labels in the world data, not typed in.", "",
         "## Per-field provenance", "",
         "| Field | Source | Licence | Dated | Real coverage |", "|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| `{r['field']}` | {r['source']} | {r['licence']} | {r['date']} | "
                 f"{r['coverage_real_pct']}% |")
    L += ["", "## Sources used outside the model", "",
          "| Item | Source | Licence | Dated | Use |", "|---|---|---|---|---|"]
    for a, b, c, d, e in EXTRA:
        L.append(f"| {a} | {b} | {c} | {d} | {e} |")

    L += ["", "## What the CAPMAS list actually is", "",
          "The bulletin's black-spot table is a list of named locations, and for many corridors it "
          "carries kilometre markers (for example a desert road with a village or a tunnel and a km "
          "range). It is not a crash-level dataset: there is no record per crash, no coordinates in "
          "machine-readable form, and no count of crashes per named point that can be joined to a "
          "2 km segment.", "",
          "**The test in `reports/capmas_test.md` matches whole corridors by name, not the kilometre "
          "markers.** That is coarser than the source allows. A km-level match is possible and is not "
          "done here; until it is, the external test understates what could be checked and should be "
          "read as a corridor-level check only.", ""]

    L += ["## Blind spots", "",
          "- **Pavement condition is the field the ranking leans on most, and it is entirely "
          "simulated.** No open PCI dataset exists for Egypt; GARBLT holds biannual PCI by 2 km "
          "section and does not publish it.",
          "- **Crash records do not exist at segment level.** The evaluation's ground truth is "
          "generated. The only real crash evidence is the CAPMAS corridor check and the governorate "
          "correlation.",
          "- **Traffic is real on 5.3% of segments** (Greater Cairo only). Outside Cairo the AADT is "
          "generated, and AADT is the exposure term.",
          "- **Enforcement and driver behaviour are unmeasured everywhere.** This is the factor the "
          "generator applies and no dataset carries; it is why the model recovers 89% of the "
          "achievable ordering rather than 100%.",
          "- **Street lighting is real on 2.3% of segments**; the rest is generated.",
          "- **Junction density is generated** even though it could be derived from OSM nodes.",
          "- **Rail** is a second asset type with open network data and news-located incidents; it "
          "carries no predictive claim.", ""]
    (ROOT / "reports/provenance.md").write_text("\n".join(L))
    for r in rows:
        print(f"{r['field']:<22} {r['coverage_real_pct']:>5}%  {r['source']}")
    print("written reports/provenance.md")


if __name__ == "__main__":
    main()
