"""RoadGuard AI - configuration and the *hidden* ground-truth data generator.

Design note (important for honesty of the evaluation):

    The world has a latent incident-rate model that the scoring agent never
    sees. Everything the agent receives is a noisy, sometimes stale,
    sometimes missing *observation* of that world. The evaluation in
    scripts/run_eval.py scores rankings against the latent truth and against
    realised future incidents, never against the observations themselves.

All numbers below are simulated. Road geometry is real OpenStreetMap data.
"""
from __future__ import annotations
import os

# --- simulation windows ------------------------------------------------------
# history used to train models, current signals shown in the app, and the
# unseen future window used only by the evaluation harness
HISTORY_START = (2024, 1)
HISTORY_END = (2025, 12)
CURRENT_YEAR = 2026
FUTURE_START = (2027, 1)
FUTURE_MONTHS = 6
AS_OF = "2026-12-30"

# --- the latent (hidden) risk model -----------------------------------------
# log(lambda_i) = b0 + sum(b_k * x_ik) + segment random effect
# lambda is expected reported incidents per year for that segment.
TRUE_COEF = {
    "intercept": -1.62,
    "pci_deficit": 0.035,      # per PCI point below 100 (pavement condition index)
    "log_aadt": 0.50,          # log(AADT / 20,000)
    "light_deficit": 1.00,     # 1 - lux/28 (night-time visibility)
    "curvature": 0.50,         # 0..1, from real OSM geometry sinuosity
    "drain_deficit": 0.50,     # 1 - drainage quality
    "night_share": 0.30,       # (night_share - 0.30) / 0.30
    "backlog": 0.050,          # months overdue against the maintenance cycle
    "bridge": 0.18,
}
RANDOM_EFFECT_SD = 0.10        # latent heterogeneity the agent cannot observe
# A second, larger unmeasured factor: enforcement intensity and driver behaviour. A real
# road differs from its twin by these even when every measured attribute matches, and no
# open dataset carries them. Applied multiplicatively to the incident rate (log scale).
# 0.40 keeps the simulation informative while removing the deterministic link between
# crashes and observed attributes; scripts/experiment_ceiling.py sweeps 0.10-0.55.
UNMEASURED_SD = float(os.environ.get("ROADGUARD_UNMEASURED_SD", "0.40"))

SEVERITY_COEF = {"intercept": -1.35, "light_deficit": 1.25, "speed": 0.55}

# ---------------------------------------------------------------------------
# national network: regional profiles and region-specific risk coefficients
# ---------------------------------------------------------------------------
# attribute distributions used where OSM has no value (simulated), by region
REGION_PROFILES = {
    "urban":        {"aadt": 62000, "truck": (0.08, 0.03), "junction": (2.4, 0.9), "fog": (0.15, 0.06), "lit_p": 0.88, "speed": 60,  "pci": (68, 14)},
    "delta_rural":  {"aadt": 24000, "truck": (0.24, 0.06), "junction": (1.7, 0.6), "fog": (0.55, 0.15), "lit_p": 0.18, "speed": 90,  "pci": (66, 13)},
    "desert_highway": {"aadt": 17000, "truck": (0.38, 0.08), "junction": (0.25, 0.15), "fog": (0.12, 0.06), "lit_p": 0.05, "speed": 110, "pci": (70, 12)},
    "nile_valley":  {"aadt": 21000, "truck": (0.30, 0.07), "junction": (1.3, 0.5), "fog": (0.40, 0.12), "lit_p": 0.22, "speed": 90,  "pci": (64, 13)},
    "coastal":      {"aadt": 19000, "truck": (0.22, 0.06), "junction": (0.9, 0.4), "fog": (0.50, 0.15), "lit_p": 0.15, "speed": 100, "pci": (67, 13)},
    "sinai":        {"aadt": 13000, "truck": (0.30, 0.08), "junction": (0.5, 0.3), "fog": (0.20, 0.08), "lit_p": 0.10, "speed": 100, "pci": (69, 12)},
}

# the latent risk model, per region. Highway segments weight speed, truck share
# and junctions far more heavily than urban ones, where lighting and backlog
# dominate. Feature transforms: speed_norm=(kph-60)/60, junction_norm=min(1,j/3).
TRUE_COEF_BY_REGION = {
    "urban": {"intercept": -3.52, "pci_deficit": 0.035, "log_aadt": 0.50, "light_deficit": 1.00,
              "curvature": 0.50, "drain_deficit": 0.50, "night_share": 0.30, "backlog": 0.050,
              "bridge": 0.18, "speed_norm": 0.35, "truck_share": 0.30, "junction_norm": 0.55, "fog_index": 0.20},
    "delta_rural": {"intercept": -3.45, "pci_deficit": 0.030, "log_aadt": 0.45, "light_deficit": 0.45,
                    "curvature": 0.50, "drain_deficit": 0.40, "night_share": 0.28, "backlog": 0.045,
                    "bridge": 0.15, "speed_norm": 0.95, "truck_share": 0.60, "junction_norm": 1.05, "fog_index": 0.55},
    "desert_highway": {"intercept": -3.60, "pci_deficit": 0.022, "log_aadt": 0.40, "light_deficit": 0.25,
                       "curvature": 0.55, "drain_deficit": 0.15, "night_share": 0.32, "backlog": 0.040,
                       "bridge": 0.12, "speed_norm": 1.35, "truck_share": 0.85, "junction_norm": 0.45, "fog_index": 0.10},
    "nile_valley": {"intercept": -3.42, "pci_deficit": 0.030, "log_aadt": 0.45, "light_deficit": 0.40,
                    "curvature": 0.50, "drain_deficit": 0.35, "night_share": 0.28, "backlog": 0.045,
                    "bridge": 0.15, "speed_norm": 1.00, "truck_share": 0.65, "junction_norm": 1.10, "fog_index": 0.45},
    "coastal": {"intercept": -3.48, "pci_deficit": 0.026, "log_aadt": 0.42, "light_deficit": 0.30,
                "curvature": 0.50, "drain_deficit": 0.45, "night_share": 0.30, "backlog": 0.040,
                "bridge": 0.14, "speed_norm": 1.10, "truck_share": 0.50, "junction_norm": 0.70, "fog_index": 0.60},
    "sinai": {"intercept": -3.56, "pci_deficit": 0.024, "log_aadt": 0.40, "light_deficit": 0.25,
              "curvature": 0.60, "drain_deficit": 0.20, "night_share": 0.30, "backlog": 0.040,
              "bridge": 0.12, "speed_norm": 1.20, "truck_share": 0.65, "junction_norm": 0.55, "fog_index": 0.25},
}

# monthly seasonality multiplier (winter rain + fog in Cairo)
SEASONALITY = {1: 1.18, 2: 1.12, 3: 1.02, 4: 0.95, 5: 0.92, 6: 0.90,
               7: 0.94, 8: 0.96, 9: 1.00, 10: 1.06, 11: 1.12, 12: 1.22}

# --- maintenance interventions (SAP order types) -----------------------------
# effectiveness = multiplicative reduction applied to the driven component
INTERVENTIONS = {
    "RESURFACE": {
        "label": "Full resurfacing",
        "fixes": "pavement", "effect": 0.72,
        "cost_per_km": 850_000, "crew_days_per_km": 4.5, "cost_base": 120_000,
        "duration_days": 6,
    },
    "PATCH": {
        "label": "Pavement patching",
        "fixes": "pavement", "effect": 0.32,
        "cost_per_km": 260_000, "crew_days_per_km": 1.6, "cost_base": 40_000,
        "duration_days": 2,
    },
    "LIGHTING": {
        "label": "Lighting upgrade",
        "fixes": "lighting", "effect": 0.70,
        "cost_per_km": 320_000, "crew_days_per_km": 1.4, "cost_base": 60_000,
        "duration_days": 3,
    },
    "DRAINAGE": {
        "label": "Drainage works",
        "fixes": "drainage", "effect": 0.62,
        "cost_per_km": 410_000, "crew_days_per_km": 2.2, "cost_base": 75_000,
        "duration_days": 4,
    },
    "SIGNAGE": {
        "label": "Guardrail, signage and markings",
        "fixes": "geometry", "effect": 0.45,
        "cost_per_km": 240_000, "crew_days_per_km": 1.2, "cost_base": 35_000,
        "duration_days": 2,
    },
}

CREWS = [
    {"team_id": "TEAM-1", "name": "Crew Alpha", "skills": ["RESURFACE", "PATCH"], "capacity_days": 26},
    {"team_id": "TEAM-2", "name": "Crew Bravo", "skills": ["LIGHTING", "SIGNAGE"], "capacity_days": 22},
    {"team_id": "TEAM-3", "name": "Crew Charlie", "skills": ["DRAINAGE", "PATCH"], "capacity_days": 24},
]

MATERIALS = [
    {"material_id": "MAT-ASPHALT", "name": "Asphalt mix (t)", "stock": 1800, "unit": "t", "unit_cost": 4200,
     "used_by": ["RESURFACE", "PATCH"]},
    {"material_id": "MAT-LED", "name": "LED luminaire", "stock": 140, "unit": "unit", "unit_cost": 18500,
     "used_by": ["LIGHTING"]},
    {"material_id": "MAT-PIPE", "name": "Drainage pipe (m)", "stock": 2600, "unit": "m", "unit_cost": 1500,
     "used_by": ["DRAINAGE"]},
    {"material_id": "MAT-RAIL", "name": "Guardrail (m)", "stock": 1500, "unit": "m", "unit_cost": 3200,
     "used_by": ["SIGNAGE"]},
]

# planning constraints for the optimisation layer
DEFAULT_BUDGET_EGP = 80_000_000
DEFAULT_CREW_DAYS = 400
MAX_ORDERS_PER_SEGMENT = 1
CRITICAL_COVERAGE = 10  # governance rule: the N highest-risk segments must be covered
