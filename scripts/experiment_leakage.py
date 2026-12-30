"""Leakage checks on the headline correlation.

1. Static-only: drop every incident-derived feature and re-fit. If the score collapses,
   the headline rests on incident history.
2. Permuted history: shuffle the 12-month incident counts across segments, keep everything
   else, and re-fit. If the score survives, some other channel carries the target.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import features, pipeline, sim  # noqa: E402
from run_eval import rank_of, precision_at_k, ndcg_at_k  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
STATIC = ["pci_deficit", "log_aadt", "light_deficit", "curvature", "drain_deficit", "bridge",
          "speed_norm", "truck_share", "junction_norm", "fog_index", "interurban",
          "iu_x_speed", "iu_x_truck", "iu_x_junction", "iu_x_light"]


def run(seed, mode):
    world = sim.build_world(seed)
    if mode == "permuted_history":
        rng = np.random.default_rng(seed)
        by_month = {}
        for snap in world["snapshots"]:
            by_month.setdefault(snap["ym"], []).append(snap)
        for snaps in by_month.values():
            vals = [x["inc_12m"] for x in snaps]
            rng.shuffle(vals)
            for x, v in zip(snaps, vals):
                x["inc_12m"] = v
    res = pipeline.score_all(world)
    rows = res["rows"]
    lam = np.array([world["future"][r["segment_id"]]["expected_incidents"] for r in rows])
    truth = rank_of(lam)
    order = rank_of([r["raw"]["outcome_count"] for r in rows])
    return {"p@10": round(precision_at_k(order, truth, 10), 4),
            "p@25": round(precision_at_k(order, truth, 25), 4),
            "ndcg@25": round(ndcg_at_k(order, lam, 25), 4),
            "spearman": round(float(np.corrcoef(np.argsort(np.argsort([r["raw"]["outcome_count"] for r in rows])),
                                                np.argsort(np.argsort(lam)))[0, 1]), 4)}


if __name__ == "__main__":
    mode = sys.argv[1]
    orig = list(features.MODEL_FEATURES)
    if mode == "static_only":
        features.MODEL_FEATURES[:] = STATIC
    out = []
    for s in SEEDS:
        r = run(s, mode)
        r["seed"] = s
        out.append(r)
        print(mode, s, r, flush=True)
    print("mean", {k: round(float(np.mean([r[k] for r in out])), 4) for k in ("p@10", "p@25", "ndcg@25", "spearman")})
    (ROOT / f"reports/leakage_{mode}.json").write_text(json.dumps(out, indent=1))
