"""iRAP-style star rating for each segment.

What this is
------------
An implementation of the *structure* of the iRAP Star Rating model for vehicle
occupants, using the published Star Rating Score (SRS) form:

    crash-type score = L x S x V x F x M          (iRAP model v3.10)
    SRS              = sum of crash-type scores

  L  likelihood   - curvature, lane width, pavement condition, delineation
  S  severity     - roadside hazard (barrier/median present or not)
  V  operating speed
  F  external flow influence (traffic volume per lane)
  M  median traversability (0 when the carriageway is divided)

and the published vehicle-occupant star bands:

    5 stars  SRS 0 - 2.5      4 stars  2.5 - 5      3 stars  5 - 12.5
    2 stars  12.5 - 22.5      1 star   22.5 and above

Sources
-------
* iRAP "How iRAP calculates Star Ratings" / Star Rating bands, model v3.10
  (vehicle occupants and motorcyclists share these bands).
* iRAP "A Guide to Producing iRAP Star Ratings and Safer Roads Investment
  Plans", Appendix A: indicative FSI crash rates by road type and star rating
  (low/middle income countries): motorway 10-20 FSI per billion vkt, dual
  carriageway 30-60, single carriageway 80-160, low-standard single 200-600.

What this is not
----------------
This is **not** a ViDA-certified rating. iRAP codes ~60 attributes per 100 m
from survey imagery and calibrates each project against local crash data; we
have a subset of attributes, several of them simulated. The rating is therefore
an approximation whose *inputs* are labelled real or simulated in
`segment["provenance"]`, and whose output should be read as an iRAP-comparable
indicator, not an official iRAP score.
"""
from __future__ import annotations

# published vehicle-occupant bands (iRAP model v3.10), lower bound inclusive
STAR_BANDS = [(2.5, 5), (5.0, 4), (12.5, 3), (22.5, 2), (float("inf"), 1)]

# indicative FSI crash rates by road class, per billion vehicle-km (iRAP App. A,
# low/middle income countries) - used to sanity-check the star output
FSI_RATE_BY_CLASS = {
    "motorway": {"4-5": (10, 20), "3": (30, 60), "2": (80, 160), "1": (200, 600)},
    "trunk": {"4-5": (30, 60), "3": (80, 160), "2": (200, 600), "1": (200, 600)},
}


def _lane_width_m(lanes: int, oneway: bool) -> float:
    """Carriageway width per direction divided by lanes (OSM has no width tag)."""
    total = 3.65 * lanes + (0.0 if oneway else 3.65 * lanes)
    per_dir = total / (1 if oneway else 2)
    return per_dir / max(1, lanes)


def likelihood(seg) -> float:
    lane_w = _lane_width_m(int(seg.get("lanes", 2)), bool(seg.get("oneway", False)))
    narrow = max(0.0, min(1.0, (3.5 - lane_w) / 1.5))
    condition = max(0.0, min(1.0, (100.0 - seg["pci"]) / 100.0))
    unlit = 0.0 if seg.get("lit") else 1.0
    return 1.0 + 0.85 * seg["curvature"] + 0.55 * narrow + 0.45 * condition + 0.20 * unlit


def severity(seg) -> float:
    # divided carriageways with a median remove the head-on hazard; the rest is
    # roadside hazard, which OSM does not record, so it stays at a neutral 1.0
    return 1.0 if not seg.get("oneway", False) else 0.75


def speed_factor(seg) -> float:
    """Speed enters both likelihood and severity; fatality risk rises with v^4."""
    v = max(30.0, float(seg.get("speed_kph", 60)))
    return (v / 60.0) ** 4


def flow_factor(seg) -> float:
    """Volume per lane, normalised so a busy lane saturates the factor."""
    per_lane = seg["aadt"] / max(1, int(seg.get("lanes", 2)))
    return min(1.6, 0.35 + 0.65 * min(1.0, per_lane / 12_000.0) * 1.25)


def median_traversability(seg) -> float:
    return 0.0 if seg.get("oneway", False) else 1.0


def star_rating(seg) -> dict:
    """iRAP-style star rating for vehicle occupants."""
    L, S, V, F, M = likelihood(seg), severity(seg), speed_factor(seg), flow_factor(seg), median_traversability(seg)
    # three crash types for vehicle occupants: run-off, head-on, intersection
    runoff = L * S * V * F
    headon = L * S * V * F * M * 1.15
    junction = (1.0 + 0.9 * min(3.0, seg.get("junction_density", 1.0))) * V * F * 0.55
    srs = runoff + headon + junction
    stars = next(s for limit, s in STAR_BANDS if srs < limit)
    return {
        "srs": round(srs, 2), "stars": stars,
        "factors": {"likelihood": round(L, 2), "severity": round(S, 2),
                    "speed": round(V, 2), "flow": round(F, 2),
                    "median_traversable": M},
        "model": "iRAP v3.10 vehicle-occupant bands (approximation)",
    }


def implied_fsi_rate(seg, rating) -> tuple:
    """Indicative FSI crashes per billion vehicle-km for this star and road class."""
    cls = "motorway" if seg.get("highway") == "motorway" else "trunk"
    key = "4-5" if rating["stars"] >= 4 else str(rating["stars"])
    lo, hi = FSI_RATE_BY_CLASS[cls][key]
    return lo, hi


def summarise(segments) -> dict:
    """Star distribution and the implied FSI band per star, for the app and README."""
    from collections import Counter
    counts = Counter()
    rates = {}
    for s in segments:
        r = star_rating(s)
        counts[r["stars"]] += 1
        lo, hi = implied_fsi_rate(s, r)
        rates.setdefault(r["stars"], []).append((lo, hi))
    total = max(1, sum(counts.values()))
    return {
        "distribution": {f"{k}_star": {"n": v, "pct": round(100 * v / total, 1)}
                         for k, v in sorted(counts.items(), reverse=True)},
        "implied_fsi_per_billion_vkt": {k: {"low": min(x[0] for x in v), "high": max(x[1] for x in v)}
                                        for k, v in sorted(rates.items(), reverse=True)},
        "share_3_star_or_better": round(100 * sum(v for k, v in counts.items() if k >= 3) / total, 1),
    }
