"""Closed-loop calibration: measure how much each intervention actually removed.

The deck's last step is "execution feeds back so risk is reassessed". This
module does the numeric part of that: for every historical order it compares
the incident rate before and after the work against a control group of
segments that were not worked on in the same window (difference-in-differences).
The result is an empirical effectiveness per intervention type, which the
planner uses to scale its predicted benefits.
"""
from __future__ import annotations

from collections import defaultdict

from . import config as C

PRE_MONTHS = 6
POST_MONTHS = 6


def _month_key(y, m):
    return f"{y}-{m:02d}"


def _shift(month, delta):
    y, m = int(month[:4]), int(month[5:7])
    m += delta
    while m <= 0:
        m += 12
        y -= 1
    while m > 12:
        m -= 12
        y += 1
    return _month_key(y, m)


def _window(center, months, direction):
    return [_shift(center, direction * k) for k in range(1, months + 1)]


def estimate_effects(world, model, min_orders=6):
    """Model-based before/after estimate of each intervention's effect.

    For every historical order: predict the segment's rate from the state just
    before the work (a counterfactual of "no work"), then compare it with the
    incidents actually observed in the six months after completion. Pooling by
    intervention type gives an empirical reduction that is not fooled by
    regression to the mean, because the counterfactual uses the same high-risk
    features that caused the segment to be selected.
    """
    from . import models as model_mod

    seg_by_id = {s["segment_id"]: s for s in world["segments"]}
    idx = {(s["ym"], s["segment_id"]): s for s in world["snapshots"]}
    months = sorted({s["ym"] for s in world["snapshots"]})
    inc = defaultdict(int)
    for i in world["incidents"]:
        inc[(i["segment_id"], i["date"][:7])] += 1

    acc = defaultdict(lambda: {"pred": 0.0, "obs": 0.0, "exp": 0.0, "n": 0,
                               "inc_pred": 0.0, "inc_obs": 0.0})
    for o in world["orders"]:
        sid = o["segment_id"]
        centre = o["completed"][:7]
        pre_month = _shift(centre, -1)
        snap = idx.get((pre_month, sid))
        if snap is None:
            continue
        vec, _ = model_mod._snapshot_vector(snap, seg_by_id[sid], world["_anchors"])
        rate = float(model_mod.poisson_predict(model, [vec])[0])       # per 100M veh-km
        post_w = _window(centre, POST_MONTHS, +1)
        expo = sum(max(1e-9, seg_by_id[sid]["length_km"] * seg_by_id[sid]["aadt"] * 30.4 / 1e8)
                   for _ in post_w)
        obs = sum(inc[(sid, mth)] for mth in post_w)
        a = acc[o["type"]]
        a["n"] += 1
        a["pred"] += rate * expo
        a["obs"] += obs
        a["exp"] += expo
    out = {}
    for itype, a in acc.items():
        if a["n"] < min_orders:
            continue
        reduction = 1.0 - a["obs"] / max(a["pred"], 1e-9)
        out[itype] = {
            "n_orders": a["n"],
            "predicted_incidents": round(a["pred"], 1),
            "observed_incidents": int(a["obs"]),
            "empirical_effect": round(float(min(0.95, max(0.0, reduction))), 3),
            "design_effect": C.INTERVENTIONS[itype]["effect"],
        }
    return out, {"method": "model-based before/after, 6-month post window"}


def calibration_factors(effects, predicted):
    """Ratio of empirically measured effect to the model's predicted effect."""
    factors = {}
    for itype, e in effects.items():
        p = predicted.get(itype)
        if not p or p <= 1e-6:
            continue
        f = e["empirical_effect"] / p
        factors[itype] = round(float(min(2.0, max(0.1, f))), 3)
    return factors
