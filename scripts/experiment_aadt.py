"""What traffic counts are worth: shipped feed, perfect counts, counts with 35% error.

AADT is the model's exposure term and its most influential input, and it is real
on only 105 of 1,999 segments. This measures what better and worse counts would
do to the ranking, retraining the model on each variant so the comparison is
like for like. The hidden truth is untouched, so only the observation changes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import pipeline, sim  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
KS = [10, 25, 50]


def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def score(world):
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    truth = np.array([world["future"][s]["expected_incidents"] for s in sid])
    to = np.argsort(-truth)
    score_by_id = {r["segment_id"]: r["raw"]["outcome_count"] for r in rows}
    order = np.argsort(-np.array([score_by_id[s] for s in sid]))
    return {k: round(precision_at_k(order, to, k), 4) for k in KS}, sid, truth


def variant(world, kind, rng):
    """Return a copy of the world with the AADT observation changed."""
    w = json.loads(json.dumps(world))
    segs = {s["segment_id"]: s for s in w["segments"]}
    if kind == "perfect":
        for s in w["segments"]:
            s["aadt_obs"] = s["aadt"]
        for sn in w["snapshots"]:
            sn["aadt_obs"] = segs[sn["segment_id"]]["aadt"]
    elif kind == "noisy35":
        factor = {sid: float(np.exp(rng.normal(0.0, 0.35))) for sid in segs}
        for s in w["segments"]:
            if s.get("aadt_obs") is not None:
                s["aadt_obs"] = max(200.0, s["aadt_obs"] * factor[s["segment_id"]])
        for sn in w["snapshots"]:
            if sn.get("aadt_obs") is not None:
                sn["aadt_obs"] = max(200.0, sn["aadt_obs"] * factor[sn["segment_id"]])
    return w


def main():
    rng = np.random.default_rng(7)
    out = {"seeds": SEEDS, "variants": {}}
    for seed in SEEDS:
        world = sim.build_world(seed)
        for kind in ("shipped", "perfect", "noisy35"):
            w = world if kind == "shipped" else variant(world, kind, rng)
            p, _sid, _t = score(w)
            out["variants"].setdefault(kind, []).append({"seed": seed, "precision": p})
            print(f"seed {seed} {kind:8s} " + " ".join(f"p@{k}={p[k]:.3f}" for k in KS), flush=True)

    summary = {}
    for kind, runs in out["variants"].items():
        summary[kind] = {f"precision@{k}": round(float(np.mean([r["precision"][k] for r in runs])), 4)
                         for k in KS}
    out["mean"] = summary
    (ROOT / "reports" / "aadt_experiment.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
