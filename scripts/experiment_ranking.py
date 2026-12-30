"""Legitimate ranking improvements, evaluated honestly.

Rules of the exercise:
  * the model may only use what a deployment sees: the segment's own history,
    its covariates and the calendar. The hidden ground truth is used once, at
    the end, to score whatever the model produced.
  * every hyper-parameter is chosen on a time split of the OBSERVED panel
    (fit on months 1..T-6, validate on the last six observable months), never
    on the future window.

What is compared, on identical splits:
  shipped   - the model in the app today (Poisson GLM on the snapshot features)
  hier      - the same fixed effects plus a per-segment random intercept,
              estimated by Gamma-Poisson empirical Bayes from that segment's own
              monthly history (the persistent unobserved effect)
  hier_t    - hier plus temporal features: recency-weighted rate, trend,
              months since the last incident, same-month-last-year ratio
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from roadguard import config as C, features, models, pipeline, sim  # noqa: E402

SEEDS = [20261230, 20260101, 20260704]
KS = [10, 25, 50]


# --------------------------------------------------------------------------- #
def panel_with_dates(world, lag=12, temporal=False):
    """Segment-month panel; optionally with temporal features known at feature time.

    Everything appended here is derived from the snapshot at the feature month
    (trailing 12 and 24 month counts), so no outcome leaks into its predictors.
    """
    X, y, off, meta, anchors = models.build_panel(world, lag=lag)
    if not temporal:
        return X, y, off, meta, anchors
    snaps = {(s["segment_id"], s["ym"]): s for s in world["snapshots"]}
    months = sorted({s["ym"] for s in world["snapshots"]})
    extra = []
    for m in meta:
        fs = snaps[(m["segment_id"], m["feature_month"])]
        inc12, inc24 = fs["inc_12m"], fs["inc_24m"]
        prev12 = max(0, inc24 - inc12)
        extra.append([inc12 / 12.0, inc12 - prev12, 0.0 if inc12 else 6.0,
                      (inc12 + 1) / (prev12 + 1)])
    return np.hstack([X, np.array(extra, float)]), y, off, meta, anchors


def poisson_fit(X, y, off, l2=1.0, iters=400):
    return models.fit_poisson(X, y, off, l2=l2)


def poisson_eta(model, X, off):
    mu, sd = np.asarray(model["mean"]), np.asarray(model["sd"])
    Z = (X - mu) / np.maximum(sd, 1e-9)
    return np.clip(Z @ np.asarray(model["weights"]), -12, 8) + off


def loglik(eta, y):
    lam = np.exp(eta)
    return float(np.sum(y * eta - lam))


def eb_multipliers(seg_ids, eta, y, alpha):
    """Gamma-Poisson posterior multiplier per segment (the persistent effect)."""
    lam = np.exp(eta)
    tot_y, tot_mu = {}, {}
    for sid, yy, mm in zip(seg_ids, y, lam):
        tot_y[sid] = tot_y.get(sid, 0.0) + yy
        tot_mu[sid] = tot_mu.get(sid, 0.0) + mm
    # Gamma-Poisson shrinkage: the segment multiplier is pulled toward 1 by
    # `alpha` pseudo-counts, so a segment with little history barely moves.
    out = {}
    for sid, mu in tot_mu.items():
        out[sid] = (tot_y[sid] + alpha) / (mu + alpha)
    return out


def temporal_features(world):
    """Per-segment temporal signals from the observed monthly history only."""
    snaps = world["snapshots"]
    by_seg = {}
    for s in snaps:
        by_seg.setdefault(s["segment_id"], []).append(s)
    out = {}
    for sid, rows in by_seg.items():
        rows.sort(key=lambda r: r["ym"])
        counts = np.array([r["inc_month"] for r in rows], float)
        months = np.array([r["ym"] for r in rows])
        if len(counts) < 6:
            out[sid] = (0.0, 0.0, 12.0, 1.0)
            continue
        w = np.exp(-(len(counts) - 1 - np.arange(len(counts))) / 6.0)
        recency = float((counts * w).sum() / max(w.sum(), 1e-9))
        recent = counts[-12:] if len(counts) >= 12 else counts
        half = len(recent) // 2
        trend = float(recent[half:].mean() - recent[:half].mean()) if half else 0.0
        nz = np.nonzero(counts)[0]
        since = float(len(counts) - 1 - nz[-1]) if len(nz) else 12.0
        if len(counts) >= 24:
            last12, prev12 = counts[-12:].sum(), counts[-24:-12].sum()
            yoy = float((last12 + 1) / (prev12 + 1))
        else:
            yoy = 1.0
        out[sid] = (recency, trend, since, yoy)
    return out


def build_design(world, with_temporal):
    feat = features.build_features(world)
    rows = feat["segments"]
    names = features.MODEL_FEATURES
    X = np.array([r["model_vector"] for r in rows], float)
    if with_temporal:
        tmp = temporal_features(world)
        extra = np.array([[tmp[r["segment_id"]][0], tmp[r["segment_id"]][1],
                           tmp[r["segment_id"]][2], tmp[r["segment_id"]][3]] for r in rows])
        X = np.hstack([X, extra])
        names = names + ["recency_rate", "trend_12m", "months_since_incident", "yoy_ratio"]
    return rows, X, names


def _keep_mask(world, meta):
    treated = pipeline._treated_keys(world)
    return np.array([(m["segment_id"], m["outcome_month"]) not in treated and
                     (m["segment_id"], m["feature_month"]) not in treated for m in meta])


def score_variant(world, variant, l2, alpha):
    """Return rows and a score for each segment.

    hier   - the shipped model plus a per-segment Gamma-Poisson multiplier
    hier_t - the same, with temporal features added to the design and refit
    """
    rows, X, _ = build_design(world, variant == "hier_t")
    panel = panel_with_dates(world, temporal=(variant == "hier_t"))
    Xp, y, off, meta, _anchors = panel
    keep = _keep_mask(world, meta)
    trained = pipeline.train_models(world, l2=l2)
    poisson = trained["poisson"]
    if variant == "hier_t":
        poisson = poisson_fit(Xp[keep], y[keep], off[keep], l2=l2)
    eta = poisson_eta(poisson, Xp[keep], off[keep])
    seg_ids = np.array([m["segment_id"] for m in meta])[keep]
    mult = eb_multipliers(seg_ids, eta, y[keep], alpha)
    mu, sd = np.asarray(poisson["mean"]), np.asarray(poisson["sd"])
    Z = (X - mu) / np.maximum(sd, 1e-9)
    base = np.exp(np.clip(Z @ np.asarray(poisson["weights"]), -12, 8))
    # rank by expected incidents over the window, not by rate: exposure varies
    # more than 7x across the network, so a rate ranking is the wrong target
    score = np.array([base[i] * mult.get(r["segment_id"], 1.0) * r["exposure_veh_km"]
                      for i, r in enumerate(rows)])
    return rows, score, poisson


def cv_select(world):
    """Pick l2 and alpha on the last six observable months of the panel."""
    X, y, off, meta, anchors = panel_with_dates(world)
    months = sorted({m["outcome_month"] for m in meta})
    val_months = set(months[-6:])
    tr = np.array([m["outcome_month"] not in val_months for m in meta])
    va = ~tr
    best = None
    for l2 in (0.5, 1.0, 3.0, 10.0, 30.0, 100.0):
        model = poisson_fit(X[tr], y[tr], off[tr], l2=l2)
        eta_va = poisson_eta(model, X[va], off[va])
        for alpha in (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 20.0):
            segs_va = np.array([m["segment_id"] for m in meta])[va]
            eta_tr = poisson_eta(model, X[tr], off[tr])
            segs_tr = np.array([m["segment_id"] for m in meta])[tr]
            mult = eb_multipliers(segs_tr, eta_tr, y[tr], alpha)
            eta_adj = eta_va + np.array([math.log(max(mult.get(s, 1.0), 1e-6)) for s in segs_va])
            ll = loglik(eta_adj, y[va])
            if best is None or ll > best[0]:
                best = (ll, l2, alpha)
    return best[1], best[2], best[0]


# --------------------------------------------------------------------------- #
def precision_at_k(order, truth_order, k):
    return len(set(order[:k]) & set(truth_order[:k])) / k


def ndcg_at_k(order, truth, k):
    gains = np.asarray(truth, float)[order[:k]]
    disc = 1.0 / np.log2(np.arange(2, k + 2))
    dcg = float((gains * disc).sum())
    ideal = np.sort(np.asarray(truth, float))[::-1][:k]
    return dcg / float((ideal * disc).sum())


def evaluate(seeds=SEEDS):
    """Score each variant against the hidden truth, per seed and averaged."""
    variants = ["shipped_rate", "count", "count_t", "count_eb"]
    per_seed = {v: [] for v in variants}
    cv_log = {}
    for seed in seeds:
        world = sim.build_world(seed)
        l2, alpha, ll = cv_select(world)
        cv_log[str(seed)] = {"l2": l2, "alpha": alpha, "val_loglik": round(ll, 2)}
        truth = {s: world["future"][s]["expected_incidents"] for s in world["future"]}

        shipped = pipeline.score_all(world)["rows"]
        sid = [r["segment_id"] for r in shipped]
        t = np.array([truth[s] for s in sid])
        to = np.argsort(-t)
        rate = np.array([r["raw"]["outcome"] for r in shipped])
        expo = np.array([r["exposure_veh_km"] for r in shipped])
        per_seed["shipped_rate"].append(_metrics(rate, t, to))
        count_metrics = _metrics(rate * expo, t, to)
        count_metrics["paired_diff_vs_rate"] = paired_bootstrap(rate, rate * expo, t, 25)
        per_seed["count"].append(count_metrics)

        for variant, col in (("count_t", "hier_t"), ("count_eb", "hier")):
            rows, score, _ = score_variant(world, col, l2, alpha)
            sid2 = [r["segment_id"] for r in rows]
            t2 = np.array([truth[s] for s in sid2])
            to2 = np.argsort(-t2)
            if variant == "count_t":
                # temporal design already fitted inside score_variant
                per_seed[variant].append(_metrics(score, t2, to2))
            else:
                per_seed[variant].append(_metrics(score, t2, to2))

    out = {"seeds": seeds, "variants": {}, "cv": cv_log,
           "note": ("rank target is expected incidents over the six-month window; "
                    "shipped_rate is what the app does today (rank by rate)")}
    for v in variants:
        runs = per_seed[v]
        agg = {}
        for k in KS:
            vals = [r["precision"][k] for r in runs]
            agg[f"precision@{k}"] = round(float(np.mean(vals)), 4)
            agg[f"precision@{k}_range"] = [round(min(vals), 4), round(max(vals), 4)]
        ci = [r["ci25"] for r in runs]
        agg["precision@25_ci95_by_seed"] = ci
        if "paired_diff_vs_rate" in runs[0]:
            agg["paired_diff_p@25_by_seed"] = [r["paired_diff_vs_rate"] for r in runs]
            agg["wins_vs_rate"] = sum(1 for r in runs if r["paired_diff_vs_rate"][2] > 0)
        nd = [r["ndcg@25"] for r in runs]
        agg["ndcg@25"] = round(float(np.mean(nd)), 4)
        agg["ndcg@25_range"] = [round(min(nd), 4), round(max(nd), 4)]
        out["variants"][v] = agg
    (ROOT / "reports" / "ranking_experiment.json").write_text(json.dumps(out, indent=1))
    for v, a in out["variants"].items():
        print(f"{v:13s} p@10 {a['precision@10']:.3f} p@25 {a['precision@25']:.3f} "
              f"p@50 {a['precision@50']:.3f} ndcg@25 {a['ndcg@25']:.3f}  "
              f"p@25 range {a['precision@25_range']}")
    print("cv:", cv_log)


def bootstrap_ci(score, truth, k=25, n=400, seed=0):
    """Segment-level bootstrap: how much of the difference is sampling noise."""
    rng = np.random.default_rng(seed)
    score = np.asarray(score, float)
    truth = np.asarray(truth, float)
    m = len(score)
    vals = []
    for _ in range(n):
        idx = rng.integers(0, m, m)
        sc, tr = score[idx], truth[idx]
        order = np.argsort(-sc)[:k]
        truth_top = set(np.argsort(-tr)[:k])
        vals.append(len(set(order) & truth_top) / k)
    vals = np.sort(vals)
    return [round(float(vals[int(0.025 * n)]), 3), round(float(vals[int(0.975 * n)]), 3)]


def paired_bootstrap(score_a, score_b, truth, k=25, n=400, seed=0):
    """CI for precision@k(score_b) - precision@k(score_a) on the same resample."""
    rng = np.random.default_rng(seed + 1)
    a, b, t = np.asarray(score_a, float), np.asarray(score_b, float), np.asarray(truth, float)
    m = len(t)
    diffs = []
    for _ in range(n):
        idx = rng.integers(0, m, m)
        top_t = set(np.argsort(-t[idx])[:k])
        pa = len(set(np.argsort(-a[idx])[:k]) & top_t) / k
        pb = len(set(np.argsort(-b[idx])[:k]) & top_t) / k
        diffs.append(pb - pa)
    diffs = np.sort(np.array(diffs))
    return [round(float(diffs[int(0.025 * n)]), 3), round(float(diffs[int(0.975 * n)]), 3),
            round(float(np.mean(diffs)), 3)]


def _metrics(score, truth, truth_order):
    order = np.argsort(-np.asarray(score, float))
    return {"precision": {k: precision_at_k(order, truth_order, k) for k in KS},
            "ndcg@25": ndcg_at_k(order, truth, 25),
            "ci25": bootstrap_ci(score, truth, 25)}


if __name__ == "__main__":
    evaluate()
