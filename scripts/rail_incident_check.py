"""Do real rail incidents land on the segments the rail model ranks highest?

A location sanity check, not a calibration. The incident set (data/rail_incidents.json)
is the subset of Egyptian train accidents that reached the news over 2016-2026: 20 events
against the 170-220 a year that CAPMAS records, biased towards fatal and multi-casualty
crashes. Each incident is placed at the station named in the report (or the nearest named
station), mapped to a network segment, and checked against the model's ranking.
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import rail  # noqa: E402

SEED = 20261230
REPORTS = ROOT / "reports"
K = [10, 25, 50, 100]


def norm(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[أإآ]", "ا", s).replace("ى", "ي").replace("ة", "ه").replace("ـ", "")
    s = re.sub(r"[\u064B-\u0652]", "", s)
    s = re.sub(r"[^0-9a-z\u0600-\u06FF]+", "", s)
    return s


def haversine(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(d))


def stations():
    pts = json.loads((ROOT / "data/osm_rail_points.json").read_text())["elements"]
    out = []
    for e in pts:
        t = e.get("tags", {})
        if t.get("railway") not in ("station", "halt", "stop"):
            continue
        names = [t.get("name"), t.get("name:en"), t.get("name:ar")]
        out.append({"names": [n for n in names if n], "lat": e["lat"], "lon": e["lon"]})
    return out


def main():
    inc = json.loads((ROOT / "data/rail_incidents.json").read_text())["incidents"]
    segs = {s["segment_id"]: s for s in
            json.loads((ROOT / "data/rail_network.json").read_text())["segments"]}
    world = rail.build_world(SEED)
    model = rail.fit(world)
    rows = rail.score(world, model)
    ranked = sorted(rows, key=lambda r: -r["score"])
    rank_of = {r["segment_id"]: i + 1 for i, r in enumerate(ranked)}
    total_km = sum(r["length_km"] for r in rows)

    st = stations()

    def tokens(name):
        return {norm(t) for t in re.split(r"[^0-9A-Za-z\u0600-\u06FF]+", name or "") if len(t) > 2}

    st_tok = [(norm(n), s) for s in st for n in s["names"]]
    placed, unplaced = [], []
    for it in inc:
        keys = [norm(it["place_ar"]), norm(it["place_en"])]
        hit = None
        for k in keys:
            if not k:
                continue
            cands = sorted(((len(sn), s) for sn, s in st_tok if len(k) >= 5 and k in sn))
            if cands:
                hit = cands[0][1]
                break
        if not hit:
            unplaced.append(it)
            continue
        best, bd = None, 1e9
        for sid, s in segs.items():
            d = haversine((hit["lat"], hit["lon"]), (s["lat"], s["lon"]))
            if d < bd:
                best, bd = sid, d
        placed.append({**it, "station": hit["names"][0], "station_lat": hit["lat"],
                       "station_lon": hit["lon"], "segment_id": best,
                       "distance_km": round(bd, 2), "rank": rank_of.get(best)})

    distinct = {p["segment_id"] for p in placed}
    out = {"seed": SEED, "distinct_segments": len(distinct), "incidents": len(inc), "placed": len(placed), "unplaced": len(unplaced),
           "hit_rates": {}}
    for k in K:
        top = set(r["segment_id"] for r in ranked[:k])
        km = sum(segs[s]["length_km"] for s in top)
        hits = sum(1 for p in placed if p["segment_id"] in top)
        dhits = sum(1 for d in distinct if d in top)
        out["hit_rates"][f"top{k}"] = {
            "hits": hits, "distinct_hits": dhits, "share_of_incidents": round(hits / len(placed), 3) if placed else None,
            "network_share_km": round(km / total_km, 4),
            "lift": round((hits / len(placed)) / (km / total_km), 2) if placed and km else None}
    out["placed_incidents"] = placed
    out["unplaced_incidents"] = [{"date": i["date"], "place": i["place_en"]} for i in unplaced]
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "rail_incident_check.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))

    L = ["# Real rail incidents against the rail ranking", "",
         f"Seed {SEED}. {len(inc)} incidents compiled from news and the Wikipedia lists for "
         f"2016-2026; {len(placed)} placed at a named station, {len(unplaced)} could not be placed.",
         "", "| Top-k segments | Incidents inside | Share of incidents | Share of network km | Lift |",
         "|---|---|---|---|---|"]
    for k in K:
        h = out["hit_rates"][f"top{k}"]
        L.append(f"| top {k} | {h['hits']}/{len(placed)} ({h['distinct_hits']}/{len(distinct)} distinct) | {h['share_of_incidents']:.0%} | "
                 f"{h['network_share_km']:.1%} | {h['lift']:.1f}x |")
    L += ["", "## How to read it", "",
          "- The incident set is the news-visible subset of 170-220 accidents a year: fatal and "
          "multi-casualty events are over-represented, minor ones almost never appear. A hit rate "
          "here is a sanity check on location, not evidence of calibration.",
          "- Each incident is placed at the station named in the report, so placement is accurate "
          "to a station, not to a km post; several reports name only a district.",
          "- The rail model has no demonstrated regional validity (see reports/rail_calibration.md), "
          "so a poor hit rate here is consistent with what the CAPMAS test already showed.", ""]
    if unplaced:
        L.append("Not placed: " + ", ".join(f"{u['place_en']} ({u['date']})" for u in unplaced))
    (REPORTS / "rail_incident_check.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    print("\nPLACED:")
    for p in placed:
        print(f"  {p['date']} {p['place_en']:18s} -> {str(p['station'])[:22]:22s} seg {p['segment_id']} "
              f"rank {p['rank']:5d} dist {p['distance_km']} km")


if __name__ == "__main__":
    main()
