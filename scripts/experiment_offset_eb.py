"""Exposure-offset model with empirical-Bayes shrinkage toward the road-class mean.

The order: model crashes per exposure (traffic x length as the offset), then shrink each
segment's estimate toward its road-class mean, so a segment with thin history cannot reach
the top of the list on a couple of lucky months.

Variants scored here, all on the identical protocol (3 seeds, same future window, same
features, same fitted Poisson coefficients - nothing is tuned on the hidden truth):

  offset_only      - rank by exp(eta): the fitted expected count per segment, i.e. the
                     exposure-offset model with no shrinkage.
  offset_eb_class  - rank by exp(eta) * m_i, where m_i is the Gamma-Poisson posterior
                     multiplier given the segment's history, with a class-specific prior mean
                     (classes are the OSM highway values). The prior strength `a` is chosen by
                     maximising the marginal (negative-binomial) likelihood, not by scoring
                     against the truth.

Also reported: the app's deployed score, the manager rule, the history-aware ceiling from
experiment_ceiling_v2, and chance.
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import config as C, models, pipeline, sim  # noqa: E402
from run_eval import rank_of, precision_at_k, ndcg_at_k, spearman  # noqa: E402
import experiment_ceiling_v2 as ceil  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
ALPHA_GRID = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0]


def poisson_eta(model, X, off):
    mu = np.asarray(model["mean"]); sd = np.maximum(np.asarray(model["sd"]), 1e-9)
    return np.clip(((X - mu) / sd) @ np.asarray(model["weights"]), -12, 8) + off


def nb_loglik(Y, MU, a, m_c):
    """log P(N) under Gamma(shape=a, rate=a/m_c) mixed with Poisson(m * MU)."""
    p = a / (a + MU * m_c)
    return float(np.sum(
        np.array([math.lgamma(v + a) for v in Y]) - math.lgamma(a)
        - np.array([math.lgamma(v + 1) for v in Y])
        + a * np.log(p) + Y * np.log(np.maximum(1 - p, 1e-12))))


def shrink(Y, MU, a, m_c):
    return (a + Y) / (a / m_c + MU)


def run(seed):
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    segs = {s["segment_id"]: s for s in world["segments"]}
    trained = pipeline.train_models(world)
    X, y, off, meta, _ = models.build_panel(world)
    eta = poisson_eta(trained["poisson"], X, off)
    mu = np.exp(eta)

    # the history aggregation uses the same months the coefficients were fitted on: a month
    # in which work was completed has its incidents suppressed by the work, not by the road
    treated = pipeline._treated_keys(world)
    keep = np.array([(m["segment_id"], m["outcome_month"]) not in treated and
                     (m["segment_id"], m["feature_month"]) not in treated for m in meta])

    Y, MU = {}, {}
    for m, yy, mm, k in zip(meta, y, mu, keep):
        if not k:
            continue
        s = m["segment_id"]
        Y[s] = Y.get(s, 0.0) + float(yy)
        MU[s] = MU.get(s, 0.0) + float(mm)

    # ---- choose the prior strength by marginal likelihood, per class ----
    classes = {}
    for s in sid:
        classes.setdefault(segs[s].get("highway", "other"), []).append(s)
    best_a, best_ll, class_mean = None, -1e18, {}
    for a in ALPHA_GRID:
        ll = 0.0
        cm = {}
        for c, members in classes.items():
            Yc = np.array([Y.get(s, 0.0) for s in members])
            MUc = np.array([MU.get(s, 0.0) for s in members])
            m_c = float(Yc.sum() / max(MUc.sum(), 1e-9))
            cm[c] = m_c
            ll += nb_loglik(Yc, MUc, a, m_c)
        if ll > best_ll:
            best_a, best_ll, class_mean = a, ll, cm

    score_offset = np.array([MU.get(s, 0.0) for s in sid], float)
    score_eb = np.array([MU.get(s, 0.0) * shrink(Y.get(s, 0.0), MU.get(s, 0.0), best_a,
                                                  class_mean[segs[s].get("highway", "other")])
                         for s in sid], float)

    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    counts = {s: 0 for s in segs}
    for inc in world["incidents"]:
        counts[inc["segment_id"]] = counts.get(inc["segment_id"], 0) + 1
    n = np.array([counts[s] for s in sid], float)
    base_c = np.array([sim.true_rate({**segs[s], "unmeasured_effect": 0.0}, 0.0, 1) * 2.0 for s in sid])
    base_o = np.array([sim.true_rate({**ceil._obs_seg(segs[s]), "unmeasured_effect": 0.0}, 0.0, 1) * 2.0
                       for s in sid])
    s_sd = math.sqrt(C.RANDOM_EFFECT_SD ** 2 + C.UNMEASURED_SD ** 2)
    ceil_obs = ceil.posterior_mean(n, base_o, s_sd) * base_o / 2.0 * (C.FUTURE_MONTHS / 12.0)

    out = {"seed": seed, "alpha": best_a, "classes": len(classes),
           "deployed": ceil.metrics(np.array([r["raw"]["outcome_count"] for r in rows], float), lam),
           "manager": ceil.metrics(np.array([r["raw"]["manager"] for r in rows], float), lam),
           "offset_only": ceil.metrics(score_offset, lam),
           "offset_eb_class": ceil.metrics(score_eb, lam),
           "ceiling": ceil.metrics(ceil_obs, lam)}
    return out


if __name__ == "__main__":
    runs = [run(s) for s in SEEDS]
    for r in runs:
        print(r["seed"], "alpha", r["alpha"], "classes", r["classes"], flush=True)
        for k in ("deployed", "manager", "offset_only", "offset_eb_class", "ceiling"):
            print("  ", k, r[k], flush=True)
    keys = ["deployed", "manager", "offset_only", "offset_eb_class", "ceiling"]
    agg = {k: {m: round(float(np.mean([r[k][m] for r in runs])), 4) for m in runs[0][k]} for k in keys}
    shares = {}
    for k in ("deployed", "offset_only", "offset_eb_class"):
        sh = [r[k]["spearman"] / r["ceiling"]["spearman"] for r in runs]
        shares[k] = {"per_seed": [round(x, 3) for x in sh], "mean": round(float(np.mean(sh)), 3),
                     "range": [round(min(sh), 3), round(max(sh), 3)]}
    print()
    for k in keys:
        print(k, agg[k])
    print("share of ceiling (Spearman):", json.dumps(shares))
    (ROOT / "reports/offset_eb.json").write_text(
        json.dumps({"seeds": SEEDS, "runs": runs, "aggregate": agg, "shares": shares}, indent=1))
