"""Scoring models: a hand-tuned deck score, two learned models and baselines.

  * `deck_score`      - the hand-tuned weights from the concept deck
  * `manager_policy`  - current practice: condition + overdue work + raw counts
  * `fit_ranknet`     - learning-to-rank on historical approve/reject decisions
  * `fit_poisson`     - outcome-trained weights (Poisson GLM with exposure offset)

The last one is the model deployed by default; the comparison between the two
learned models is the interesting part of the evaluation (see reports/).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from . import config as C
from .features import MODEL_FEATURES

DATA = Path(__file__).resolve().parents[1] / "data"


# --------------------------------------------------------------------------- #
# panel construction
# --------------------------------------------------------------------------- #
def _days_in_month(ym):
    y, m = ym
    return [31, 29 if y % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]


def _snapshot_vector(snap, seg, anchors):
    """Same feature definition as features._vector, but from a monthly snapshot."""
    aadt = float(snap["aadt_obs"])
    exposure = max(1.0, seg["length_km"] * aadt * 365.0)
    inc_rate = snap["inc_12m"] * 1e8 / exposure
    ser_rate = snap["inc_serious_12m"] * 1e8 / exposure
    pci = snap["pci_obs"]
    if pci is None:
        pci = anchors["pci_by_class"].get(seg["highway"], anchors["pci_global"])
    lux = snap["lux_obs"]
    if lux is None:
        lux = anchors["lux_by_class"].get(seg["highway"], anchors["lux_global"])
    inc = snap["inc_12m"]
    night_share = (snap["night_inc_12m"] / inc) if inc else 0.33
    rain_share = (snap["rain_inc_12m"] / inc) if inc else 0.10
    from .features import empirical_bayes_rate
    drain = snap.get("drain_obs")
    if drain is None:
        drain = anchors["drain_by_class"].get(seg["highway"], anchors["drain_global"])
    vec = [
        math.log1p(empirical_bayes_rate(snap["inc_12m"], exposure)),
        (snap["inc_serious_12m"] / snap["inc_12m"]) if snap["inc_12m"] else 0.0,
        night_share,
        rain_share,
        (100.0 - pci) / 100.0,
        math.log(max(aadt, 2000) / 20_000),
        max(0.0, 1.0 - lux / 28.0),
        seg["curvature"],
        1.0 - drain,
        min(1.0, snap["backlog_months"] / 24.0),
        1.0 if seg["bridge"] else 0.0,
        (seg.get("speed_kph", 60) - 60.0) / 60.0,
        seg.get("truck_share", 0.10),
        min(1.0, seg.get("junction_density", 1.0) / 3.0),
        seg.get("fog_index", 0.15),
        0.0 if seg.get("region", "urban") == "urban" else 1.0,
        0.0 if seg.get("region", "urban") == "urban" else (seg.get("speed_kph", 60) - 60.0) / 60.0,
        0.0 if seg.get("region", "urban") == "urban" else seg.get("truck_share", 0.10),
        0.0 if seg.get("region", "urban") == "urban" else min(1.0, seg.get("junction_density", 1.0) / 3.0),
        0.0 if seg.get("region", "urban") == "urban" else max(0.0, 1.0 - lux / 28.0),
    ]
    # exposure in units of 100M vehicle-km, so fitted rates are per 100M veh-km
    veh_km = seg["length_km"] * aadt * _days_in_month((int(snap["ym"][:4]), int(snap["ym"][5:7])))
    return vec, veh_km / 1e8


def build_panel(world, lag=12):
    """Segment-month panel with features measured `lag` months before the outcome.

    Lagging the features keeps the outcome out of its own predictors, so the
    fitted weights are not distorted by regression to the mean.
    """
    seg_by_id = {s["segment_id"]: s for s in world["segments"]}
    snaps = world["snapshots"]
    pci_vals, lux_vals, drain_vals = {}, {}, {}
    for s in snaps:
        seg = seg_by_id[s["segment_id"]]
        if s["pci_obs"] is not None:
            pci_vals.setdefault(seg["highway"], []).append(s["pci_obs"])
        if s["lux_obs"] is not None:
            lux_vals.setdefault(seg["highway"], []).append(s["lux_obs"])
        if s.get("drain_obs") is not None:
            drain_vals.setdefault(seg["highway"], []).append(s["drain_obs"])
    anchors = {
        "pci_by_class": {k: float(np.median(v)) for k, v in pci_vals.items()},
        "lux_by_class": {k: float(np.median(v)) for k, v in lux_vals.items()},
        "pci_global": float(np.median([v for lst in pci_vals.values() for v in lst])),
        "lux_global": float(np.median([v for lst in lux_vals.values() for v in lst])),
        "drain_by_class": {k: float(np.median(v)) for k, v in drain_vals.items()},
        "drain_global": float(np.median([v for lst in drain_vals.values() for v in lst])),
    }
    idx = {(s["ym"], s["segment_id"]): s for s in snaps}
    months = sorted({s["ym"] for s in snaps})
    X, y, off, meta = [], [], [], []
    for i, ym in enumerate(months):
        if i < lag:
            continue
        fym = months[i - lag]
        for sid, seg in seg_by_id.items():
            fs, ts = idx.get((fym, sid)), idx.get((ym, sid))
            if fs is None or ts is None:
                continue
            vec, expo = _snapshot_vector(fs, seg, anchors)
            X.append(vec)
            y.append(ts["inc_month"])
            off.append(math.log(max(expo, 1e-9)))
            meta.append({"feature_month": fym, "outcome_month": ym, "segment_id": sid})
    return (np.asarray(X, float), np.asarray(y, float), np.asarray(off, float), meta, anchors)


# --------------------------------------------------------------------------- #
# learned model 1: outcome-trained Poisson GLM
# --------------------------------------------------------------------------- #
def fit_poisson(X, y, off, l2=1.0):
    """Poisson regression with log exposure offset, ridge-penalised."""
    mu = X.mean(0)
    sd = X.std(0)
    sd[sd < 1e-9] = 1.0
    Z = (X - mu) / sd

    def nll(w):
        eta = off + Z @ w
        eta = np.clip(eta, -12, 8)
        lam = np.exp(eta)
        # negative log likelihood + ridge
        return float(np.sum(lam - y * eta) + 0.5 * l2 * np.sum(w[1:] ** 2))

    def grad(w):
        eta = np.clip(off + Z @ w, -12, 8)
        lam = np.exp(eta)
        r = lam - y
        g = Z.T @ r
        g[1:] += l2 * w[1:]
        return g

    w0 = np.zeros(Z.shape[1])
    # start the intercept at the mean rate so L-BFGS does not have to travel
    w0[0] = math.log(max(np.mean(y), 1e-6) / max(np.mean(np.exp(off)), 1e-9))
    res = minimize(nll, w0, jac=grad, method="L-BFGS-B",
                   options={"maxiter": 800, "ftol": 1e-10})
    return {"weights": res.x.tolist(), "mean": mu.tolist(), "sd": sd.tolist(),
            "nll": float(res.fun), "converged": bool(res.success), "iters": int(res.nit)}


def poisson_predict(model, X):
    mu = np.asarray(model["mean"])
    sd = np.asarray(model["sd"])
    w = np.asarray(model["weights"])
    Z = (np.asarray(X, float) - mu) / sd
    return np.exp(np.clip(Z @ w, -12, 8))


# --------------------------------------------------------------------------- #
# learned model 2: learning-to-rank on historical decisions
# --------------------------------------------------------------------------- #
def fit_ranknet(world, anchors, l2=1.0, negatives_per_positive=3, seed=11):
    """Pairwise (RankNet) fit on which segments the manager actually approved.

    Training signal: for each month, pairs of (approved segment, not approved
    segment). This is the 'learn from decisions' baseline - it can only learn
    what the historical decisions reveal.
    """
    seg_by_id = {s["segment_id"]: s for s in world["segments"]}
    snap_by_key = {(s["ym"], s["segment_id"]): s for s in world["snapshots"]}
    rng = np.random.default_rng(seed)

    by_month = {}
    for d in world["decisions"]:
        by_month.setdefault(d["month"], {"pos": [], "neg": []})[
            "pos" if d["chosen"] else "neg"].append(d["segment_id"])

    pairs = []
    for month, grp in sorted(by_month.items()):
        if not grp["pos"] or not grp["neg"]:
            continue
        ym = _prev_month(month)
        for pos in grp["pos"]:
            snap = snap_by_key.get((ym, pos))
            if snap is None:
                continue
            xp, _ = _snapshot_vector(snap, seg_by_id[pos], anchors)
            negs = list(grp["neg"])
            rng.shuffle(negs)
            for neg in negs[:negatives_per_positive]:
                snap_n = snap_by_key.get((ym, neg))
                if snap_n is None:
                    continue
                xn, _ = _snapshot_vector(snap_n, seg_by_id[neg], anchors)
                pairs.append((xp, xn))
    Xp = np.asarray([p[0] for p in pairs], float)
    Xn = np.asarray([p[1] for p in pairs], float)
    mu = np.vstack([Xp, Xn]).mean(0)
    sd = np.vstack([Xp, Xn]).std(0)
    sd[sd < 1e-9] = 1.0
    Zp = (Xp - mu) / sd
    Zn = (Xn - mu) / sd

    def loss(w):
        s = Zp @ w - Zn @ w
        # -log sigmoid(s) computed stably
        l = np.logaddexp(0, -s).sum() + 0.5 * l2 * np.sum(w[1:] ** 2)
        p = 1.0 / (1.0 + np.exp(s))          # sigmoid(-s)
        g = -(p[:, None] * (Zp - Zn)).sum(0)
        g[1:] += l2 * w[1:]
        return float(l), g

    res = minimize(lambda w: loss(w)[0], np.zeros(Zp.shape[1]), jac=lambda w: loss(w)[1],
                   method="L-BFGS-B", options={"maxiter": 800, "ftol": 1e-10})
    return {"weights": res.x.tolist(), "mean": mu.tolist(), "sd": sd.tolist(),
            "n_pairs": len(pairs), "loss": float(res.fun), "converged": bool(res.success)}


# --------------------------------------------------------------------------- #
# score helpers
# --------------------------------------------------------------------------- #
def _prev_month(month):
    y, m = int(month[:4]), int(month[5:7])
    m -= 1
    if m == 0:
        y, m = y - 1, 12
    return f"{y}-{m:02d}"


def percentile_scores(raw):
    """Map a risk estimate to a 0-100 priority index (percentile of the fleet)."""
    raw = np.asarray(raw, float)
    order = raw.argsort().argsort()
    n = len(raw)
    if n <= 1:
        return [50.0] * n
    return [round(100.0 * r / (n - 1), 1) for r in order]


def manager_policy_score(row):
    """Current practice, reproduced from observable features only."""
    pci = row["pci"]
    deficit = (100 - pci) / 100
    overdue = min(1.0, row["backlog_months"] / 24)
    return 0.45 * deficit + 0.30 * overdue + 0.25 * min(1.0, row["inc_12m"] / 8)


def save(model, name):
    (DATA / f"model_{name}.json").write_text(json.dumps(model, indent=1))


def load(name):
    return json.loads((DATA / f"model_{name}.json").read_text())
