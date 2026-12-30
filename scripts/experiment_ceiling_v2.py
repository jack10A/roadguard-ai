"""The ceiling, properly defined: best achievable ranking given everything observed.

The first version of this experiment ranked the ceiling by the rate with the hidden terms at
their mean, using only the static attributes. That is not the best a model can do, because a
model also observes the segment's own crash history, and history is informative about the
persistent hidden multiplier: a segment whose two unmeasured factors are high has had more
crashes than its attributes predict, and that shows up in the counts.

So the ceiling here is the Bayes-optimal ranking given the observed data: the posterior mean
of the hidden multiplier m = exp(u + e) given the segment's 24-month history count, times the
observable rate. The prior on m is log-normal with sd sqrt(RANDOM_EFFECT_SD^2 +
UNMEASURED_SD^2); the history count is Poisson with mean m * base. Gauss-Hermite quadrature
evaluates the posterior mean exactly enough at these counts.

Two versions are computed:
  * ceiling_hist_clean - base rate from the true attribute values (an upper bound: it assumes
    perfect measurement of pavement, lighting and traffic);
  * ceiling_hist_obs   - base rate from the values a model actually receives (pci_obs,
    lux_obs with the missing ones imputed, aadt_obs). This is the honest ceiling.
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
from roadguard import config as C, pipeline, sim  # noqa: E402
from run_eval import rank_of, precision_at_k, ndcg_at_k, spearman  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
HIST_MONTHS = 24.0


def _obs_seg(s):
    g = dict(s)
    g["pci"] = g["pci_obs"] if g.get("pci_obs") is not None else g["pci"]
    g["lux"] = g["lux_obs"] if g.get("lux_obs") is not None else 22.0
    g["aadt"] = g.get("aadt_obs") or g["aadt"]
    return g


def posterior_mean(counts, base, s):
    """E[m | N] for m ~ lognormal(0, s^2), N ~ Poisson(m * base), by Gauss-Hermite."""
    z, w = np.polynomial.hermite_e.hermegauss(80)
    w = w / math.sqrt(2 * math.pi)
    m = np.exp(s * z)                       # (Q,)
    mu = base[:, None] * m[None, :]         # (n, Q)
    n = counts[:, None]
    loglik = -mu + n * np.log(np.maximum(mu, 1e-12)) - np.array([math.lgamma(v + 1) for v in counts])[:, None]
    lik = np.exp(loglik - loglik.max(axis=1, keepdims=True))
    post = lik * w[None, :]
    return (post * m[None, :]).sum(axis=1) / post.sum(axis=1)


def metrics(score, lam):
    o = rank_of(score); t = rank_of(lam)
    return {"p@10": round(precision_at_k(o, t, 10), 4),
            "p@25": round(precision_at_k(o, t, 25), 4),
            "p@50": round(precision_at_k(o, t, 50), 4),
            "ndcg@25": round(ndcg_at_k(o, lam, 25), 4),
            "spearman": round(spearman(np.asarray(score, float), lam), 4)}


def run(seed):
    world = sim.build_world(seed)
    res = pipeline.score_all(world)
    rows = res["rows"]
    sid = [r["segment_id"] for r in rows]
    segs = {s["segment_id"]: s for s in world["segments"]}
    counts = {s: 0 for s in segs}
    for inc in world["incidents"]:
        counts[inc["segment_id"]] = counts.get(inc["segment_id"], 0) + 1

    n = np.array([counts[s] for s in sid], float)
    base_c, base_o = [], []
    for s in sid:
        g = segs[s]
        base_c.append(sim.true_rate({**g, "unmeasured_effect": 0.0}, 0.0, 1) * HIST_MONTHS / 12.0)
        base_o.append(sim.true_rate({**_obs_seg(g), "unmeasured_effect": 0.0}, 0.0, 1) * HIST_MONTHS / 12.0)
    base_c = np.array(base_c); base_o = np.array(base_o)
    s_sd = math.sqrt(C.RANDOM_EFFECT_SD ** 2 + C.UNMEASURED_SD ** 2)
    f = C.FUTURE_MONTHS / 12.0
    ceil_clean = posterior_mean(n, base_c, s_sd) * base_c / (HIST_MONTHS / 12.0) * f
    ceil_obs = posterior_mean(n, base_o, s_sd) * base_o / (HIST_MONTHS / 12.0) * f

    lam = np.array([world["future"][s]["expected_incidents"] for s in sid])
    attr = np.array([world["future"][s]["expected_observable"] for s in sid])
    dep = np.array([r["raw"]["outcome_count"] for r in rows], float)
    mgr = np.array([r["raw"]["manager"] for r in rows], float)
    return {"seed": seed, "segments": len(rows),
            "deployed": metrics(dep, lam), "manager": metrics(mgr, lam),
            "ceiling_attrs": metrics(attr, lam),
            "ceiling_hist_obs": metrics(ceil_obs, lam),
            "ceiling_hist_clean": metrics(ceil_clean, lam),
            "chance": {"p@10": round(10 / len(rows), 4), "p@25": round(25 / len(rows), 4),
                       "p@50": round(50 / len(rows), 4)}}


if __name__ == "__main__":
    SD_GRID = [0.10, 0.25, 0.40, 0.55]
    sweep = []
    for sd in SD_GRID:
        C.UNMEASURED_SD = sd
        runs = [run(s) for s in SEEDS]
        keys = ["deployed", "manager", "ceiling_attrs", "ceiling_hist_obs", "ceiling_hist_clean"]
        agg = {k: {m: round(float(np.mean([r[k][m] for r in runs])), 4) for m in runs[0][k]} for k in keys}
        share = [r["deployed"]["spearman"] / r["ceiling_hist_obs"]["spearman"] for r in runs]
        share_p25 = [r["deployed"]["p@25"] / r["ceiling_hist_obs"]["p@25"] for r in runs]
        row = {"sd": sd, "aggregate": agg,
               "share_spearman_per_seed": [round(x, 3) for x in share],
               "share_spearman_mean": round(float(np.mean(share)), 3),
               "share_spearman_range": [round(min(share), 3), round(max(share), 3)],
               "share_p25_mean": round(float(np.mean(share_p25)), 3)}
        sweep.append(row)
        print(f"sd {sd}: deployed {agg['deployed']}\n   ceiling_hist_obs {agg['ceiling_hist_obs']}\n"
              f"   manager {agg['manager']}\n   share spearman {row['share_spearman_mean']} "
              f"{row['share_spearman_range']}  share p@25 {row['share_p25_mean']}", flush=True)
    (ROOT / "reports/ceiling_v2.json").write_text(json.dumps({"seeds": SEEDS, "sweep": sweep}, indent=1))
