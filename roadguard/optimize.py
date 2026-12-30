"""Constrained maintenance-plan optimisation.

Ranking answers "what is worst?". The planner answers "what do we actually
fix, given a budget, crew-days and team skills?" - a 0/1 knapsack-style
selection solved exactly with scipy's HiGHS MILP solver, and compared against
greedy and naive top-k selection.

Benefit of an order = expected incidents avoided over the planning horizon.
Expected incidents come from the deployed risk model (or, for the oracle
bound, from the hidden ground truth).
"""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

from . import config as C

HORIZON_MONTHS = 6

# which model feature drives which intervention family
FEATURE_COMPONENT = {
    "pci_deficit": "pavement",
    "light_deficit": "lighting",
    "curvature": "geometry",
    "drain_deficit": "drainage",
    "backlog_norm": "maintenance",
    "eb_log_rate": "history",
    "serious_share": "history",
    "night_inc_share": "history",
    "rain_inc_share": "drainage",
    "log_aadt": "traffic",
    "bridge": "geometry",
}
INTERVENTION_COMPONENT = {"RESURFACE": "pavement", "PATCH": "pavement", "LIGHTING": "lighting",
                          "DRAINAGE": "drainage", "SIGNAGE": "geometry"}


def log_contributions(z_vector, weights, feature_names):
    """Per-feature contribution to log risk (standardised weight * standardised value)."""
    return {name: float(w * z) for name, w, z in zip(feature_names, weights, z_vector)}


def component_delta(contribs, component):
    """Log-risk removed by fixing one component completely (>=0)."""
    return max(0.0, sum(v for k, v in contribs.items()
                        if FEATURE_COMPONENT.get(k, "other") == component))


def component_shares(contribs):
    """Share of the positive log-risk attributable to each component."""
    comp = {}
    for name, val in contribs.items():
        c = FEATURE_COMPONENT.get(name, "other")
        comp[c] = comp.get(c, 0.0) + val
    pos = {k: max(0.0, v) for k, v in comp.items()}
    total = sum(pos.values()) or 1.0
    return {k: v / total for k, v in pos.items()}


def expected_incidents(rate_100m_monthly, exposure_veh_km, horizon_months=HORIZON_MONTHS):
    """Expected incidents over the horizon from a rate per 100M veh-km."""
    return rate_100m_monthly * (exposure_veh_km / 1e8) * (horizon_months / 12.0)


def build_candidates(rows, rates, weights, feature_names, max_types=2, effects=None,
                     interventions=None):
    """Every (segment, intervention) pair worth considering, with its benefit.

    `effects` holds the closed-loop, empirically measured reduction per
    intervention type (feedback.py). Without evidence for a type the planner
    falls back to a discounted design effect and flags it.
    """
    effects = effects or {}
    cands = []
    for row, rate in zip(rows, rates):
        lam = expected_incidents(rate, row["exposure_veh_km"])
        contribs = log_contributions(row["z_model"], weights, feature_names)
        shares = component_shares(contribs)
        options = []
        for itype, spec in (interventions or C.INTERVENTIONS).items():
            comp = INTERVENTION_COMPONENT[itype]
            share = shares.get(comp, 0.0)
            # fixing a component removes its log-risk contribution; the risk
            # itself falls by that factor, so the avoided incidents are
            # lam * (1 - exp(-effect * contribution))
            delta = component_delta(contribs, comp)
            measured = effects.get(itype)
            if measured:
                reduction = measured["empirical_effect"]
                evidence = "measured"
            else:
                reduction = 0.5 * spec["effect"] * (1.0 - math.exp(-delta)) / max(1e-9, delta) * delta
                reduction = min(0.5 * spec["effect"], reduction)
                evidence = "no-evidence"
            benefit = lam * reduction
            cost = spec["cost_base"] + spec["cost_per_km"] * row["length_km"]
            days = spec["crew_days_per_km"] * row["length_km"] + 0.5
            options.append({
                "segment_id": row["segment_id"], "type": itype, "label": spec["label"],
                "cost_egp": round(cost), "crew_days": round(days, 1),
                "est_incidents_avoided": round(benefit, 4),
                "rank_score": row["score"],
                "benefit_per_egp": benefit / cost,
                "component": comp, "share": round(share, 3),
                "lam": round(lam, 3), "reduction": round(reduction, 3),
                "evidence": evidence,
            })
        options.sort(key=lambda o: -o["benefit_per_egp"])
        cands.extend(options[:max_types])
    return cands


def solve(cands, budget=None, crew_days=None, crews=None, critical_ids=(), method="milp",
          per_team_cap=None, coverage_n=None):
    """Select orders. method: 'milp' | 'greedy' | 'topk'."""
    budget = C.DEFAULT_BUDGET_EGP if budget is None else budget
    crew_days = C.DEFAULT_CREW_DAYS if crew_days is None else crew_days
    crews = crews or C.CREWS
    # crew capacity must scale with the crew-days the planner is given, otherwise
    # the three demo crews cap a national plan at ~70 days regardless of budget
    base = sum(c["capacity_days"] for c in crews)
    if per_team_cap is None and crew_days > base:
        k = crew_days / base
        per_team_cap = {c["team_id"]: c["capacity_days"] * k for c in crews}
    if method == "greedy":
        return _greedy(cands, budget, crew_days, crews, critical_ids, per_team_cap)
    if method == "topk":
        return _greedy(cands, budget, crew_days, crews, critical_ids, per_team_cap,
                       force_by_benefit_only=True)
    if method == "ranked":
        return _ranked(cands, budget, crew_days, crews, critical_ids, per_team_cap)
    return _milp(cands, budget, crew_days, crews, critical_ids, per_team_cap, coverage_n)


def _team_for(itype, crews, load):
    """Assign the least-loaded crew that has the skill."""
    skilled = [c for c in crews if itype in c["skills"]]
    if not skilled:
        skilled = crews
    return min(skilled, key=lambda c: load.get(c["team_id"], 0) / max(c["capacity_days"], 1))


def _greedy(cands, budget, crew_days, crews, critical_ids, per_team_cap, force_by_benefit_only=False):
    load = {c["team_id"]: 0.0 for c in crews}
    used = {"budget": 0.0, "days": 0.0}
    chosen, seen_seg = [], set()
    ordered = sorted(cands, key=lambda c: (-c["est_incidents_avoided"] if force_by_benefit_only
                                           else -c["benefit_per_egp"]))
    for c in ordered:
        if c["segment_id"] in seen_seg:
            continue
        if used["budget"] + c["cost_egp"] > budget:
            continue
        if used["days"] + c["crew_days"] > crew_days:
            continue
        team = _team_for(c["type"], crews, load)
        cap = per_team_cap.get(team["team_id"], team["capacity_days"]) if per_team_cap else team["capacity_days"]
        if load[team["team_id"]] + c["crew_days"] > cap:
            continue
        rec = dict(c)
        rec["team_id"] = team["team_id"]
        rec["team_name"] = team["name"]
        chosen.append(rec)
        seen_seg.add(c["segment_id"])
        load[team["team_id"]] += c["crew_days"]
        used["budget"] += c["cost_egp"]
        used["days"] += c["crew_days"]
    return _summary(chosen, used, budget, crew_days, critical_ids)


def _ranked(cands, budget, crew_days, crews, critical_ids, per_team_cap=None):
    """Baseline: fix the highest-scoring segments in rank order.

    This is what a team does when it has a risk score but no planner - it
    ignores cost, crew days and the size of the expected effect.
    """
    load = {c["team_id"]: 0.0 for c in crews}
    used = {"budget": 0.0, "days": 0.0}
    chosen, seen = [], set()
    for c in sorted(cands, key=lambda c: -c["rank_score"]):
        if c["segment_id"] in seen:
            continue
        if used["budget"] + c["cost_egp"] > budget or used["days"] + c["crew_days"] > crew_days:
            continue
        team = _team_for(c["type"], crews, load)
        cap = (per_team_cap or {}).get(team["team_id"], team["capacity_days"])
        if load[team["team_id"]] + c["crew_days"] > cap:
            continue
        rec = dict(c)
        rec["team_id"], rec["team_name"] = team["team_id"], team["name"]
        chosen.append(rec)
        seen.add(c["segment_id"])
        load[team["team_id"]] += c["crew_days"]
        used["budget"] += c["cost_egp"]
        used["days"] += c["crew_days"]
    return _summary(chosen, used, budget, crew_days, critical_ids)


def _milp(cands, budget, crew_days, crews, critical_ids, per_team_cap, coverage_n=None):
    n = len(cands)
    if n == 0:
        return _summary([], {"budget": 0, "days": 0}, budget, crew_days, critical_ids)
    benefit = np.array([c["est_incidents_avoided"] for c in cands])
    cost = np.array([c["cost_egp"] for c in cands], float)
    days = np.array([c["crew_days"] for c in cands], float)
    segs = sorted({c["segment_id"] for c in cands})
    seg_index = {s: i for i, s in enumerate(segs)}
    seg_rows = np.zeros((len(segs), n))
    for j, c in enumerate(cands):
        seg_rows[seg_index[c["segment_id"]], j] = 1.0

    cons = [LinearConstraint(cost, -np.inf, budget),
            LinearConstraint(days, -np.inf, crew_days),
            LinearConstraint(seg_rows, -np.inf, 1.0)]
    # crew skill capacity: an order can only go to a crew that has the skill,
    # so cap the days of each skill family
    for team in crews:
        mask = np.array([1.0 if c["type"] in team["skills"] else 0.0 for c in cands])
        cap = (per_team_cap or {}).get(team["team_id"], team["capacity_days"])
        if mask.sum() > 0:
            cons.append(LinearConstraint(mask * days, -np.inf, cap))
    crit = [seg_index[s] for s in critical_ids if s in seg_index]
    # Governance rule: cover the highest-risk eligible segments. When the budget
    # cannot pay for all of them the plan must say so, not quietly skip them, so
    # the coverage target is relaxed one segment at a time until the model solves.
    k_want = min(len(crit), coverage_n or C.CRITICAL_COVERAGE) if crit else 0
    row = seg_rows[crit].sum(0) if crit else None
    res = None
    k_used = 0
    for k in range(k_want, -1, -1):
        cons_k = cons + ([LinearConstraint(row, k, np.inf)] if crit and k else [])
        res = milp(c=-benefit, constraints=cons_k, integrality=np.ones(n),
                   bounds=Bounds(0, 1), options={"time_limit": 30, "mip_rel_gap": 1e-4})
        if res.x is not None:
            k_used = k
            break
    if res is None or res.x is None:
        return _greedy(cands, budget, crew_days, crews, critical_ids, per_team_cap)
    coverage_shortfall = max(0, k_want - k_used)
    chosen, load = [], {t["team_id"]: 0.0 for t in crews}
    for j, x in enumerate(res.x):
        if x > 0.5:
            c = dict(cands[j])
            team = _team_for(c["type"], crews, load)
            c["team_id"], c["team_name"] = team["team_id"], team["name"]
            load[team["team_id"]] += c["crew_days"]
            chosen.append(c)
    used = {"budget": float(sum(c["cost_egp"] for c in chosen)),
            "days": float(sum(c["crew_days"] for c in chosen))}
    out = _summary(chosen, used, budget, crew_days, critical_ids)
    out["solver"] = {"status": str(res.status), "objective": float(-res.fun) if res.fun is not None else None}
    out["coverage_target"] = k_want
    out["coverage_shortfall"] = coverage_shortfall
    return out


def _summary(chosen, used, budget, crew_days, critical_ids):
    benefit = float(sum(c["est_incidents_avoided"] for c in chosen))
    return {
        "orders": sorted(chosen, key=lambda c: -c["est_incidents_avoided"]),
        "n_orders": len(chosen),
        "budget_used": round(used["budget"]),
        "budget": budget,
        "crew_days_used": round(used["days"], 1),
        "crew_days": crew_days,
        "est_incidents_avoided": round(benefit, 2),
        "critical_covered": sum(1 for c in chosen if c["segment_id"] in set(critical_ids)),
        "cost_per_incident_avoided": round(used["budget"] / benefit, 0) if benefit > 0 else None,
    }


def true_benefit(selection, world, true_coef, feature_names=None):
    """Re-score a plan against the hidden ground truth (used by the evaluator)."""
    from . import sim
    segs = {s["segment_id"]: s for s in world["segments"]}
    total = 0.0
    for c in selection:
        s = segs[c["segment_id"]]
        lam = sim.true_rate(s, s["random_effect"], 1)
        # expected incidents over the horizon
        lam_h = lam * HORIZON_MONTHS / 12.0
        contribs = {
            "pavement": true_coef["pci_deficit"] * (100 - s["pci"]),
            "lighting": true_coef["light_deficit"] * (1 - s["lux"] / 28),
            "geometry": true_coef["curvature"] * s["curvature"] + true_coef["bridge"] * (1 if s["bridge"] else 0),
            "drainage": true_coef["drain_deficit"] * (1 - s["drainage"]),
            "maintenance": true_coef["backlog"] * min(24.0, max(0.0, s["backlog_months"])),
        }
        delta = max(0.0, contribs.get(INTERVENTION_COMPONENT[c["type"]], 0.0))
        total += lam_h * (1.0 - math.exp(-C.INTERVENTIONS[c["type"]]["effect"] * delta))
    return total
