# The plan is the product; the data-readiness check is the feature

Two deliverables, one document. Both are attempts to make the project's strongest asset - the
honesty of its method - into something a reviewer can use, rather than another metric.

---

## A. A budget-parameterised maintenance plan

`scripts/build_plan.py`, output `reports/plan.json`. Given a budget, the plan returns which
segments, what treatment, what it costs, and what it is expected to buy, priced only with
published figures.

### Where the numbers come from, named next to each one

Benefit arithmetic uses **only** treatments for which a published cost per fatality-and-serious-
injury (FSI) avoided exists:

| Treatment | Cost per FSI avoided | Source |
|---|---|---|
| Pave road surface (full resurfacing) | 79,715 EGP | iRAP Egypt Technical Report 2014 (World Bank/GARBLT, AUS17950), Table 17 |
| Improve delineation | 84,390 EGP | same |
| Roadside barriers, passenger side | 60,196 EGP | same |
| Street lighting (mid-block) | 167,008 EGP | same |
| Clear roadside hazards, passenger side | 172,206 EGP | same |

**Two treatments are marked unevaluated and excluded from the benefit arithmetic**: pavement
patching and drainage works. The cited source gives no defensible cost per FSI for either, so
they appear in the app as spend with no evidence of effect and are never counted as benefit. No
effectiveness percentage is invented anywhere: the plan does not multiply a "condition gap" by an
assumed effect size, which is what an unguarded version of this model would do.

### What the plan returns

Model ranking decides **where** the money goes; the cited cost per FSI decides **what it buys**:

| Budget | Segments | km | Spent | FSI avoided (cited rate) | Range | Cost per FSI |
|---|---|---|---|---|---|---|
| 50M EGP | 31 | 59.7 | 49.8M | 621 | 537-621 | 80,199 |
| 100M EGP | 60 | 120.0 | 100.0M | 1,246 | 1,078-1,246 | 80,224 |
| 250M EGP | 143 | 295.5 | 250.0M | 3,131 | 2,708-3,131 | 79,839 |
| 500M EGP | 285 | 591.0 | 499.9M | 6,262 | 5,416-6,262 | 79,837 |

The blended cost per FSI lands at about 80,000 EGP because the selection is dominated by
resurfacing, the cheapest cited option. Signage and lighting rarely qualify: the applicability
filter requires a segment to be genuinely in poor condition on the treated dimension, and few
segments are.

### How the benefit inherits the model's uncertainty

The range column is not a confidence interval on the iRAP rates. It is the model's own measured
limit applied to the plan: **the ranking recovers 0.885 of the achievable ordering (95% CI
0.865-0.905)**, so the share of the achievable benefit a plan built on this ordering can reach is
bounded by that share, not by 1. The low end is 0.865 of the priced benefit; the high end assumes
the ranking captures everything the cited rates imply.

**What an ordering claim means here, stated plainly:** the model is evidenced to rank segments
better than a fixed rule (Spearman 0.738 against 0.529) and is *not* evidenced to beat that rule
on the top-25 list (0.213 against 0.240, intervals overlapping). A plan spends money on a
specific list, so it inherits the weaker of the two claims: the plan is defensible as a
*prioritisation*, not as a forecast of injuries avoided at named locations.

### Where the plan's numbers rest on assumptions rather than evidence

1. **The cost-per-FSI figures come from a different network.** iRAP's Table 17 is 2014 prices on
   2,139 km of GARBLT roads, not our 1,999-segment sample. Applying them here assumes the
   economics transfer. They probably do not transfer exactly.
2. **Currency and year.** EGP at 2014 prices, with no inflation or exchange adjustment.
3. **The condition filter is the only link between a treatment and a segment.** The plan says
   "resurface this segment because its pavement is poor and it ranks high", not "this treatment
   will prevent N injuries here".
4. **The severity share (0.28) comes from the simulation**, and is used only for the sanity
   column, not for the priced benefit.
5. **Segment length drives cost linearly**, which overstates cost for short segments where the
   fixed mobilisation dominates.

---

## B. Data readiness: what must be true for this kind of modelling to work

`docs/data-readiness.md` is the reusable version. The point is that three asset types in one
project produced three different answers, and the difference was never the modelling - it was the
data.

### The five tests, with the thresholds we actually tested against

| # | Test | Threshold | Evidence from this project |
|---|---|---|---|
| 1 | Asset geometry and the attributes the model uses | ≥ 95% coverage | Roads 100% (OSM geometry, name, class); rail network present; flood streets present |
| 2 | A real condition/state signal at scale | ≥ 50% of assets with a real measurement | **Roads fail**: pavement condition is 0% real, lighting 2.3%, AADT 5.3% |
| 3 | Place-level incident record | ≥ 100 place-resolved events, ≥ 50% resolvable to a named asset | **Rail fails**: 43 of 60 placeable, 22 exact. **Flooding fails**: 50 events, 31 street-resolved, 243 units |
| 4 | Environmental covariates finer than the hazard scale | DEM ≤ 5 m for street-scale ponding; rainfall ≤ 10 km for convective storms | **Flooding fails twice**: no open 10 m DEM for Egypt; NASA POWER is ~50 km and misses convective storms (Cairo 2024-11-04 reads 0.0 mm) |
| 5 | An independent external check that can pass | One place-level source, pre-specified | **Roads fail at the primary endpoint**: CAPMAS corridor test, k=25 lift 1.98, p=0.094; passes at k=50/100 |

### The answers this produces

| Asset type | Verdict | Why |
|---|---|---|
| Roads | **Ordering claim only** | Geometry strong, condition simulated, no place-level crash record; external check passes only at longer list lengths. Rank correlation is evidenced (0.738 vs 0.529 for the rule), top-25 is not |
| Rail | **No claim** | Crossing register is about a third complete (8 of 23 locatable named crossings have an OSM crossing within 500 m), incidents thin, four exposure definitions all negative against CAPMAS regional counts |
| Street flooding | **No claim** | Two pre-registered tests flat (AUC 0.501 and 0.485); labels are news; elevation and rainfall are both coarser than the hazard |

### Using it on a new case

For a new country and asset type, the check is: measure the five quantities, compare them to the
thresholds, and read the verdict off the table before building anything. The value is that it
costs a day and it predicts the answer. Two of three asset types here would have been stopped at
test 2 or 3, before any model was fitted.

**What the check cannot do**: the thresholds are set from three cases, one country. They are a
starting discipline, not a validated instrument, and the numbers in the table are the evidence
behind them rather than a law.
