"""The agent's view of the world: features, evidence, confidence.

Nothing in this module reads a latent variable. Every value comes from an
observation the operator could actually hold (an incident feed, an inspection
report, a lighting survey, the SAP maintenance record), including its
timestamps, staleness and gaps.
"""
from __future__ import annotations

import math
import statistics

import numpy as np

from . import config as C
from . import irap

# ordered feature vector used by both learned models
MODEL_FEATURES = [
    "eb_log_rate", "serious_share", "night_inc_share", "rain_inc_share",
    "pci_deficit", "log_aadt", "light_deficit", "curvature", "drain_deficit",
    "backlog_norm", "bridge",
    # highway / rural drivers, with an urban-vs-interurban interaction so the
    # model does not reuse the urban weighting on motorways
    "speed_norm", "truck_share", "junction_norm", "fog_index",
    "interurban", "iu_x_speed", "iu_x_truck", "iu_x_junction", "iu_x_light",
]

# the hand-tuned weights from the concept deck (slide 9: 26/22/18/15/10 + 9)
DECK_WEIGHTS = {
    "incident": 0.26, "pavement": 0.22, "lighting": 0.18,
    "traffic": 0.15, "maintenance": 0.10, "geometry": 0.09,
}

COMPONENT_LABELS = {
    "incident": "Incident pattern",
    "pavement": "Pavement condition",
    "lighting": "Lighting",
    "traffic": "Traffic exposure",
    "maintenance": "Maintenance history",
    "geometry": "Geometry and weather",
}


def _pct(values, q):
    return float(np.percentile(values, q)) if values else 1.0


def current_snapshot(world):
    """Latest observable snapshot per segment."""
    latest = {}
    for snap in world["snapshots"]:
        latest[snap["segment_id"]] = snap
    return latest


def build_features(world) -> dict:
    """Per-segment feature bundle as of the last snapshot (2026-12)."""
    segs = world["segments"]
    snaps = current_snapshot(world)
    n = len(segs)

    # corridor-level fallbacks for missing observations
    class_pci = {}
    class_lux = {}
    class_drain = {}
    for s in segs:
        snap = snaps[s["segment_id"]]
        if snap["pci_obs"] is not None:
            class_pci.setdefault(s["highway"], []).append(snap["pci_obs"])
        if snap["lux_obs"] is not None:
            class_lux.setdefault(s["highway"], []).append(snap["lux_obs"])
        if snap.get("drain_obs") is not None:
            class_drain.setdefault(s["highway"], []).append(snap["drain_obs"])
    global_pci = statistics.median([v for lst in class_pci.values() for v in lst] or [70])
    global_lux = statistics.median([v for lst in class_lux.values() for v in lst] or [16])
    global_drain = statistics.median([v for lst in class_drain.values() for v in lst] or [0.6])

    rows = []
    for s in segs:
        sid = s["segment_id"]
        snap = snaps[sid]
        aadt = float(snap["aadt_obs"])
        exposure = max(1.0, s["length_km"] * aadt * 365.0)     # vehicle-km / year
        inc12 = snap["inc_12m"]
        ser12 = snap["inc_serious_12m"]
        inc_rate = inc12 * 1e8 / exposure
        ser_rate = ser12 * 1e8 / exposure

        pci_missing = snap["pci_obs"] is None
        pci = snap["pci_obs"]
        if pci is None:
            pci = float(np.median(class_pci.get(s["highway"], [global_pci])))
        lux_missing = snap["lux_obs"] is None
        lux = snap["lux_obs"]
        if lux is None:
            lux = float(np.median(class_lux.get(s["highway"], [global_lux])))

        drain_missing = snap.get("drain_obs") is None
        drain = snap.get("drain_obs")
        if drain is None:
            drain = float(np.median(class_drain.get(s["highway"], [global_drain])))

        # Computer-vision inspection feed. It is a noisier observation than the
        # inspection record, so it is used where that record is missing or stale
        # rather than replacing good data (see reports/vision_report.md).
        cv = (world.get("vision") or {}).get(sid)
        used_cv = []
        if cv and (pci_missing or snap["pci_age_m"] > 12):
            pci = float(cv["pci_cv"])
            pci_missing = False
            used_cv.append("pavement_condition")
        if cv and (lux_missing or snap["lux_age_m"] > 12):
            lux = 22.0 if cv["lighting"] == "LIT" else 6.0
            lux_missing = False
            used_cv.append("lit")

        pci_age = snap["pci_age_m"]
        lux_age = snap["lux_age_m"]
        night_share = (snap["night_inc_12m"] / inc12) if inc12 else 0.33
        rain_share = (snap["rain_inc_12m"] / inc12) if inc12 else 0.10
        backlog = float(snap["backlog_months"])

        rows.append({
            "segment_id": sid,
            "name": s["name"], "name_en": s["name_en"],
            "district": s["district"], "highway": s["highway"],
            "length_km": s["length_km"], "lanes": s["lanes"],
            "maxspeed_kph": s.get("speed_kph", 60), "speed_kph": s.get("speed_kph", 60), "bridge": s["bridge"],
            "km_start": s["km_start"], "km_end": s["km_end"],
            "lat": s["lat"], "lon": s["lon"], "geometry": s["geometry"],
            "aadt": aadt, "exposure_veh_km": exposure,
            "inc_12m": inc12, "inc_24m": snap["inc_24m"],
            "serious_12m": ser12,
            "inc_rate_100m": round(inc_rate, 2),
            "serious_rate_100m": round(ser_rate, 3),
            "serious_share": round(ser12 / inc12, 3) if inc12 else 0.0,
            "eb_rate_100m": round(empirical_bayes_rate(inc12, exposure), 3),
            "night_inc_share": round(night_share, 3),
            "rain_inc_share": round(rain_share, 3),
            "pci": pci, "pci_age_m": pci_age, "pci_missing": pci_missing,
            "lux": lux, "lux_age_m": lux_age, "lux_missing": lux_missing,
            "curvature": s["curvature"], "backlog_months": backlog,
            "region": s["region"], "city": s.get("city"),
            "speed_kph": s["speed_kph"], "lanes": s["lanes"],
            "truck_share": s["truck_share"],
            "junction_density": s["junction_density"],
            "fog_index": s["fog_index"],
            "lit": s["lit"],
            "provenance": _provenance(s, used_cv),
            "pci_source": ("Inspection camera, vision model (synthetic images)"
                           if "pavement_condition" in used_cv else
                           "Road inspection report" + (" (imputed)" if pci_missing else "")),
            "lux_source": ("Inspection camera, vision model (synthetic images)"
                           if "lit" in used_cv else
                           "Street lighting survey" + (" (imputed - no survey on record)" if lux_missing else "")),
            "irap": irap.star_rating(s),
            "vision": cv,
            "drainage": drain, "drain_missing": drain_missing,
            "surface_age_m": snap["surface_age_m"],
            "last_inspection": _months_ago(pci_age),
            "last_light_survey": _months_ago(lux_age),
            "snapshot_month": snap["ym"],
        })

    # normalisation anchors computed from the fleet (not from ground truth)
    rate_p95 = max(_pct([r["inc_rate_100m"] for r in rows], 95), 1e-6)
    ser_p95 = max(_pct([r["serious_rate_100m"] for r in rows], 95), 1e-6)

    for r in rows:
        r["components"] = _components(r, rate_p95, ser_p95)
        r["deck_score"] = round(sum(DECK_WEIGHTS[k] * r["components"][k]["points"]
                                    for k in DECK_WEIGHTS), 1)
        r["confidence"] = _confidence(r)
        r["model_vector"] = _vector(r)
        r["evidence"] = _evidence(r)
        r["stars"] = r["irap"]["stars"]
        r["missing_data"] = [m for m, flag in
                             (("lighting survey", r["lux_missing"]),
                              ("pavement inspection", r["pci_missing"]),
                              ("drainage survey", r["drain_missing"]),
                              ("inspection older than 12 months", r["pci_age_m"] > 12),
                              ("lighting survey older than 12 months", r["lux_age_m"] > 12)) if flag]
    return {"segments": rows, "rate_p95": rate_p95, "ser_p95": ser_p95, "n": n}


def empirical_bayes_rate(count, exposure, prior_per_100m=8.0, strength=2.5):
    """Shrunk incident rate - the standard road-safety fix for regression to the mean.

    A segment with 2 incidents over a short exposure should not out-rank a
    segment with 9 incidents over a long one. The gamma prior pulls noisy rates
    back toward the fleet average.
    """
    exposure_units = max(exposure, 1.0) / 1e8
    return (count + strength * prior_per_100m) / (exposure_units + strength)


def _months_ago(age_m):
    import datetime as dt
    d = dt.date(2026, 12, 30) - dt.timedelta(days=int(round(age_m * 30.4)))
    return d.isoformat()


def _components(r, rate_p95, ser_p95):
    inc = 100.0 * min(1.0, 0.75 * r["inc_rate_100m"] / rate_p95
                      + 0.25 * r["serious_rate_100m"] / ser_p95)
    pave = float(np.clip(100 - r["pci"], 0, 100))
    light = float(np.clip(100 * (1 - r["lux"] / 28.0), 0, 100))
    traffic = float(np.clip(100 * math.log(max(r["aadt"], 2000) / 8000) /
                            math.log(100_000 / 8000), 0, 100))
    maint = float(np.clip(100 * r["backlog_months"] / 24.0, 0, 100))
    geom = float(np.clip(100 * (0.45 * r["curvature"] +
                                0.35 * (1 - r["drainage"]) +
                                0.20 * min(1.0, r["rain_inc_share"] / 0.35)), 0, 100))
    pts = {"incident": inc, "pavement": pave, "lighting": light,
           "traffic": traffic, "maintenance": maint, "geometry": geom}
    return {k: {"points": round(v, 1), "weight": DECK_WEIGHTS[k],
                "contribution": round(v * DECK_WEIGHTS[k], 1),
                "label": COMPONENT_LABELS[k]} for k, v in pts.items()}


def _confidence(r):
    """Confidence reflects data completeness and freshness, not model certainty."""
    c = 1.0
    if r["lux_missing"]:
        c -= 0.18
    if r["drain_missing"]:
        c -= 0.10
    if r["pci_missing"]:
        c -= 0.22
    if r["pci_age_m"] > 12:
        c -= 0.12
    if r["lux_age_m"] > 12:
        c -= 0.08
    if r["inc_12m"] < 3:
        c -= 0.08
    return round(max(0.25, c), 2)


def _vector(r):
    return [
        math.log1p(r["eb_rate_100m"]),
        r["serious_share"],
        r["night_inc_share"],
        r["rain_inc_share"],
        (100.0 - r["pci"]) / 100.0,
        math.log(max(r["aadt"], 2000) / 20_000),
        max(0.0, 1.0 - r["lux"] / 28.0),
        r["curvature"],
        1.0 - r["drainage"],
        min(1.0, r["backlog_months"] / 24.0),
        1.0 if r["bridge"] else 0.0,
        speed_norm(r),
        r["truck_share"],
        junction_norm(r),
        r["fog_index"],
        0.0 if r["region"] == "urban" else 1.0,
        0.0 if r["region"] == "urban" else speed_norm(r),
        0.0 if r["region"] == "urban" else r["truck_share"],
        0.0 if r["region"] == "urban" else junction_norm(r),
        0.0 if r["region"] == "urban" else max(0.0, 1.0 - r["lux"] / 28.0),
    ]


def _provenance(seg, used_cv):
    """Per-field real/simulated labels, corrected for the source actually used."""
    prov = dict(seg.get("provenance", {}))
    for field in ("pavement_condition", "lit"):
        if field in used_cv:
            prov[field] = "cv-model (synthetic images)"
        elif "cv-model" in str(prov.get(field, "")):
            prov[field] = "simulated inspection" if field == "pavement_condition" else "simulated"
    return prov


def speed_norm(r):
    return (r["speed_kph"] - 60.0) / 60.0


def junction_norm(r):
    return min(1.0, r["junction_density"] / 3.0)


def _evidence(r):
    """Evidence links shown in the UI: value, unit, source and timestamp."""
    return [
        {"signal": "Reported incidents, last 12 months", "value": r["inc_12m"],
         "unit": "incidents", "source": "Traffic police incident feed",
         "as_of": "2026-12-30", "segment_scope": "segment"},
        {"signal": "Serious or fatal incidents, last 12 months", "value": r["serious_12m"],
         "unit": "incidents", "source": "Traffic police incident feed",
         "as_of": "2026-12-30", "segment_scope": "segment"},
        {"signal": "Incident rate", "value": r["inc_rate_100m"],
         "unit": "per 100M vehicle-km", "source": "Derived from incident feed and AADT",
         "as_of": "2026-12-30", "segment_scope": "segment"},
        {"signal": "Pavement condition index", "value": r["pci"],
         "unit": "PCI 0-100", "source": r.get("pci_source", "Road inspection report"),
         "as_of": r["last_inspection"], "segment_scope": "segment"},
        {"signal": "Night-time illuminance", "value": r["lux"],
         "unit": "lux", "source": r.get("lux_source", "Street lighting survey"),
         "as_of": r["last_light_survey"], "segment_scope": "segment"},
        {"signal": "Traffic volume (AADT)", "value": int(r["aadt"]),
         "unit": "vehicles/day", "source": "Traffic count station",
         "as_of": "2026-12-30", "segment_scope": "segment"},
        {"signal": "Months since last maintenance", "value": round(r["backlog_months"], 1),
         "unit": "months", "source": "SAP maintenance history",
         "as_of": "2026-12-30", "segment_scope": "segment"},
        {"signal": "Alignment curvature", "value": r["curvature"],
         "unit": "0-1 index", "source": "Road geometry (OpenStreetMap)",
         "as_of": "static", "segment_scope": "segment"},
    ]


def tier(score):
    """Priority index is a percentile of predicted risk within the network."""
    if score >= 90:
        return "CRITICAL"
    if score >= 75:
        return "HIGH"
    if score >= 50:
        return "MEDIUM"
    return "LOW"


def recommended_intervention(r):
    """Pick the intervention that attacks the largest weighted contribution."""
    comps = r["components"]
    drivers = {
        "pavement": comps["pavement"]["contribution"],
        "lighting": comps["lighting"]["contribution"],
        "drainage": comps["geometry"]["contribution"] * 0.45 + comps["incident"]["contribution"] * 0.1,
        "geometry": comps["geometry"]["contribution"] * 0.55,
    }
    mapping = {"pavement": "RESURFACE", "lighting": "LIGHTING",
               "drainage": "DRAINAGE", "geometry": "SIGNAGE"}
    # a cheap patch is preferred when the pavement deficit is mild
    if r["pci"] > 62 and drivers["pavement"] > 0:
        mapping["pavement"] = "PATCH"
    driver = max(drivers, key=drivers.get)
    itype = mapping[driver]
    spec = C.INTERVENTIONS[itype]
    cost = spec["cost_base"] + spec["cost_per_km"] * r["length_km"]
    days = spec["crew_days_per_km"] * r["length_km"] + 0.5
    teams = [c for c in C.CREWS if itype in c["skills"]]
    return {
        "type": itype, "label": spec["label"], "driver": driver,
        "cost_egp": round(cost), "crew_days": round(days, 1),
        "duration_days": spec["duration_days"],
        "effect": spec["effect"], "fixes": spec["fixes"],
        "team_id": teams[0]["team_id"] if teams else C.CREWS[0]["team_id"],
        "team_name": teams[0]["name"] if teams else C.CREWS[0]["name"],
    }
