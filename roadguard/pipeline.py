"""Wires the pieces together: world -> features -> models -> scores -> plans."""
from __future__ import annotations
import sys

import json
import math
from pathlib import Path

import numpy as np

from . import config as C
from . import explain as explain_mod
from . import features, models, optimize

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

MODEL_LABELS = {
    "manager": "Current practice (heuristic)",
    "deck": "Hand-tuned deck weights",
    "ltr": "Learned: learning-to-rank on decisions",
    "outcome": "Learned: outcome-calibrated (deployed)",
}


def _plain(obj):
    """Make a trained bundle JSON-serialisable (numpy scalars -> python)."""
    if isinstance(obj, dict):
        return {k: _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if hasattr(obj, "item"):
        return obj.item()
    return obj


def save_trained(trained, path=None):
    p = Path(path or DATA / "trained.json")
    p.write_text(json.dumps(_plain({k: v for k, v in trained.items() if k != "anchors"})))


def load_trained(path=None):
    p = Path(path or DATA / "trained.json")
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def load_world(path=None):
    target = Path(path or DATA / "world.json")
    if not target.exists():
        # generated and deliberately not committed: build it once, deterministically, so a
        # fresh clone can run the app and the scripts without a manual step
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "scripts" / "build_world.py")],
                       check=True, cwd=str(ROOT))
    world = json.loads(target.read_text())
    # attach the vision inspection feed when it has been produced
    vp = DATA / "vision_observations.json"
    if vp.exists():
        world["vision"] = json.loads(vp.read_text())
    return world


def train_models(world, l2=6.0):
    X, y, off, meta, anchors = models.build_panel(world)
    # keep the outcome model away from months that were treated, so the
    # condition coefficients are not biased by the work the manager ordered
    treated = _treated_keys(world)
    keep = np.array([(m["segment_id"], m["outcome_month"]) not in treated and
                     (m["segment_id"], m["feature_month"]) not in treated for m in meta])
    poisson = models.fit_poisson(X[keep], y[keep], off[keep], l2=l2)
    poisson["n_rows"] = int(keep.sum())
    poisson["excluded_treated"] = int((~keep).sum())
    ranknet = models.fit_ranknet(world, anchors, l2=l2)
    world = dict(world)
    world["_anchors"] = anchors
    from . import feedback
    effects, effect_info = feedback.estimate_effects(world, poisson)
    meta_out = {
        "feature_names": features.MODEL_FEATURES,
        "train_rows": int(keep.sum()), "l2": l2,
        "panel_rows": int(len(y)),
    }
    return {"poisson": poisson, "ranknet": ranknet, "meta": meta_out, "anchors": anchors,
            "effects": effects, "effect_info": effect_info}


def _treated_keys(world):
    treated = set()
    for o in world["orders"]:
        ym = o["completed"][:7]
        y0, m0 = int(ym[:4]), int(ym[5:7])
        for k in range(0, 13):
            m, yy = m0 - k, y0
            while m <= 0:
                m += 12
                yy -= 1
            treated.add((o["segment_id"], f"{yy}-{m:02d}"))
    return treated


def score_all(world, feat=None, trained=None, asset_type=None):
    """Score every segment with every model, on a common 0-100 priority index.

    `asset_type` is the configuration the engine runs against (see
    `roadguard.asset_types`). It defaults to roads, and with roads the numbers are
    identical to the pre-abstraction pipeline: same features, same interventions,
    same crews.
    """
    from . import asset_types
    asset = asset_type or asset_types.get("roads")
    feat = feat or features.build_features(world)
    trained = trained or train_models(world)
    rows = feat["segments"]
    names = asset.feature_names
    X = np.array([r["model_vector"] for r in rows], float)

    poisson = trained["poisson"]
    ranknet = trained["ranknet"]
    mu, sd = np.asarray(poisson["mean"]), np.asarray(poisson["sd"])
    Zp = (X - mu) / sd
    pred_month = np.exp(np.clip(Zp @ np.asarray(poisson["weights"]), -12, 8))
    Z = (X - np.asarray(ranknet["mean"])) / np.asarray(ranknet["sd"])
    ltr_raw = Z @ np.asarray(ranknet["weights"])

    manager_raw = [models.manager_policy_score(r) for r in rows]
    deck_raw = [r["deck_score"] for r in rows]

    for r, z, pm, lr, mg, dk in zip(rows, Zp, pred_month, ltr_raw, manager_raw, deck_raw):
        r["z_model"] = [float(v) for v in z]
        # Guardrail: a Poisson fit on noisy proxies extrapolates badly for the
        # most extreme segments. Bound the forecast at the segment's recent rate plus one
        # observed 12-month count (plus a floor) so the UI never shows a number
        # the history cannot support. Documented in the README.
        # The ranking keeps the model's own estimate; the displayed count and the
        # benefit figures use a bounded version so the UI never shows a forecast
        # the recent history cannot support.
        horizon_units = max(r["exposure_veh_km"] / 1e8 * optimize.HORIZON_MONTHS / 12.0, 1e-9)
        cap_incidents = 2.0 * (r["inc_12m"] / 2.0) + 2.0
        r["pred_rate_month"] = float(pm)
        r["pred_rate_display"] = min(float(pm), cap_incidents / horizon_units)
        r["pred_incidents_6m"] = round(optimize.expected_incidents(
            r.get("pred_rate_display", pm), r["exposure_veh_km"]), 3)
        r["raw"] = {"manager": float(mg), "deck": float(dk), "ltr": float(lr),
                    "outcome": float(pm), "outcome_count": float(pm) * r["exposure_veh_km"]}

    # The outcome model is trained on a rate per vehicle-km, but the decision it
    # feeds is "which segments will produce the most incidents", and exposure
    # varies more than 7x across the network. Ranking by rate alone puts low-traffic
    # segments above high-traffic ones with the same risk per vehicle. So the
    # deployed score is the expected incident count over the horizon; the rate
    # stays available as raw["outcome"] for the explanation panel.
    for key in ("manager", "deck", "ltr", "outcome", "outcome_count"):
        values = [r["raw"][key] for r in rows]
        scores = models.percentile_scores(values)
        for r, s in zip(rows, scores):
            r[f"score_{key}"] = s

    deployed = "outcome_count"
    for r in rows:
        r["score"] = r[f"score_{deployed}"]
        r["tier"] = features.tier(r["score"])
        r["intervention"] = features.recommended_intervention(r)
    for r in rows:
        r["n_segments_total"] = len(rows)
    rows.sort(key=lambda r: -r["score"])
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["asset_type"] = asset.id
    return {"rows": rows, "deployed": deployed, "trained": trained,
            "rate_p95": feat["rate_p95"], "asset_type": asset}


def payload_for(row, trained, deployed="outcome", n_segments=None, asset_type=None):
    lam = optimize.expected_incidents(row.get("pred_rate_display", row["pred_rate_month"]),
                                      row["exposure_veh_km"])
    contribs = optimize.log_contributions(row["z_model"],
                                          trained["poisson"]["weights"], features.MODEL_FEATURES)
    shares = optimize.component_shares(contribs)
    action = dict(row["intervention"])
    comp = optimize.INTERVENTION_COMPONENT[action["type"]]
    delta = optimize.component_delta(contribs, comp)
    avoided = lam * (1.0 - math.exp(-action["effect"] * delta))
    expected = {
        "incidents_avoided": round(avoided, 2),
        "horizon_months": optimize.HORIZON_MONTHS,
        "share": round(shares.get(comp, 0.0), 3),
        "lam": round(lam, 2),
    }
    return explain_mod.build_payload(row, row["score"], row["rank"],
                                     n_segments or row["n_segments_total"],
                                     row["tier"], action, expected, MODEL_LABELS[deployed],
                                     asset_type=asset_type)


PLAN_POOL = 400     # plan over the 400 highest-risk segments (the live queue)


def plan(rows, trained, budget=None, crew_days=None, method="milp", asset_type=None):
    from . import asset_types
    asset = asset_type or asset_types.get("roads")
    interventions = {i.id: {"label": i.label, "fixes": i.fixes, "effect": i.effect,
                            "cost_base": i.cost_base, "cost_per_km": i.cost_per_unit,
                            "crew_days_per_km": i.crew_days_per_unit}
                     for i in asset.interventions}
    crews = [{"team_id": c.team_id, "name": c.name, "skills": list(c.skills),
              "capacity_days": c.capacity_days} for c in asset.crews]
    weights = trained["poisson"]["weights"]
    pool = sorted(rows, key=lambda r: -r["score"])[:PLAN_POOL]
    cands = optimize.build_candidates(pool, [r.get("pred_rate_display", r["pred_rate_month"]) for r in pool],
                                      weights, asset.feature_names,
                                      effects=trained.get("effects"),
                                      interventions=interventions)
    # governance rule: cover the highest-risk segments that are actually eligible
    # for work. A segment already fixed this month has no candidate and cannot be
    # ordered again, so it must not count against the rule.
    eligible = {c["segment_id"] for c in cands}
    critical = [r["segment_id"] for r in sorted(rows, key=lambda r: -r["score"])
                if r["segment_id"] in eligible][:C.CRITICAL_COVERAGE]
    out = optimize.solve(cands, budget=budget, crew_days=crew_days, method=method,
                         critical_ids=critical, crews=crews)
    out["candidates"] = len(cands)
    out["critical_total"] = len(critical)
    return out
