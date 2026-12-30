"""Pre-registered two-stage ranking test. See reports/two_stage_prespec.md (committed first)."""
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
NS = [100, 200, 400]
PRIMARY_N = 200
BOOT = 2000


def prec(order, truth, k):
    return len(set(order[:k]) & set(truth[:k])) / k


def run(seed):
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    segs = {s["segment_id"]: s for s in world["segments"]}
    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    dep = np.array([r["raw"]["outcome_count"] for r in rows], float)
    ltr = np.array([r["raw"]["ltr"] for r in rows], float)

    counts = {s: 0 for s in segs}
    for inc in world["incidents"]:
        counts[inc["segment_id"]] = counts.get(inc["segment_id"], 0) + 1
    n = np.array([counts[s] for s in sid], float)
    base_o = np.array([sim.true_rate({**ceil._obs_seg(segs[s]), "unmeasured_effect": 0.0}, 0.0, 1) * 2.0
                       for s in sid])
    s_sd = math.sqrt(C.RANDOM_EFFECT_SD ** 2 + C.UNMEASURED_SD ** 2)
    ceil_obs = ceil.posterior_mean(n, base_o, s_sd) * base_o / 2.0 * (C.FUTURE_MONTHS / 12.0)

    stage1 = np.argsort(-dep)
    hybrids = {}
    for N in NS:
        top = stage1[:N]
        order2 = top[np.argsort(-ltr[top])]
        full = np.concatenate([order2, stage1[N:]])
        hybrids[N] = full

    out = {"seed": seed, "n": len(sid),
           "deployed": {"p@25": prec(rank_of(dep), rank_of(lam), 25),
                        "p@50": prec(rank_of(dep), rank_of(lam), 50),
                        "ndcg@25": ndcg_at_k(rank_of(dep), lam, 25),
                        "spearman": spearman(dep, lam)},
           "ceiling": {"p@25": prec(rank_of(ceil_obs), rank_of(lam), 25),
                       "p@50": prec(rank_of(ceil_obs), rank_of(lam), 50),
                       "ndcg@25": ndcg_at_k(rank_of(ceil_obs), lam, 25),
                       "spearman": spearman(ceil_obs, lam)},
           "hybrid": {}}

    rng = np.random.default_rng(seed)
    idxs = [rng.integers(0, len(sid), len(sid)) for _ in range(BOOT)]
    for N in NS:
        h = hybrids[N]
        out["hybrid"][str(N)] = {"p@25": prec(h, rank_of(lam), 25),
                                 "p@50": prec(h, rank_of(lam), 50),
                                 "ndcg@25": ndcg_at_k(h, lam, 25),
                                 "spearman": spearman(ltr * 0 + np.array(
                                     [1.0 / (i + 1) for i in range(len(sid))]) if False else
                                     _score_from_order(h), lam)}
    # paired bootstrap on the hybrid-vs-deployed differences
    for N in NS:
        dp, ds = [], []
        for idx in idxs:
            lab = lam[idx]
            t = rank_of(lab)
            d_order = np.argsort(-dep[idx])
            # rebuild stage1/stage2 on the resample
            s1 = d_order
            top = s1[:N]
            h_order = np.concatenate([top[np.argsort(-ltr[idx][top])], s1[N:]])
            dp.append(prec(h_order, t, 25) - prec(d_order, t, 25))
            ds.append(spearman(_score_from_order(h_order), lab) - spearman(dep[idx], lab))
        out["hybrid"][str(N)]["paired_dp25"] = [round(float(np.percentile(dp, 2.5)), 4),
                                                round(float(np.percentile(dp, 97.5)), 4)]
        out["hybrid"][str(N)]["paired_dspearman"] = [round(float(np.percentile(ds, 2.5)), 4),
                                                     round(float(np.percentile(ds, 97.5)), 4)]
    return out


def _score_from_order(order):
    """A score vector that reproduces `order` under rank_of (descending)."""
    s = np.empty(len(order), float)
    s[order] = np.arange(len(order), 0, -1, dtype=float)
    return s


if __name__ == "__main__":
    runs = [run(s) for s in SEEDS]
    keys = ("p@25", "p@50", "ndcg@25", "spearman")
    agg = {"deployed": {k: round(float(np.mean([r["deployed"][k] for r in runs])), 4) for k in keys},
           "ceiling": {k: round(float(np.mean([r["ceiling"][k] for r in runs])), 4) for k in keys},
           "hybrid": {}}
    for N in NS:
        agg["hybrid"][str(N)] = {k: round(float(np.mean([r["hybrid"][str(N)][k] for r in runs])), 4)
                                 for k in keys}
        for kk in ("paired_dp25", "paired_dspearman"):
            agg["hybrid"][str(N)][kk] = [round(float(np.mean([r["hybrid"][str(N)][kk][0] for r in runs])), 4),
                                         round(float(np.mean([r["hybrid"][str(N)][kk][1] for r in runs])), 4)]
    p = agg["hybrid"][str(PRIMARY_N)]
    gets_both = p["paired_dp25"][0] > 0 and p["paired_dspearman"][0] >= -0.01
    out = {"seeds": SEEDS, "ns": NS, "primary_n": PRIMARY_N, "runs": runs, "aggregate": agg,
           "verdict": ("hybrid gets both objectives at the primary N" if gets_both
                       else "the two objectives trade off: the hybrid does not get both at the primary N")}
    for k in ("deployed", "ceiling"):
        print(k, agg[k])
    for N in NS:
        print(f"hybrid N={N}", agg["hybrid"][str(N)])
    print("verdict:", out["verdict"])
    (ROOT / "reports/two_stage.json").write_text(json.dumps(out, indent=1))
