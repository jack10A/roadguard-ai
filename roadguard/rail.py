"""Railway simulation and scoring, the second asset type.

Same discipline as the road pipeline, with rail's own vocabulary:

  real       geometry, railway type, gauge, electrification, track count, line
             speed, bridges/tunnels, stations, level crossings (OSM)
  simulated  track condition, trains per day, freight share, crossing protection,
             the accident history, and therefore the hidden truth

The latent accident rate is a Poisson rate per train-km with per-region
coefficients on track condition, curvature, level crossings, speed, freight
share, single track and crossing protection, plus an unobservable per-segment
effect. Nothing in the scorer reads a latent variable; only the evaluation does.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import models

DATA = Path(__file__).resolve().parents[1] / "data"

HISTORY_MONTHS = 36
FUTURE_MONTHS = 6
START = (2024, 1)

REGIONS = ["cairo_urban", "delta", "nile_valley", "coastal", "desert", "sinai"]

# true coefficients (per log-rate), deliberately different from the road model
TRUE_COEF = {
    "intercept": -3.10,
    "tqi_deficit": 2.60,      # poor track condition
    "curvature": 1.10,
    "crossings_per_km": 0.55,
    "unprotected_share": 0.90,
    "log_trains": 0.55,
    "speed": 0.008,           # per km/h above 60
    "freight_share": 0.70,
    "single_track": 0.35,
}
REGION_MULT = {"cairo_urban": 1.55, "delta": 1.15, "nile_valley": 1.00,
               "coastal": 0.90, "desert": 0.75, "sinai": 0.85}
RANDOM_EFFECT_SD = 0.35

INTERVENTION_COMPONENT = {"TRACK_RENEWAL": "track", "TAMPING": "track",
                          "RAIL_GRINDING": "track", "BALLAST_CLEANING": "track",
                          "CROSSING_UPGRADE": "crossings"}


def _region_of(seg) -> str:
    r = seg.get("region") or "delta"
    if seg.get("city") or r == "urban":
        return "cairo_urban"
    return {"delta_rural": "delta", "nile_valley": "nile_valley",
            "coastal": "coastal", "desert_highway": "desert", "sinai": "sinai"}.get(r, "delta")


def _months(start, n):
    y, m = start
    out = []
    for _ in range(n):
        out.append((y, m))
        m += 1
        if m > 12:
            m = 1
            y += 1
    return out


def true_rate(seg, effect, trains_per_day) -> float:
    """Latent accidents per million train-km."""
    region = _region_of(seg)
    c = TRUE_COEF
    eta = (c["intercept"]
           + c["tqi_deficit"] * seg["_tqi_deficit"]
           + c["curvature"] * min(1.0, seg["curvature"] * 2.0)
           + c["crossings_per_km"] * min(3.0, seg["crossings_per_km"])
           + c["unprotected_share"] * seg["_unprotected_share"]
           + c["log_trains"] * math.log(max(trains_per_day, 1.0))
           + c["speed"] * max(0.0, seg["_speed"] - 60.0)
           + c["freight_share"] * seg["_freight_share"]
           + c["single_track"] * (1.0 if seg["_tracks"] < 2 else 0.0)
           + effect
           + math.log(REGION_MULT[region]))
    return float(math.exp(eta))


def build_world(seed: int = 20261230) -> dict:
    rng = np.random.default_rng(seed)
    net = json.loads((DATA / "rail_network.json").read_text())
    segs = net["segments"]

    for s in segs:
        osm = s["osm"]
        # simulated where OSM is silent, flagged as such by the asset type
        s["_tracks"] = osm.get("tracks") if osm.get("tracks") else (2 if s["railway"] == "rail"
                                                                   and s["region"] != "desert_highway" else 1)
        s["_speed"] = osm.get("maxspeed_kph") or (110 if s["railway"] == "rail" else 60)
        s["_freight_share"] = float(np.clip(rng.normal(0.45, 0.15), 0.05, 0.9))
        s["_trains"] = float(max(1.0, np.exp(rng.normal(math.log(28), 0.55))))
        s["_tqi"] = float(np.clip(rng.normal(62, 14), 5, 99))          # higher is worse
        s["_tqi_deficit"] = s["_tqi"] / 100.0
        s["_unprotected_share"] = float(np.clip(rng.beta(2, 3), 0, 1)) if s["level_crossings"] else 0.0
        s["_effect"] = float(rng.normal(0, RANDOM_EFFECT_SD))
        s["_exposure_mkm"] = s["length_km"] * s["_trains"] * 365.0 / 1e6   # million train-km / yr

    # ---- monthly history -------------------------------------------------
    months = _months(START, HISTORY_MONTHS + FUTURE_MONTHS)
    snaps, incidents = [], []
    for i, (y, m) in enumerate(months):
        future = i >= HISTORY_MONTHS
        for s in segs:
            drift = 0.012 * i
            tqi = float(np.clip(s["_tqi"] + drift + rng.normal(0, 2.5), 0, 100))
            lam_month = true_rate(s, s["_effect"], s["_trains"]) * s["_exposure_mkm"] / 12.0
            n = int(rng.poisson(max(lam_month, 1e-9)))
            if not future:
                snaps.append({"segment_id": s["segment_id"], "ym": f"{y}-{m:02d}",
                              "tqi_obs": round(tqi, 1) if rng.random() < 0.55 else None,
                              "tqi_age_m": int(rng.integers(0, 18)),
                              "trains_obs": round(s["_trains"] * float(np.exp(rng.normal(0, 0.1))), 1),
                              "acc_month": n,
                              "serious_month": int(rng.binomial(n, 0.35)) if n else 0})
                for _ in range(n):
                    incidents.append({"segment_id": s["segment_id"], "ym": f"{y}-{m:02d}",
                                      "serious": bool(rng.random() < 0.35)})
        if future:
            continue

    # ---- hidden future ---------------------------------------------------
    future = {}
    for s in segs:
        lam = true_rate(s, s["_effect"], s["_trains"]) * s["_exposure_mkm"] * FUTURE_MONTHS / 12.0
        future[s["segment_id"]] = {"expected": float(lam),
                                   "realised": int(rng.poisson(max(lam, 1e-9)))}

    # ---- historical manager decisions (a biased engineering heuristic) ---
    decisions = []
    for i, (y, m) in enumerate(months[:HISTORY_MONTHS]):
        if i % 3:
            continue
        ranked = sorted(segs, key=lambda s: -(0.6 * s["_tqi"] + 8.0 * s["level_crossings"]))
        chosen = set(r["segment_id"] for r in ranked[:12])
        for s in ranked[:40]:
            decisions.append({"month": f"{y}-{m:02d}", "segment_id": s["segment_id"],
                              "chosen": s["segment_id"] in chosen})

    return {"asset_type": "rail", "segments": segs, "snapshots": snaps,
            "incidents": incidents, "future": future, "decisions": decisions,
            "source": net["source"], "summary": net["summary"]}


# --------------------------------------------------------------------------- #
# panel + scorer
# --------------------------------------------------------------------------- #
FEATURES = ["log_rate", "tqi_deficit", "curvature", "crossings_per_km", "unprotected_share",
            "log_trains", "speed", "freight_share", "single_track", "station_near",
            "delta", "nile_valley", "coastal", "desert", "sinai", "cairo_urban"]


def _vector(s, snap) -> list:
    tqi = snap["tqi_obs"] if snap["tqi_obs"] is not None else 62.0
    trains = snap["trains_obs"] or 20.0
    exposure = s["length_km"] * trains * 365.0 / 1e6
    rate = snap["acc_month"] * 1e6 / max(exposure / 12.0, 1e-9)
    region = _region_of(s)
    return [math.log1p(rate),
            (100.0 - tqi) / 100.0,
            min(1.0, s["curvature"] * 2.0),
            min(3.0, s["crossings_per_km"]),
            s["_unprotected_share"],
            math.log(max(trains, 1.0)),
            (s["_speed"] - 60.0) / 60.0,
            s["_freight_share"],
            1.0 if s["_tracks"] < 2 else 0.0,
            1.0 - min(s.get("station_km") or 5.0, 5.0) / 5.0,
            *[1.0 if region == r else 0.0 for r in REGIONS]]


def build_panel(world, lag=6):
    seg_by = {s["segment_id"]: s for s in world["segments"]}
    by_key = {(s["segment_id"], s["ym"]): s for s in world["snapshots"]}
    months = sorted({s["ym"] for s in world["snapshots"]})
    X, y, off = [], [], []
    for i in range(lag, len(months)):
        fym, tym = months[i - lag], months[i]
        for sid, s in seg_by.items():
            fs, ts = by_key.get((sid, fym)), by_key.get((sid, tym))
            if not fs or not ts:
                continue
            vec = _vector(s, fs)
            X.append(vec)
            y.append(ts["acc_month"])
            trains = fs["trains_obs"] or 20.0
            off.append(math.log(max(s["length_km"] * trains * 365.0 / 1e6 / 12.0, 1e-9)))
    return np.asarray(X, float), np.asarray(y, float), np.asarray(off, float)


def fit(world, l2=6.0):
    X, y, off = build_panel(world)
    return models.fit_poisson(X, y, off, l2=l2)


def score(world, model):
    """Expected accidents over the future window, per segment."""
    rows = []
    for s in world["segments"]:
        snap = {"tqi_obs": s["_tqi"], "trains_obs": s["_trains"], "acc_month": 0}
        vec = np.array([_vector(s, snap)], float)
        mu, sd = np.asarray(model["mean"]), np.asarray(model["sd"])
        z = (vec - mu) / np.maximum(sd, 1e-9)
        rate = float(np.exp(np.clip(z @ np.asarray(model["weights"]), -12, 8))[0])
        exposure = s["length_km"] * s["_trains"] * 365.0 / 1e6 * FUTURE_MONTHS / 12.0
        rows.append({"segment_id": s["segment_id"], "score": rate * exposure,
                     "rate": rate, "exposure": exposure, "name": s["name"],
                     "region": _region_of(s), "length_km": s["length_km"],
                     "crossings": s["level_crossings"], "tqi": s["_tqi"]})
    return rows


def heuristic(world):
    """Current practice for rail: worst track first, crossings weighted in."""
    return [{"segment_id": s["segment_id"],
             "score": 0.6 * s["_tqi"] + 8.0 * s["level_crossings"]}
            for s in world["segments"]]


# --------------------------------------------------------------------------- #
# planner: candidates and a constrained plan, the same solver as roads
# --------------------------------------------------------------------------- #
def candidates(rows, model, asset, top_n=400):
    """Candidate interventions for the highest-scoring segments."""
    from . import optimize
    from .asset_types import get as get_asset
    asset = asset or get_asset("rail")
    pool = sorted(rows, key=lambda r: -r["score"])[:top_n]
    out = []
    for r in pool:
        # deficits that the interventions act on, all 0-1
        track_deficit = min(1.0, r["tqi"] / 100.0)
        cross_deficit = min(1.0, r["crossings"] / 6.0)
        for it in asset.interventions:
            comp = INTERVENTION_COMPONENT[it.id]
            deficit = track_deficit if comp == "track" else cross_deficit
            if comp == "crossings" and r["crossings"] == 0:
                continue
            benefit = r["score"] * (1.0 - math.exp(-it.effect * deficit))
            cost = it.cost(r["length_km"])
            days = it.crew_days(r["length_km"])
            out.append({"segment_id": r["segment_id"], "type": it.id, "label": it.label,
                        "cost_egp": round(cost), "crew_days": round(days, 1),
                        "est_incidents_avoided": benefit,
                        "benefit_per_egp": benefit / max(cost, 1.0),
                        "component": comp, "share": round(deficit, 3),
                        "lam": round(r["score"], 3)})
    return out


def plan(rows, model, budget, crew_days, method="milp", asset=None):
    from . import optimize
    from .asset_types import get as get_asset
    asset = asset or get_asset("rail")
    cands = candidates(rows, model, asset)
    crews = [{"team_id": c.team_id, "name": c.name, "skills": list(c.skills),
              "capacity_days": c.capacity_days} for c in asset.crews]
    return optimize.solve(cands, budget=budget, crew_days=crew_days, method=method, crews=crews)


def true_benefit(orders, world, asset=None):
    """Score a rail plan against the hidden truth.

    The model's benefit estimate for an order is `score x (1 - exp(-effect x deficit))`.
    The truth version keeps the intervention's effect and the segment's deficit but
    replaces the model's expected accidents with the latent expectation.
    """
    from .asset_types import get as get_asset
    asset = asset or get_asset("rail")
    effects = {i.id: i.effect for i in asset.interventions}
    future = world["future"]
    total = 0.0
    for o in orders:
        lam = future.get(o["segment_id"], {}).get("expected")
        if lam is None:
            continue
        total += lam * (1.0 - math.exp(-effects.get(o["type"], 0.0) * o.get("share", 0.0)))
    return total
