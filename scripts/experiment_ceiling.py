"""Model against the achievable ceiling, across a range of hidden heterogeneity.

The generator multiplies the incident rate by two unmeasured components: a small
per-segment effect and an enforcement/behaviour factor with standard deviation
C.UNMEASURED_SD. Because the generator is known, the ceiling is computable: rank by the
rate with both hidden terms at their mean - the best any model using the observed
attributes can do. The model is scored against that ceiling, not against 1.0.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import config as C, pipeline, sim  # noqa: E402
from run_eval import rank_of, precision_at_k, ndcg_at_k, spearman  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
SD_GRID = [0.10, 0.25, 0.40, 0.55]


def metrics(score, lam):
    order = rank_of(score)
    truth = rank_of(lam)
    return {"p@10": round(precision_at_k(order, truth, 10), 4),
            "p@25": round(precision_at_k(order, truth, 25), 4),
            "p@50": round(precision_at_k(order, truth, 50), 4),
            "ndcg@25": round(ndcg_at_k(order, lam, 25), 4),
            "spearman": round(spearman(np.asarray(score, float), lam), 4)}


def run(seed, sd):
    C.UNMEASURED_SD = sd
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    obs = np.array([world["future"][s]["expected_observable"] for s in sid])
    score = np.array([r["raw"]["outcome_count"] for r in rows], float)
    return {"seed": seed, "sd": sd, "segments": len(rows),
            "deployed": metrics(score, lam), "ceiling": metrics(obs, lam),
            "chance": metrics(np.arange(len(rows), dtype=float), lam)}


if __name__ == "__main__":
    runs = []
    for sd in SD_GRID:
        for s in SEEDS:
            r = run(s, sd)
            runs.append(r)
            print(f"sd {sd} seed {s}: deployed p@25 {r['deployed']['p@25']} "
                  f"ceiling p@25 {r['ceiling']['p@25']} ndcg {r['deployed']['ndcg@25']}/{r['ceiling']['ndcg@25']}",
                  flush=True)
    summary = []
    for sd in SD_GRID:
        sub = [r for r in runs if r["sd"] == sd]
        m = {k: round(float(np.mean([r["deployed"][k] for r in sub])), 4) for k in sub[0]["deployed"]}
        c = {k: round(float(np.mean([r["ceiling"][k] for r in sub])), 4) for k in sub[0]["ceiling"]}
        ch = {k: round(float(np.mean([r["chance"][k] for r in sub])), 4) for k in sub[0]["chance"]}
        share = {k: (round(m[k] / c[k], 3) if c[k] else None) for k in ("p@10", "p@25", "ndcg@25", "spearman")}
        summary.append({"sd": sd, "deployed": m, "ceiling": c, "chance": ch, "share": share})
        print("SD", sd, "deployed", m, "ceiling", c, "chance p@25", ch["p@25"], "share", share)
    (ROOT / "reports/ceiling_experiment.json").write_text(json.dumps({"runs": runs, "summary": summary}, indent=1))
