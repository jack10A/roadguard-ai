"""Score our ranking against CAPMAS 2025 external crash data.

CAPMAS Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025,
issued 25 June 2026). Only aggregates are used here and nothing from the
bulletin is redistributed: the numbers below are typed in from the published
tables and cited, not shipped as a dataset.

Two checks:
  1. Governorate level - our mean segment risk against CAPMAS road deaths per
     100k population and per 100 km of our network in that governorate.
  2. Black-spot corridors - the roads CAPMAS names as most dangerous, against
     where our ranking puts its top segments.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Table 15, road accident deaths by governorate, 2025 (CAPMAS, cited not redistributed)
DEATHS_2025 = {
    "Cairo": 779, "Alexandria": 365, "Port Said": 46, "Suez": 35, "Ismailia": 271,
    "Damietta": 249, "Dakahlia": 421, "Sharqia": 294, "Qalyubia": 238,
    "Kafr el-Sheikh": 54, "Gharbia": 297, "Monufia": 232, "Beheira": 713, "Giza": 325,
    "Beni Suef": 131, "Faiyum": 112, "Minya": 323, "Asyut": 112, "Sohag": 117,
    "Qena": 66, "Aswan": 157, "Luxor": 21, "Matrouh": 222, "New Valley": 71,
    "Red Sea": 88, "North Sinai": 27, "South Sinai": 63,
}
# Table 25, mid-year population 2025 (CAPMAS)
POP_2025 = {
    "Cairo": 10427030, "Alexandria": 5634723, "Port Said": 799949, "Suez": 808204,
    "Damietta": 1645864, "Dakahlia": 7180931, "Sharqia": 8101175, "Qalyubia": 6267715,
    "Kafr el-Sheikh": 3802762, "Gharbia": 5541092, "Monufia": 4847520, "Beheira": 7058007,
    "Ismailia": 1491299, "Giza": 9754127, "Beni Suef": 3710369, "Faiyum": 4207869,
    "Minya": 6563077, "Asyut": 5249756, "Sohag": 5937939, "Qena": 3764791, "Aswan": 1704974,
    "Luxor": 1445111, "Matrouh": 4448547, "New Valley": 265347, "Red Sea": 404652,
    "North Sinai": 494000, "South Sinai": 112000,
}

SHAPE_TO_CAPMAS = {
    "Cairo Governorate": "Cairo", "Alexandria Governorate": "Alexandria",
    "Port Said Governorate": "Port Said", "Suez Governorate": "Suez",
    "Ismailia Governorate": "Ismailia", "Damietta Governorate": "Damietta",
    "Dakahlia Governorate": "Dakahlia", "Al Sharqia Governorate": "Sharqia",
    "Qalyubia Governorate": "Qalyubia", "Kafr el-Sheikh Governorate": "Kafr el-Sheikh",
    "Gharbiyya Governorate": "Gharbia", "Monufia Governorate": "Monufia",
    "Beheira Governorate": "Beheira", "Giza Governorate": "Giza",
    "Beni Suef Governorate": "Beni Suef", "Faiyum Governorate": "Faiyum",
    "Minya Governate": "Minya", "Asyut Governorate": "Asyut", "Sohag Governorate": "Sohag",
    "Qena Governorate": "Qena", "Aswan Governorate": "Aswan", "Luxor Governate": "Luxor",
    "Matrouh Governorate": "Matrouh", "New Valley Governorate": "New Valley",
    "Red Sea Governorate": "Red Sea", "North Sinai Governorate": "North Sinai",
    "South Sinai Governorate": "South Sinai",
}


def _polys(path):
    gj = json.loads(Path(path).read_text())
    out = []
    for f in gj["features"]:
        g = f["geometry"]
        name = SHAPE_TO_CAPMAS.get(f["properties"].get("shapeName"), f["properties"].get("shapeName"))
        rings = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out.append((name, [r[0] for r in rings]))
    return out


def _inside(lon, lat, rings):
    cnt = 0
    for ring in rings:
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i][0], ring[i][1]
            xj, yj = ring[j][0], ring[j][1]
            if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
                cnt += 1
            j = i
    return cnt % 2 == 1


def governorate_of(lon, lat, polys):
    for name, rings in polys:
        if _inside(lon, lat, rings):
            return name
    return None


def spearman(a, b):
    def rank(x):
        order = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and x[order[j + 1]] == x[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r
    ra, rb = rank(a), rank(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 3) if den else None


# Corridors CAPMAS names in Table 26 ("most dangerous points on the roads"),
# transcribed by hand from the bulletin and matched to our corridor names by
# city pair. Only rows that could be read without ambiguity are listed; the
# bulletin has ~40 rows.
BLACKSPOT_CORRIDORS = {
    "Cairo-Suez desert": (["القاهرة", "السويس"], ["الصحرا"]),
    "Cairo-Ismailia-Port Said desert": (["القاهرة", "الاسماعيليه"], ["الصحرا"]),
    "Cairo-Alexandria agricultural": (["القاهرة", "الاسكندرية"], ["الزراع"]),
    "Cairo-Alexandria desert": (["القاهرة", "الاسكندرية"], ["الصحرا"]),
    "Cairo-Ismailia agricultural": (["القاهرة", "الاسماعيليه"], ["الزراع"]),
    "Cairo-Fayoum desert": (["القاهرة", "الفيوم"], ["الصحرا"]),
    "Cairo ring road": (["الدائري"], []),
    "Tanta-Kafr El-Sheikh": (["طنطا", "كفر الشيخ"], []),
    "Fayoum-Beni Suef agricultural": (["الفيوم", "بنى سويف"], ["الزراع"]),
    "Asyut-Aswan agricultural": (["اسيوط", "اسوان"], ["الزراع"]),
}


def _norm(t):
    return (str(t or "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
            .replace("ى", "ي").replace("ة", "ه").replace("ـ", ""))


def match_blackspot(name):
    n = _norm(name)
    hits = []
    for label, (cities, kinds) in BLACKSPOT_CORRIDORS.items():
        if all(_norm(c) in n for c in cities) and (not kinds or any(_norm(k) in n for k in kinds)):
            hits.append(label)
    return hits


def main():
    import sys
    sys.path.insert(0, str(ROOT))
    from roadguard import pipeline
    world = pipeline.load_world()
    scored = pipeline.score_all(world)
    seg_rows = scored["rows"]
    segs = world["segments"]
    risk = {r["segment_id"]: r.get("score", 0.0) for r in seg_rows}
    polys = _polys(ROOT / "data" / "egy_adm1.geojson")

    per = {}
    for s in segs:
        g = governorate_of(s["lon"], s["lat"], polys)
        if not g:
            continue
        d = per.setdefault(g, {"n": 0, "km": 0.0, "risk": [], "ids": []})
        d["n"] += 1
        d["km"] += s["length_km"]
        d["ids"].append(s["segment_id"])
        d["risk"].append(risk.get(s["segment_id"], 0.0))

    rows = []
    for g, d in per.items():
        deaths = DEATHS_2025.get(g)
        pop = POP_2025.get(g)
        if deaths is None:
            continue
        rows.append({
            "governorate": g, "segments": d["n"], "km": round(d["km"], 1),
            "our_mean_risk": round(sum(d["risk"]) / len(d["risk"]), 4) if d["risk"] else None,
            "capmas_deaths_2025": deaths,
            "deaths_per_100k": round(100000 * deaths / pop, 1) if pop else None,
            "deaths_per_100km_network": round(100 * deaths / d["km"], 1) if d["km"] else None,
        })
    rows.sort(key=lambda r: -r["capmas_deaths_2025"])
    out = {"source": "CAPMAS Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025, issued 25 Jun 2026); figures cited, not redistributed",
           "governorates": rows}
    valid = [r for r in rows if r["our_mean_risk"] is not None]
    out["spearman_mean_risk_vs_deaths_per_100k"] = spearman(
        [r["our_mean_risk"] for r in valid], [r["deaths_per_100k"] for r in valid])
    out["spearman_mean_risk_vs_deaths_per_100km"] = spearman(
        [r["our_mean_risk"] for r in valid], [r["deaths_per_100km_network"] for r in valid])
    (ROOT / "reports" / "capmas_check.json").write_text(json.dumps(out, indent=1))
    for r in rows:
        print(f"{r['governorate']:<16} segs {r['segments']:>4} km {r['km']:>6} risk {r['our_mean_risk']} deaths {r['capmas_deaths_2025']:>4} per100k {r['deaths_per_100k']:>5} per100km {r['deaths_per_100km_network']:>6}")
    print("spearman risk vs deaths/100k:", out["spearman_mean_risk_vs_deaths_per_100k"])
    print("spearman risk vs deaths/100km:", out["spearman_mean_risk_vs_deaths_per_100km"])

    # ---- black-spot corridor enrichment ----
    total_km = sum(s["length_km"] for s in segs)
    on_bs = [r for r in seg_rows if match_blackspot(r.get("name"))]
    bs_km = sum(r["length_km"] for r in on_bs)
    matched = {}
    for r in on_bs:
        for h in match_blackspot(r.get("name")):
            matched[h] = matched.get(h, 0) + 1
    ranked = sorted(seg_rows, key=lambda r: -r.get("score", 0))
    enrich = {}
    for k, n in (("top25", 25), ("top50", 50), ("top100", 100)):
        sel = ranked[:n]
        share = sum(1 for r in sel if match_blackspot(r.get("name"))) / len(sel)
        base = bs_km / total_km
        enrich[k] = {"share_on_blackspot_corridors": round(share, 3),
                     "share_of_network_by_length": round(base, 3),
                     "lift": round(share / base, 2) if base else None}
    mean_bs = sum(r.get("score", 0) for r in on_bs) / max(1, len(on_bs))
    mean_all = sum(r.get("score", 0) for r in seg_rows) / max(1, len(seg_rows))
    out["blackspot"] = {"corridors_matched": matched, "segments": len(on_bs),
                        "km": round(bs_km), "share_of_network": round(bs_km / total_km, 3),
                        "mean_risk_on_blackspots": round(mean_bs, 1),
                        "mean_risk_network": round(mean_all, 1), "enrichment": enrich}
    (ROOT / "reports" / "capmas_check.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out["blackspot"], indent=1))


if __name__ == "__main__":
    main()
