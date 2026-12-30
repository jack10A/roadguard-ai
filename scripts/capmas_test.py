"""The pre-specified CAPMAS external test. See reports/capmas_prespec.md.

Implements exactly the protocol written and committed before this script ran:
name-matched corridors, length-weighted base share, hypergeometric one-sided null,
bootstrap interval on the lift, primary endpoint k=25, secondary k=50/100 and the
governorate correlations.
"""
from __future__ import annotations
import json, math, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))

from capmas_check import (BLACKSPOT_CORRIDORS, DEATHS_2025, POP_2025, _polys,  # noqa: E402
                          governorate_of, match_blackspot, spearman)
from roadguard import pipeline  # noqa: E402

BOOT = 2000
rng = random.Random(20261230)


def hyper_upper(N, K, n, x):
    """P(X >= x) for X ~ Hypergeometric(N, K, n)."""
    total = math.comb(N, n)
    return sum(math.comb(K, i) * math.comb(N - K, n - i) for i in range(x, min(K, n) + 1)) / total


def hyper_p95(N, K, n):
    for x in range(0, min(K, n) + 1):
        if hyper_upper(N, K, n, x) <= 0.05:
            return x
    return min(K, n)


def lift_for(order, hit, km, k):
    sel = order[:k]
    share = sum(1 for i in sel if hit[i]) / k
    base = sum(km[i] for i in range(len(km)) if hit[i]) / sum(km)
    return share, base, (share / base if base else None)


def main():
    world = pipeline.load_world()
    scored = pipeline.score_all(world)
    rows = scored["rows"]
    n = len(rows)
    hit = [bool(match_blackspot(r.get("name"))) for r in rows]
    km = [float(r["length_km"]) for r in rows]
    score = [float(r.get("score", 0.0)) for r in rows]
    order = sorted(range(n), key=lambda i: -score[i])

    out = {"source": "CAPMAS Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025, issued 25 Jun 2026); cited, not redistributed",
           "prespec": "reports/capmas_prespec.md (committed before this run)",
           "segments": n, "hit_segments": sum(hit),
           "corridors_matched": {}, "endpoints": {}}
    for r, h in zip(rows, hit):
        if h:
            for lab in match_blackspot(r.get("name")):
                out["corridors_matched"][lab] = out["corridors_matched"].get(lab, 0) + 1

    K = sum(hit)
    for k in (25, 50, 100):
        share, base, lift = lift_for(order, hit, km, k)
        obs = sum(1 for i in order[:k] if hit[i])
        p = hyper_upper(n, K, k, obs)
        p95 = hyper_p95(n, K, k)
        boots = []
        for _ in range(BOOT):
            idx = [rng.randrange(n) for _ in range(n)]
            o = sorted(idx, key=lambda i: -score[i])
            _, b, l = lift_for(o, hit, km, k)
            if l:
                boots.append(l)
        boots.sort()
        out["endpoints"][f"k{k}"] = {
            "hits_in_top_k": obs, "share_on_corridors": round(share, 4),
            "base_share_by_length": round(base, 4), "lift": round(lift, 3),
            "lift_ci95": [round(boots[int(0.025 * len(boots))], 3),
                          round(boots[int(0.975 * len(boots)) - 1], 3)],
            "hyper_p_value": round(p, 6), "hyper_p95_count": p95,
            "significant": bool(obs > p95), "primary": k == 25}

    e = out["endpoints"]["k25"]
    if e["significant"] and e["lift"] >= 1.5:
        verdict = "enrichment established at the pre-specified threshold"
    elif e["significant"]:
        verdict = "significantly above the null but below the 1.5 threshold: suggestive, not established"
    else:
        verdict = "falsified: not above the null's 95th percentile"
    out["verdict"] = verdict

    # ---- secondary: governorate correlations ----
    risk = {r["segment_id"]: float(r.get("score", 0.0)) for r in rows}
    polys = _polys(ROOT / "data" / "egy_adm1.geojson")
    per = {}
    for s in world["segments"]:
        g = governorate_of(s["lon"], s["lat"], polys)
        if not g:
            continue
        d = per.setdefault(g, {"km": 0.0, "risk": []})
        d["km"] += s["length_km"]
        d["risk"].append(risk.get(s["segment_id"], 0.0))
    gov = []
    for g, d in per.items():
        if g not in DEATHS_2025 or not d["km"]:
            continue
        gov.append({"governorate": g, "segments": len(d["risk"]), "km": round(d["km"], 1),
                    "our_mean_risk": round(sum(d["risk"]) / len(d["risk"]), 4),
                    "deaths": DEATHS_2025[g],
                    "deaths_per_100k": round(100000 * DEATHS_2025[g] / POP_2025[g], 2),
                    "deaths_per_100km": round(100 * DEATHS_2025[g] / d["km"], 2)})
    gov.sort(key=lambda r: -r["deaths"])

    def boot_spearman(vals_a, vals_b):
        m = len(vals_a); out_ = []
        for _ in range(BOOT):
            idx = [rng.randrange(m) for _ in range(m)]
            out_.append(spearman([vals_a[i] for i in idx], [vals_b[i] for i in idx]))
        out_.sort()
        return [round(out_[int(0.025 * len(out_))], 3), round(out_[int(0.975 * len(out_)) - 1], 3)]

    a = [r["our_mean_risk"] for r in gov]
    for key in ("deaths_per_100k", "deaths_per_100km"):
        b = [r[key] for r in gov]
        out.setdefault("governorates", {})[key] = {
            "spearman": round(spearman(a, b), 3), "ci95": boot_spearman(a, b), "n": len(gov)}
    out["governorate_rows"] = gov

    (ROOT / "reports/capmas_test.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("segments", "hit_segments", "verdict")}, indent=1))
    for k, v in out["endpoints"].items():
        print(k, v)
    print("governorates", json.dumps(out["governorates"]))


if __name__ == "__main__":
    main()
