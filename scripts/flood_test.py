"""The pre-registered flood register test. See reports/flood_prespec.md (committed first)."""
from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "data" / "flood_assets.json"
INCIDENTS = ROOT / "data" / "flood_incidents.json"
PERMS = 10000
BOOT = 2000
SEED = 20261230


def main():
    rng = np.random.default_rng(SEED)
    assets = json.loads(ASSETS.read_text())["assets"]
    inc = json.loads(INCIDENTS.read_text())["incidents"]
    wet_only = bool(__import__("os").environ.get("WET_ONLY"))
    sel = [x for x in inc if (x.get("wet", True) if wet_only else True)]
    pos_ids = {a for x in sel for a in x["matched_asset_ids"]}
    events_per_asset = {}
    for x in inc:
        for a in x["matched_asset_ids"]:
            events_per_asset[a] = events_per_asset.get(a, 0) + 1

    def field(a, k):
        v = a.get(k)
        return float(v) if v is not None else None

    # z-scores within city, medians for missing drain distance
    z = {}
    for city in ("cairo", "alexandria"):
        rows = [a for a in assets if a["city"] == city]
        med_drain = float(np.median([field(a, "drain_distance_m") for a in rows
                                     if field(a, "drain_distance_m") is not None]))
        cols = {
            "depression_m": [field(a, "depression_m") for a in rows],
            "drain_distance_m": [field(a, "drain_distance_m") if field(a, "drain_distance_m") is not None
                                 else med_drain for a in rows],
            "urban_landuse_share": [field(a, "urban_landuse_share") for a in rows],
            "pop": [math.log1p(field(a, "population_1km") or 0.0) for a in rows],
            "slope_pct": [field(a, "slope_pct") for a in rows],
        }
        zc = {}
        for k, v in cols.items():
            arr = np.array(v, float)
            sd = arr.std() or 1.0
            zc[k] = (arr - arr.mean()) / sd
        for i, a in enumerate(rows):
            z[a["asset_id"]] = (zc["depression_m"][i] - zc["drain_distance_m"][i]
                                + zc["urban_landuse_share"][i] + zc["pop"][i] - zc["slope_pct"][i])

    ids = [a["asset_id"] for a in assets]
    score = np.array([z[i] for i in ids])
    label = np.array([1 if i in pos_ids else 0 for i in ids])
    order = np.argsort(-score)

    def prec_at(order_idx, lab, k):
        return float(lab[order_idx[:k]].sum() / k)

    out = {"units": len(ids), "positives": int(label.sum()),
           "positive_rate": round(float(label.mean()), 4),
           "events": len(sel), "street_resolved_events": sum(1 for x in sel if x["precision"] == "street"),
           "wet_only": wet_only,
           "precision": {}}
    for k in (25, 50, 100):
        obs = prec_at(order, label, k)
        null = np.array([prec_at(rng.permutation(len(ids)), label, k) for _ in range(PERMS)])
        out["precision"][f"@{k}"] = {
            "observed": round(obs, 4),
            "null_median": round(float(np.median(null)), 4),
            "null_p95": round(float(np.percentile(null, 95)), 4),
            "p_value": round(float((null >= obs).mean()), 4),
            "lift_over_rate": round(obs / float(label.mean()), 2),
            "k": k}

    # AUC (Mann-Whitney) with bootstrap over units
    def auc(lab, sc):
        pos, neg = sc[lab == 1], sc[lab == 0]
        if len(pos) == 0 or len(neg) == 0:
            return float("nan")
        return float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean())

    a_obs = auc(label, score)
    boots = []
    n = len(ids)
    for _ in range(BOOT):
        idx = rng.integers(0, n, n)
        if label[idx].sum() in (0, n):
            continue
        boots.append(auc(label[idx], score[idx]))
    boots.sort()
    out["auc"] = {"observed": round(a_obs, 4),
                  "ci95": [round(boots[int(0.025 * len(boots))], 4),
                           round(boots[int(0.975 * len(boots)) - 1], 4)]}

    # mean percentile rank of positives, and per-city primary
    ranks = np.empty(n, int)
    ranks[order] = np.arange(1, n + 1)
    pct = 1.0 - (ranks - 1) / (n - 1)
    out["mean_percentile_rank_positives"] = round(float(pct[label == 1].mean()), 4)
    out["mean_percentile_rank_all"] = round(float(pct.mean()), 4)

    city_of = {a["asset_id"]: a["city"] for a in assets}
    for city in ("cairo", "alexandria"):
        m = np.array([city_of[i] == city for i in ids])
        sub_lab = label[m]; sub_score = score[m]
        o = np.argsort(-sub_score)
        out.setdefault("by_city", {})[city] = {
            "units": int(m.sum()), "positives": int(sub_lab.sum()),
            "precision@25": round(prec_at(o, sub_lab, 25), 4),
            "null_p95@25": round(float(np.percentile(
                [prec_at(rng.permutation(int(m.sum())), sub_lab, 25) for _ in range(2000)], 95)), 4),
            "auc": round(auc(sub_lab, sub_score), 4)}

    # Spearman between score and number of events a unit is matched to
    ev = np.array([events_per_asset.get(i, 0) for i in ids], float)
    ra = np.argsort(np.argsort(score)).astype(float)
    rb = np.argsort(np.argsort(ev)).astype(float)
    out["spearman_score_vs_event_count"] = round(float(np.corrcoef(ra, rb)[0, 1]), 4)

    p25 = out["precision"]["@25"]
    ok = (p25["p_value"] < 0.05) and (out["auc"]["ci95"][0] > 0.5)
    out["verdict"] = ("score ranks reported flood streets above chance" if ok
                      else "test did not show the score working at this label quality")
    out["success_rule"] = "p@25 above permutation p95 and AUC CI lower bound > 0.5"
    name = "flood_test_v2.json" if wet_only else "flood_test.json"
    (ROOT / "reports" / name).write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
