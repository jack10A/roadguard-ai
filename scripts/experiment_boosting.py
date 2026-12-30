"""Gradient boosting on the same panel: does a non-linear model beat the GLM?

The deployed model is a linear Poisson GLM. This fits the hand-rolled
Poisson-loss booster in `roadguard/boosting.py` on the identical panel (same
features, same lag, same treated-month exclusion) and scores it the same way
against the hidden future window.

Result (kept in the report): it does not. Depth-2 trees on binned features lose
to the linear model, which is one of the four modelling attempts that failed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import boosting, features, models, pipeline, sim  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
KS = [10, 25, 50]


def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def ndcg_at_k(order, truth, k):
    gains = np.asarray(truth, float)[order[:k]]
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    ideal = np.sort(np.asarray(truth, float))[::-1][:k]
    return float((gains * disc).sum() / float((ideal * disc).sum()))


def run(seeds=SEEDS, n_rounds=200, lr=0.05):
    out = {"seeds": seeds, "n_rounds": n_rounds, "lr": lr, "per_seed": []}
    for seed in seeds:
        world = sim.build_world(seed)
        X, y, off, meta, _anchors = models.build_panel(world)
        treated = pipeline._treated_keys(world)
        keep = np.array([(m["segment_id"], m["outcome_month"]) not in treated and
                         (m["segment_id"], m["feature_month"]) not in treated for m in meta])
        base = float(np.log(max(y[keep].sum(), 1e-6) / max(np.exp(off[keep]).sum(), 1e-9)))
        model = boosting.fit(X[keep], y[keep], off[keep], n_rounds=n_rounds, lr=lr, depth=2, l2=1.0)

        feat = features.build_features(world)
        rows = feat["segments"]
        Xr = np.array([r["model_vector"] for r in rows], float)
        expo = np.array([r["exposure_veh_km"] for r in rows], float)
        rate = boosting.predict(model, Xr, np.log(np.maximum(expo / 1e8, 1e-12)), base)
        score = rate * expo

        sid = [r["segment_id"] for r in rows]
        truth = np.array([world["future"][s]["expected_incidents"] for s in sid])
        to = np.argsort(-truth)
        order = np.argsort(-score)
        row = {"seed": seed,
               "precision": {k: round(precision_at_k(order, to, k), 4) for k in KS},
               "ndcg@25": round(ndcg_at_k(order, truth, 25), 4)}
        out["per_seed"].append(row)
        print(f"seed {seed}: " + " ".join(f"p@{k}={row['precision'][k]:.3f}" for k in KS)
              + f" ndcg={row['ndcg@25']:.3f}", flush=True)

    out["mean"] = {f"precision@{k}": round(float(np.mean([r["precision"][k] for r in out["per_seed"]])), 4)
                   for k in KS}
    out["mean"]["ndcg@25"] = round(float(np.mean([r["ndcg@25"] for r in out["per_seed"]])), 4)
    (ROOT / "reports" / "boosting_experiment.json").write_text(json.dumps(out, indent=1))
    print(out["mean"])
    return out


if __name__ == "__main__":
    run()
