"""Bootstrap intervals and sample sizes behind every headline number.

Segment-level bootstrap: within each simulated world, resample the 1,999 segments with
replacement 2,000 times, recompute each ranking statistic on the resample, and take the 2.5th
and 97.5th percentiles. Reported per seed, plus the across-seed range of the point estimates.

Also computes the interval on the headline claim - the share of the achievable ceiling on rank
correlation - by computing the share inside each bootstrap resample.
"""
from __future__ import annotations
import json, math, random, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import config as C, pipeline, sim  # noqa: E402
from run_eval import rank_of, ndcg_at_k, spearman  # noqa: E402
import experiment_ceiling_v2 as ceil  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
BOOT = 2000


def p_at(order, truth, k):
    return len(set(order[:k]) & set(truth[:k])) / k


def stats(score, lam, k=25):
    o = rank_of(score); t = rank_of(lam)
    return {"p@10": p_at(o, t, 10), "p@25": p_at(o, t, k),
            "ndcg@25": ndcg_at_k(o, lam, 25), "spearman": spearman(score, lam)}


def run(seed):
    rng = random.Random(seed)
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    segs = {s["segment_id"]: s for s in world["segments"]}
    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])

    counts = {s: 0 for s in segs}
    for inc in world["incidents"]:
        counts[inc["segment_id"]] = counts.get(inc["segment_id"], 0) + 1
    n = np.array([counts[s] for s in sid], float)
    base_o = np.array([sim.true_rate({**ceil._obs_seg(segs[s]), "unmeasured_effect": 0.0}, 0.0, 1) * 2.0
                       for s in sid])
    s_sd = math.sqrt(C.RANDOM_EFFECT_SD ** 2 + C.UNMEASURED_SD ** 2)
    ceil_obs = ceil.posterior_mean(n, base_o, s_sd) * base_o / 2.0 * (C.FUTURE_MONTHS / 12.0)

    scores = {"deployed": np.array([r["raw"]["outcome_count"] for r in rows], float),
              "manager": np.array([r["raw"]["manager"] for r in rows], float),
              "ltr": np.array([r["raw"]["ltr"] for r in rows], float),
              "rate": np.array([r["raw"]["outcome"] for r in rows], float),
              "ceiling": ceil_obs}
    point = {k: stats(v, lam) for k, v in scores.items()}

    draws = {k: {"p@10": [], "p@25": [], "ndcg@25": [], "spearman": []} for k in scores}
    share = []
    N = len(sid)
    for _ in range(BOOT):
        idx = [rng.randrange(N) for _ in range(N)]
        lam_b = lam[idx]
        for k, v in scores.items():
            s = stats(v[idx], lam_b)
            for m in draws[k]:
                draws[k][m].append(s[m])
        share.append(stats(scores["deployed"][idx], lam_b)["spearman"] /
                     stats(scores["ceiling"][idx], lam_b)["spearman"])

    def ci(vals):
        vals = sorted(vals)
        return [round(vals[int(0.025 * len(vals))], 3), round(vals[int(0.975 * len(vals)) - 1], 3)]

    return {"seed": seed, "segments": N,
            "point": {k: {m: round(x, 3) for m, x in v.items()} for k, v in point.items()},
            "ci": {k: {m: ci(draws[k][m]) for m in draws[k]} for k in draws},
            "share_point": round(point["deployed"]["spearman"] / point["ceiling"]["spearman"], 3),
            "share_ci": ci(share)}


if __name__ == "__main__":
    runs = [run(s) for s in SEEDS]
    keys = ["deployed", "manager", "ltr", "rate", "ceiling"]
    agg = {}
    for k in keys:
        agg[k] = {m: round(float(np.mean([r["point"][k][m] for r in runs])), 3)
                  for m in runs[0]["point"][k]}
        agg[k]["ci_typical"] = {m: [round(float(np.mean([r["ci"][k][m][0] for r in runs])), 3),
                                    round(float(np.mean([r["ci"][k][m][1] for r in runs])), 3)]
                                for m in runs[0]["ci"][k]}
    share_mean = round(float(np.mean([r["share_point"] for r in runs])), 3)
    share_ci = [round(float(np.mean([r["share_ci"][0] for r in runs])), 3),
                round(float(np.mean([r["share_ci"][1] for r in runs])), 3)]
    out = {"seeds": SEEDS, "bootstrap_resamples": BOOT, "segments": runs[0]["segments"],
           "future_months": C.FUTURE_MONTHS, "history_months": 24,
           "unmeasured_sd": C.UNMEASURED_SD,
           "runs": runs, "aggregate": agg,
           "share_of_ceiling": {"mean": share_mean, "ci95": share_ci,
                                "per_seed": [r["share_point"] for r in runs]}}
    for k in keys:
        print(k, agg[k]["p@25"], agg[k]["ci_typical"]["p@25"], "spearman", agg[k]["spearman"],
              agg[k]["ci_typical"]["spearman"])
    print("share of ceiling", share_mean, share_ci)
    (ROOT / "reports/bootstrap_ci.json").write_text(json.dumps(out, indent=1))
