"""Lever 1: rebuild the network at ~500 m units and re-run the identical evaluation."""
from __future__ import annotations
import json, sys, time
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import pipeline, sim  # noqa: E402
from run_eval import MODELS, KS, precision_at_k, ndcg_at_k, rank_of, capture_at_k  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]


def run(seed, network):
    world = sim.build_world(seed, network_file=network)
    res = pipeline.score_all(world)
    rows, trained = res["rows"], res["trained"]
    sid = [r["segment_id"] for r in rows]
    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    truth = rank_of(lam)
    out = {"segments": len(rows), "km": round(sum(r["length_km"] for r in rows), 1),
           "base_rate_positives": int((lam > 0).sum()), "models": {}}
    for key in MODELS:
        order = rank_of([r["raw"][key] for r in rows])
        out["models"][key] = {"p@10": round(precision_at_k(order, truth, 10), 4),
                              "p@25": round(precision_at_k(order, truth, 25), 4),
                              "p@50": round(precision_at_k(order, truth, 50), 4),
                              "ndcg@25": round(ndcg_at_k(order, lam, 25), 4)}
    return out


if __name__ == "__main__":
    network = sys.argv[1] if len(sys.argv) > 1 else "network_fine.json"
    seeds = SEEDS if len(sys.argv) > 2 else SEEDS[:1]
    t0 = time.time()
    res = {"network": network, "runs": []}
    for s in seeds:
        r = run(s, network)
        r["seed"] = s
        res["runs"].append(r)
        print(s, "segments", r["segments"], "positives", r["base_rate_positives"],
              "deployed p@25", r["models"]["outcome_count"]["p@25"],
              "manager p@25", r["models"]["manager"]["p@25"], flush=True)
    print("elapsed", round(time.time() - t0, 1))
    (ROOT / f"reports/fine_units_{Path(network).stem}.json").write_text(json.dumps(res, indent=1))
