"""Hidden-ground-truth simulation for RoadGuard AI.

Generates a 36-month maintenance history over the real OSM road network:
  * latent segment condition (pavement, lighting, drainage, backlog)
  * incidents drawn from a latent Poisson rate the scoring agent never sees
  * a manager who approves work every month from a *biased, noisy* heuristic
  * SAP maintenance orders, materials and crew allocation for that history

The agent only ever sees noisy observations (see features.py).
"""
from __future__ import annotations

import json
import math
import random
from datetime import date
from pathlib import Path

import numpy as np

from . import config as C

DATA = Path(__file__).resolve().parents[1] / "data"


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _months(start, end):
    y, m = start
    out = []
    while (y, m) <= end:
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _month_date(ym, day=1):
    return date(ym[0], ym[1], day)


def _sigmoid(x):
    return 1.0 / (1.0 + math.exp(-x))


def curvature_of(geometry) -> float:
    """Sinuosity-derived curvature 0..1 from the real OSM polyline."""
    if len(geometry) < 3:
        return 0.0
    lat0 = sum(p[0] for p in geometry) / len(geometry)
    km_per_deg_lat = 110.57
    km_per_deg_lon = 111.32 * math.cos(math.radians(lat0))
    path = 0.0
    for (la1, lo1), (la2, lo2) in zip(geometry, geometry[1:]):
        dy = (la2 - la1) * km_per_deg_lat
        dx = (lo2 - lo1) * km_per_deg_lon
        path += math.hypot(dx, dy)
    a = geometry[0]
    b = geometry[-1]
    straight = math.hypot((b[0] - a[0]) * km_per_deg_lat, (b[1] - a[1]) * km_per_deg_lon)
    sinuosity = path / max(straight, 0.05)
    # map sinuosity 1.0..1.6 to 0..1
    return float(min(1.0, max(0.0, (sinuosity - 1.0) / 0.6)))


def true_rate(seg, rng_effect: float, month: int) -> float:
    """Expected incidents per year under the latent model (the ground truth).

    Coefficients are region-specific: a desert highway is driven by speed and
    truck share, an urban segment by lighting and maintenance backlog.
    """
    b = C.TRUE_COEF_BY_REGION.get(seg.get("region", "urban"), C.TRUE_COEF_BY_REGION["urban"])
    x = {
        "pci_deficit": 100.0 - seg["pci"],
        "log_aadt": math.log(max(seg["aadt"], 2000) / 20_000.0),
        "light_deficit": 1.0 - seg["lux"] / 28.0,
        "curvature": seg["curvature"],
        "drain_deficit": 1.0 - seg["drainage"],
        "night_share": (seg["night_share"] - 0.30) / 0.30,
        "backlog": min(24.0, max(0.0, seg["backlog_months"])),
        "bridge": 1.0 if seg["bridge"] else 0.0,
        "speed_norm": (seg.get("speed_kph", 60) - 60.0) / 60.0,
        "truck_share": seg.get("truck_share", 0.10),
        "junction_norm": min(1.0, seg.get("junction_density", 1.0) / 3.0),
        "fog_index": seg.get("fog_index", 0.15),
    }
    lin = (b["intercept"] + sum(b[k] * v for k, v in x.items()) + rng_effect
           + float(seg.get("unmeasured_effect", 0.0)))
    return math.exp(lin) * C.SEASONALITY.get(month, 1.0)


# --------------------------------------------------------------------------- #
# world generation
# --------------------------------------------------------------------------- #
def build_world(seed: int = 20261230, network_file: str = "network_national.json") -> dict:
    rng = random.Random(seed)
    nprng = np.random.default_rng(seed)
    path = DATA / network_file
    if not path.exists():
        path = DATA / "network.json"
    network = json.loads(path.read_text())
    segments = []

    for raw in network["segments"]:
        cls = raw["highway"]
        region = raw.get("region", "urban")
        prof = C.REGION_PROFILES.get(region, C.REGION_PROFILES["urban"])
        osm = raw.get("osm", {})
        class_mult = {"motorway": 1.45, "trunk": 1.0, "primary": 0.75}.get(cls, 1.0)

        # --- real OSM attributes where present, simulated otherwise ---
        speed_osm = osm.get("maxspeed_kph") or raw.get("maxspeed_kph")
        speed_kph = float(speed_osm) if speed_osm else float(prof["speed"] + nprng.normal(0, 5))
        lanes_osm = osm.get("lanes") or raw.get("lanes")
        lanes = int(lanes_osm) if lanes_osm else (3 if cls == "motorway" else 2)
        lit_tag = osm.get("lit")
        lit_frac = (0.92 if lit_tag == "yes" else 0.06) if lit_tag in ("yes", "no") else prof["lit_p"]
        is_lit = rng.random() < lit_frac

        seg = {
            "segment_id": raw["segment_id"],
            "osm_way_id": raw["osm_way_id"],
            "name": raw["name"],
            "name_en": raw.get("name_en", ""),
            "ref": raw.get("ref", ""),
            "region": region,
            "city": raw.get("city"),
            "district": raw.get("city") or region.replace("_", " ").title(),
            "highway": cls,
            "lanes": lanes,
            "speed_kph": round(speed_kph),
            "bridge": bool(osm.get("bridge", raw.get("bridge", False))),
            "tunnel": bool(osm.get("tunnel", raw.get("tunnel", False))),
            "oneway": bool(osm.get("oneway", raw.get("oneway", False))),
            "km_start": raw["km_start"], "km_end": raw["km_end"],
            "length_km": raw["length_km"],
            "lat": raw["lat"], "lon": raw["lon"], "geometry": raw["geometry"],
            "curvature": raw["curvature"] if raw.get("curvature") is not None
                         else round(curvature_of(raw["geometry"]), 3),
            # --- latent state (hidden from the agent) ---
            "pci": float(np.clip(nprng.normal(*prof["pci"]), 22, 97)),
            "lux": float(np.clip(nprng.normal(23, 5) if is_lit else nprng.normal(6.5, 3.5), 1.2, 30)),
            "lit": is_lit,
            "aadt": float(max(3_000, nprng.lognormal(math.log(prof["aadt"] * class_mult), 0.30))),
            "truck_share": float(np.clip(nprng.normal(*prof["truck"]), 0.02, 0.60)),
            "junction_density": float(max(0.0, nprng.normal(*prof["junction"]))),
            "fog_index": float(np.clip(nprng.normal(*prof["fog"]), 0.0, 1.0)),
            "drainage": float(np.clip(nprng.beta(2.6, 2.0), 0.05, 0.98)),
            "night_share": float(np.clip(nprng.normal(0.34 if region != "urban" else 0.29, 0.08), 0.14, 0.62)),
            "backlog_months": float(max(0.0, nprng.normal(8, 9))),
            "surface_age_months": float(np.clip(nprng.normal(46, 26), 4, 120)),
        }
        seg["provenance"] = {
            "geometry": "osm", "highway_class": "osm", "name": "osm",
            "lanes": "osm" if lanes_osm else "simulated",
            "speed_kph": "osm" if speed_osm else "simulated",
            "surface": "osm" if osm.get("surface") else "simulated",
            "lit": "osm" if lit_tag in ("yes", "no") else "simulated",
            "aadt": "simulated", "truck_share": "simulated", "junction_density": "simulated",
            "fog_index": "simulated", "pavement_condition": "simulated inspection",
            "incidents": "simulated", "costs": "simulated",
        }
        seg["random_effect"] = float(nprng.normal(0, C.RANDOM_EFFECT_SD))
        # enforcement and driver behaviour: unmeasured, log-normal, mean 1
        seg["unmeasured_effect"] = float(nprng.normal(0, C.UNMEASURED_SD))
        seg["last_inspection_months"] = float(nprng.integers(1, 22))
        seg["last_light_survey_months"] = float(nprng.integers(2, 30))
        seg["has_light_survey"] = bool(rng.random() > 0.12)
        seg["has_drain_survey"] = bool(rng.random() > 0.28)
        seg["drain_obs"] = None
        seg["last_maintenance"] = None
        seg["pci_obs"] = None
        seg["lux_obs"] = None
        seg["aadt_obs"] = round(seg["aadt"] * (1 + nprng.normal(0, 0.07)))
        segments.append(seg)

    # real traffic counts where Transport for Cairo surveyed the road in 2024
    # (105 of 1,999 segments sit on a counted OSM way); everything else keeps
    # the simulated AADT and says so in its provenance
    tfc_path = DATA / "tfc_aadt_2024.json"
    if tfc_path.exists():
        tfc_doc = json.loads(tfc_path.read_text())
        tfc = tfc_doc["aadt_by_osm_id"]
        trucks = tfc_doc.get("truck_share_by_osm_id", {})
        hit = hit_t = 0
        for s in segments:
            key = str(s["osm_way_id"])
            v = tfc.get(key)
            if v:
                s["aadt"] = float(v)
                s["aadt_obs"] = float(v)
                s.setdefault("provenance", {})["aadt"] = "TfC 2024 survey (real)"
                hit += 1
                if key in trucks:
                    s["truck_share"] = float(trucks[key])
                    s["provenance"]["truck_share"] = "TfC 2024 survey (real)"
                    hit_t += 1
        print(f"  real AADT from TfC 2024: {hit} segments; real truck share: {hit_t}")

    by_id = {s["segment_id"]: s for s in segments}

    # ---------------- monthly simulation -----------------
    incidents = []          # every reported incident
    snapshots = []          # monthly observable state per segment (training panel)
    orders = []             # SAP maintenance orders (history)
    decisions = []          # manager approve/reject log used for learning-to-rank
    months = _months(C.HISTORY_START, (C.CURRENT_YEAR, 12))
    order_seq = 0
    budget_monthly = 30_000_000
    inc_by_month = {}          # (ym, segment_id) -> incidents that month
    inc_by_seg = {}            # segment_id -> [incident dicts]

    for ym in months:
        month_no = ym[1]
        # 1. manager reviews the queue at the start of each month and approves work
        if ym <= (C.CURRENT_YEAR, 9):     # Oct-Dec 2026 left unplanned = the live queue
            cands = []
            for s in segments:
                s["recent_incidents"] = _trailing_incidents(inc_by_month, ym, s["segment_id"], 12)
                h = _manager_heuristic(s)
                cands.append((h, s["segment_id"]))
            cands.sort(reverse=True)
            spent = 0.0
            for score, sid in cands[:40]:
                s = by_id[sid]
                itype = _dominant_intervention(s)
                cost = _intervention_cost(s, itype)
                if spent + cost > budget_monthly:
                    continue
                spent += cost
                order_seq += 1
                orders.append({
                    "order_id": f"MO-{ym[0]}{month_no:02d}-{order_seq:04d}",
                    "segment_id": sid,
                    "type": itype,
                    "created": _month_date(ym, 3).isoformat(),
                    "completed": _month_date(ym, 27).isoformat(),
                    "cost_egp": round(cost),
                    "crew_days": round(_intervention_days(s, itype), 1),
                    "team_id": _pick_team(itype, rng),
                    "status": "COMPLETED",
                    "source": "historic-plan",
                })
                decisions.append({"month": f"{ym[0]}-{month_no:02d}", "segment_id": sid,
                                  "chosen": 1, "score": round(score, 3)})
                _apply_intervention(s, itype)
                s["last_maintenance"] = _month_date(ym, 27).isoformat()
                s["backlog_months"] = 0.0
                s["surface_age_months"] = 0.0 if itype == "RESURFACE" else s["surface_age_months"] * 0.6
            chosen_ids = {o["segment_id"] for o in orders
                          if o["created"].startswith(f"{ym[0]}-{month_no:02d}")}
            for s in segments:
                if s["segment_id"] not in chosen_ids:
                    decisions.append({"month": f"{ym[0]}-{month_no:02d}",
                                      "segment_id": s["segment_id"], "chosen": 0,
                                      "score": round(_manager_heuristic(s), 3)})

        # 2. incidents happen according to the latent rate
        for s in segments:
            lam_month = true_rate(s, s["random_effect"], month_no) / 12.0
            k = int(nprng.poisson(lam_month))
            inc_by_month[(ym, s["segment_id"])] = k
            for _ in range(k):
                day = int(nprng.integers(1, 28))
                sev_p = _sigmoid(C.SEVERITY_COEF["intercept"]
                                 + C.SEVERITY_COEF["light_deficit"] * (1 - s["lux"] / 28)
                                 + C.SEVERITY_COEF["speed"] * (s.get("speed_kph", 60) / 100 - 0.6))
                u = rng.random()
                if u < sev_p * 0.22:
                    sev = "FATAL"
                elif u < sev_p:
                    sev = "SERIOUS"
                else:
                    sev = "MINOR"
                rec = {
                    "incident_id": f"INC-{len(incidents) + 1:05d}",
                    "segment_id": s["segment_id"],
                    "date": date(ym[0], month_no, day).isoformat(),
                    "severity": sev,
                    "night": bool(rng.random() < s["night_share"]),
                    "weather": "RAIN" if (month_no in (11, 12, 1, 2) and rng.random() < 0.18) else "DRY",
                }
                incidents.append(rec)
                inc_by_seg.setdefault(s["segment_id"], []).append(rec)

        # 2b. record the observable snapshot for this month (used to train models)
        for s in segments:
            snapshots.append(_snapshot(s, ym, inc_by_month, inc_by_seg))

        # 3. slow decay of condition and growth of backlog
        for s in segments:
            s["pci"] = max(18.0, s["pci"] - nprng.normal(0.42, 0.10))
            s["lux"] = max(1.5, s["lux"] - abs(nprng.normal(0.045, 0.02)))
            s["drainage"] = float(np.clip(s["drainage"] - abs(nprng.normal(0.004, 0.002)), 0.02, 0.99))
            s["backlog_months"] += 1.0
            s["surface_age_months"] += 1.0
            s["last_inspection_months"] += 1.0
            s["last_light_survey_months"] += 1.0

        # 4. annual inspections refresh the observed condition
        if month_no == 3 or month_no == 9:
            for s in segments:
                if rng.random() < 0.80:
                    s["last_inspection_months"] = 0.0
                    s["pci_obs"] = _quantize_pci(s["pci"] + nprng.normal(0, 1.5))
                    if s["has_drain_survey"]:
                        s["drain_obs"] = round(float(np.clip(s["drainage"] + nprng.normal(0, 0.04), 0, 1)), 2)
                    if s["has_light_survey"]:
                        s["last_light_survey_months"] = 0.0
                        s["lux_obs"] = round(max(0.5, s["lux"] + nprng.normal(0, 1.0)), 1)
                s["aadt_obs"] = round(s["aadt"] * (1 + nprng.normal(0, 0.03)))

    # segments that never got an inspection in the window
    for s in segments:
        if s["pci_obs"] is None:
            s["pci_obs"] = _quantize_pci(s["pci"] + nprng.normal(0, 6.0))
            s["last_inspection_months"] = float(max(s["last_inspection_months"], 14))
        if s["lux_obs"] is None:
            s["lux_obs"] = None          # genuinely missing -> agent must flag it
        if s["aadt_obs"] is None:
            s["aadt_obs"] = round(s["aadt"] * (1 + nprng.normal(0, 0.03)))

    # ---------------- future window (hidden ground truth) -----------------
    future = {}
    for s in segments:
        lam = true_rate(s, s["random_effect"], 1)
        realized = int(nprng.poisson(lam * C.FUTURE_MONTHS / 12.0))
        serious = int(nprng.binomial(realized, 0.28))
        observable = true_rate({**s, "unmeasured_effect": 0.0}, 0.0, 1)
        future[s["segment_id"]] = {
            "expected_incidents": round(lam * C.FUTURE_MONTHS / 12.0, 3),
            # the best any model using the observed attributes can do: the rate with the
            # hidden components set to their mean
            "expected_observable": round(observable * C.FUTURE_MONTHS / 12.0, 3),
            "realized_incidents": realized,
            "realized_serious": serious,
        }

    world = {
        "seed": seed,
        "snapshots": snapshots,
        "as_of": C.AS_OF,
        "windows": {"history": ["2024-01", "2025-12"], "current": "2026",
                    "future": f"2027-01..2027-0{C.FUTURE_MONTHS}"},
        "segments": segments,
        "incidents": incidents,
        "orders": orders,
        "decisions": decisions,
        "future": future,
        "crews": C.CREWS,
        "materials": C.MATERIALS,
    }
    return world


def _snapshot(s, ym, inc_by_month, inc_by_seg):
    """What the operator could have observed at the end of month `ym`."""
    y, m = ym
    trail = {12: _trailing_incidents(inc_by_month, (y, m), s["segment_id"], 12),
             24: _trailing_incidents(inc_by_month, (y, m), s["segment_id"], 24)}
    night = rain = 0
    for inc in inc_by_seg.get(s["segment_id"], []):
        iy, im = int(inc["date"][:4]), int(inc["date"][5:7])
        age = (y - iy) * 12 + (m - im)
        if 0 <= age < 12:
            night += 1 if inc["night"] else 0
            rain += 1 if inc["weather"] == "RAIN" else 0
    return {
        "ym": f"{y}-{m:02d}",
        "segment_id": s["segment_id"],
        "inc_month": inc_by_month.get(((y, m), s["segment_id"]), 0),
        "inc_12m": trail[12],
        "inc_24m": trail[24],
        "inc_serious_12m": sum(1 for inc in inc_by_seg.get(s["segment_id"], [])
                               if inc["severity"] in ("SERIOUS", "FATAL")
                               and 0 <= (y - int(inc["date"][:4])) * 12 + (m - int(inc["date"][5:7])) < 12),
        "night_inc_12m": night,
        "rain_inc_12m": rain,
        "pci_obs": s["pci_obs"],
        "pci_age_m": round(s["last_inspection_months"], 1),
        "lux_obs": s["lux_obs"],
        "lux_age_m": round(s["last_light_survey_months"], 1),
        "drain_obs": s["drain_obs"],
        "aadt_obs": s["aadt_obs"],
        "backlog_months": round(s["backlog_months"], 1),
        "surface_age_m": round(s["surface_age_months"], 1),
    }


def _trailing_incidents(inc_by_month, ym, sid, months):
    """Incidents in the `months` months ending the month before `ym`."""
    y, m = ym
    total = 0
    for _ in range(months):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        total += inc_by_month.get(((y, m), sid), 0)
    return total


def _quantize_pci(x):
    """Inspections report a 5-point band, not a decimal."""
    return float(int(round(max(0, min(100, x)) / 5.0)) * 5)


def _manager_heuristic(s) -> float:
    """The current practice: condition + overdue work + raw incident counts.

    Deliberately ignores lighting, traffic exposure and geometry - the blind
    spot the learned models have to overcome.
    """
    pci = s["pci_obs"] if s["pci_obs"] is not None else 60
    deficit = (100 - pci) / 100
    overdue = min(1.0, s["backlog_months"] / 24)
    return 0.45 * deficit + 0.30 * overdue + 0.25 * min(1.0, s.get("recent_incidents", 0) / 8)


def _dominant_intervention(s) -> str:
    comps = {
        "RESURFACE": (100 - s["pci"]) / 100 * 1.2,
        "LIGHTING": (1 - s["lux"] / 28) * 1.0,
        "DRAINAGE": (1 - s["drainage"]) * 0.7,
        "SIGNAGE": s["curvature"] * 0.6,
    }
    return max(comps, key=comps.get)


def _intervention_cost(s, itype) -> float:
    spec = C.INTERVENTIONS[itype]
    return spec["cost_base"] + spec["cost_per_km"] * s["length_km"]


def _intervention_days(s, itype) -> float:
    spec = C.INTERVENTIONS[itype]
    return spec["crew_days_per_km"] * s["length_km"] + 0.5


def _pick_team(itype, rng):
    teams = [c["team_id"] for c in C.CREWS if itype in c["skills"]]
    return rng.choice(teams)


def _apply_intervention(s, itype):
    spec = C.INTERVENTIONS[itype]
    f = spec["fixes"]
    e = spec["effect"]
    if f == "pavement":
        s["pci"] = s["pci"] + (95 - s["pci"]) * e
    elif f == "lighting":
        s["lux"] = s["lux"] + (26 - s["lux"]) * e
    elif f == "drainage":
        s["drainage"] = s["drainage"] + (0.92 - s["drainage"]) * e
    elif f == "geometry":
        s["curvature"] = s["curvature"] * (1 - e)


def _district(lat, lon):
    if lat > 30.06:
        return "North Cairo" if lon < 31.28 else "East Cairo"
    if lat > 30.02:
        return "Central Cairo" if lon < 31.26 else "Nasr City"
    return "South Cairo" if lon < 31.26 else "Maadi"


if __name__ == "__main__":
    w = build_world()
    out = DATA / "world.json"
    out.write_text(json.dumps(w))
    inc = w["incidents"]
    print(f"segments={len(w['segments'])} incidents={len(inc)} orders={len(w['orders'])} "
          f"decisions={len(w['decisions'])}")
    fut = sum(v["realized_incidents"] for v in w["future"].values())
    print(f"future window incidents={fut}")
    print("size MB", round(out.stat().st_size / 1e6, 2))
