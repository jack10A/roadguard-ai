"""Put a severity weight on each asset's events, so the two spends can be compared.

The comparison in compare_assets.py counts events avoided. A road crash and a train
accident are not the same event, so the counts are not commensurable. CAPMAS publishes
what is needed to weight them: deaths and injuries for both modes, and its own severity
measures - the cruelty rate (deaths per 100 injured) and FWSI (deaths + 0.1 x serious
injuries).

Rail (CAPMAS 2025, table 31): 170 train accidents, 39 deaths, 139 injured, of which 28
accidents serious. Road (CAPMAS 2025): 5,829 deaths, 84,553 injured. CAPMAS does not
publish a road accident count in this bulletin, so casualties per road accident is the
one assumption in the calculation and it is shown across a range.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"

# CAPMAS Annual Bulletin of Car and Train Accidents 2025 (ref 71-21121-2025)
RAIL = {"accidents": 170, "deaths": 39, "injured": 139, "serious_accidents": 28,
        "passengers_millions": 247.9,
        "deaths_others_liability": 36, "deaths_enr_liability": 3,
        "person_accident_deaths": 496}
ROAD = {"deaths": 5829, "injured": 84553}
CASUALTIES_PER_ROAD_ACCIDENT = [1.0, 1.4, 2.0]   # assumption; CAPMAS publishes no count


def main():
    comp = json.loads((REPORTS / "asset_comparison.json").read_text())
    rail_cas = RAIL["deaths"] + RAIL["injured"]
    rail_cas_per_event = rail_cas / RAIL["accidents"]
    rail_deaths_per_casualty = RAIL["deaths"] / rail_cas
    road_deaths_per_casualty = ROAD["deaths"] / ROAD["injured"]

    weights = {
        "rail": {"casualties_per_event": round(rail_cas_per_event, 3),
                 "deaths_per_casualty": round(rail_deaths_per_casualty, 4),
                 "deaths_per_event": round(rail_cas_per_event * rail_deaths_per_casualty, 4),
                 "cruelty_rate": round(100 * rail_deaths_per_casualty, 1)},
        "road": {"deaths_per_casualty": round(road_deaths_per_casualty, 4),
                 "cruelty_rate": round(100 * road_deaths_per_casualty, 1),
                 "deaths_per_event_by_assumption": {}},
    }
    for a in CASUALTIES_PER_ROAD_ACCIDENT:
        weights["road"]["deaths_per_event_by_assumption"][str(a)] = round(
            a * road_deaths_per_casualty, 4)

    rows = []
    for side in ("roads", "rail"):
        for r in comp[side]:
            if not r.get("egp_per_true_event"):
                continue
            if side == "roads":
                per_death = {str(a): round(r["egp_per_true_event"] /
                                           weights["road"]["deaths_per_event_by_assumption"][str(a)])
                             for a in CASUALTIES_PER_ROAD_ACCIDENT}
                rows.append({"asset": "roads", "scenario": r["scenario"],
                             "egp_per_event": r["egp_per_true_event"],
                             "deaths_per_event": weights["road"]["deaths_per_event_by_assumption"]["1.4"],
                             "egp_per_death_avoided": per_death, "sensitivity": per_death})
            else:
                dpe = weights["rail"]["deaths_per_event"]
                per_death = round(r["egp_per_true_event"] / dpe)
                rows.append({"asset": "rail", "scenario": r["scenario"],
                             "egp_per_event": r["egp_per_true_event"],
                             "deaths_per_event": dpe,
                             "egp_per_death_avoided": {"1.0": per_death, "1.4": per_death,
                                                       "2.0": per_death}})

    out = {"source": "CAPMAS Annual Bulletin of Car and Train Accidents 2025 (71-21121-2025), "
                     "figures cited not redistributed",
           "rail_2025": RAIL, "road_2025": ROAD, "weights": weights, "rows": rows,
           "note": "Deaths per event is the weight. Road casualties per accident is assumed "
                   "(1.0 / 1.4 / 2.0) because CAPMAS publishes no road accident count."}
    (REPORTS / "severity_weights.json").write_text(json.dumps(out, indent=1))

    r1, r2 = weights["rail"], weights["road"]
    L = ["# Severity weights: making a road crash and a train accident comparable", "",
         "CAPMAS 2025, both modes, same bulletin.", "",
         "| | Road | Rail |", "|---|---|---|",
         f"| Deaths | {ROAD['deaths']:,} | {RAIL['deaths']} |",
         f"| Injured | {ROAD['injured']:,} | {RAIL['injured']} |",
         f"| Recorded events | not published | {RAIL['accidents']} |",
         f"| Cruelty rate (deaths per 100 injured) | {r2['cruelty_rate']} | {r1['cruelty_rate']} |",
         f"| Deaths per casualty | {r2['deaths_per_casualty']:.3f} | {r1['deaths_per_casualty']:.3f} |",
         f"| Casualties per event | assumed 1.0-2.0 | {r1['casualties_per_event']:.2f} |",
         f"| Deaths per event (weight) | {r2['deaths_per_event_by_assumption']['1.4']:.3f} at 1.4 | "
         f"{r1['deaths_per_event']:.3f} |", "",
         "A train accident is about three times as lethal as a road crash: fewer events, "
         "more people in each. That is the opposite of what the raw event counts suggested.", "",
         "## Cost per statistical death avoided", "",
         "| Scenario | Asset | EGP per event avoided | Deaths per event | EGP per death avoided |",
         "|---|---|---|---|---|"]
    for r in rows:
        lo = min(r["egp_per_death_avoided"].values())
        hi = max(r["egp_per_death_avoided"].values())
        span = f"{lo:,}" if lo == hi else f"{lo:,} - {hi:,}"
        L.append(f"| {r['scenario']} | {r['asset']} | {r['egp_per_event']:,} | "
                 f"{r['deaths_per_event']:.3f} | {span} |")
    L += ["", "## How to read it", "",
          "- The weight is CAPMAS's own record of deaths per event, not an assumed value of life. "
          "The table compares spend per statistical death avoided; it does not say what a death is "
          "worth, and no value-of-life figure is used.",
          "- Road casualties per accident is the only assumption (1.0 to 2.0, shown as a range). "
          "CAPMAS publishes no road accident count in this bulletin.",
          "- **36 of the 39 rail deaths in 2025 were in accidents classed as other-party liability** - "
          "level crossings and vehicles on the track - against 3 in ENR-liability accidents. A further "
          "496 people died in person accidents (trespass). Rail's death toll is largely a road-user "
          "problem that happens on railway property, so spending at level crossings substitutes for "
          "road safety spending rather than adding to it.",
          "- Both sides remain simulated plans; the weights are real and the event counts are not.", ""]
    (REPORTS / "severity_weights.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
