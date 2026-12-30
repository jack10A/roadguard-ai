# RoadGuard AI

[![Live demo](https://img.shields.io/badge/demo-live-brightgreen?style=flat-square)](https://jackroadguard.pythonanywhere.com/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue?style=flat-square)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-53%20passing-brightgreen?style=flat-square)](tests/test_roadguard.py)
[![Python](https://img.shields.io/badge/python-3.11-blue?style=flat-square)](requirements.txt)

**Live demo: <https://jackroadguard.pythonanywhere.com/>** - the whole app, always on, no sign-in.
It runs with no SAP key, so the SAP order read shows the mock there; everything else is the real
build.

**Second deployment: <https://roadguard-ai-ggnt.onrender.com>** - this one carries the live SAP
sandbox read on the orders page. It sits on a free instance that sleeps when idle, so the first
request can take a couple of minutes to wake and a phone may give up before it does; reload if it
does not open.

Road risk intelligence for SAP maintenance planning, on the **national Egyptian road
network**. RoadGuard scores every road segment, explains why with numbers it can point at,
plans the set of maintenance orders that removes the most risk under a budget and crew
constraint, drafts the SAP maintenance order, and lets a maintenance manager approve it.
Execution feeds back so the risk model and each intervention's measured effect are updated.

Built from the SAP internship concept deck ("AI agent x SAP: from road risk intelligence to
SAP action").

> **What this is evidenced to do, and what it is not.** On a simulated ground truth whose hidden
> component is known, the ranking recovers **89% of the achievable ordering** (Spearman 0.738 against
> a ceiling of 0.833; 95% CI on the share 0.865-0.905) and orders the network better than the current
> practice rule (0.738 against 0.529). It is **not** evidenced to beat that rule on the top-25 list
> (0.213 against 0.240, intervals overlapping), and the pre-specified external check against CAPMAS
> named corridors **failed at its primary endpoint** (6 of 25, lift 1.98, p = 0.094) while passing at
> 50 and 100. Two further asset types were built and **support no claim**: rail, and street flooding,
> where two pre-registered tests came back flat. The priority index is a maintenance priority, not an
> accident probability, and the plan built on it is a prioritisation rather than a forecast.

> **Mixed real and simulated data, labelled per field.** Road geometry, highway class, names,
> lane counts, speed limits, surface and lighting tags come from OpenStreetMap where OSM
> records them (speed 40%, lanes 51%, surface 52%, lit 2% of segments). Everything else -
> traffic volumes, incidents, costs, crews, truck share, junctions, fog - is simulated, and
> every segment carries a `provenance` map saying which is which. Nothing is connected to a
> real SAP system. The priority index is a maintenance priority, **not an accident
> probability**.

**Technical report (PDF, 4 pages):** `reports/RoadGuard_AI_technical_report.pdf` - the problem,
the data and what is simulated, the method, the evaluation with confidence intervals and a
component ablation, the external check, what failed and why, and the limits. Rebuild with
`make report`.

## From a roads app to a linear-asset engine

The engine is being generalised so that a road is one asset type rather than the
assumption baked into everything: `roadguard/asset_types.py` defines an asset type
as segments, signals (each labelled real, derived or simulated), interventions with
costs and crew days, crews, materials, a feature list, a scorer and a truth
generator, with a registry and a `roads` definition built from the existing config.
Roads behave exactly as before. Stages, and what each one still owes, are in
`docs/asset-types.md`.

## What it does

1. **Detects** risk per linear asset from incidents, traffic exposure, pavement and lighting
   condition, geometry, junctions, truck share, fog and SAP maintenance history.
2. **Scores** with a model fitted to outcomes and **region-aware**: a desert highway is
   weighted by speed and truck share, an urban segment by lighting and backlog.
3. **Star-rates** each segment on an iRAP-style 1-5 scale, using the published Star Rating
   Score structure and vehicle-occupant bands, so the numbers can be read next to real iRAP
   studies.
4. **Explains** in sentences where every number is checked against the score payload before
   display.
5. **Plans** the order set that removes the most risk under budget, crew-day and crew-skill
   constraints.
6. **Prepares** an SAP maintenance order draft through a mock SAP API, with a hash-chained
   audit trail and a manager approval step.
7. **Learns back** from completed work: before/after measurement per intervention type.
8. **Discloses**: an About page states what is real and what is simulated, the source and licence
   of every input, what the evaluation does and does not show, what failed, and how to reproduce
   the numbers - reachable from the nav and linked from every page's footer.
9. **Speaks Arabic**: the interface has an Arabic version with a right-to-left layout, switched
   from the sidebar; English stays the default. Headings, labels, table headers, buttons and the
   whole disclosure page are translated. Generated explanation sentences and the corridor and
   district names stay English, because they come from the data - the Arabic About page says so.

## The network

| | |
|---|---|
| Segments | 1,999 (2 km average), clipped to the Egypt boundary |
| Length | 4,199 km of motorway and trunk road |
| Corridors | 174 named roads |
| Regions | urban 280, delta_rural 286, desert_highway 253, nile_valley 467, coastal 381, sinai 332 |
| History | 36 months, 9,200 incidents, 825 SAP maintenance orders |
| Held-out future window | 6 months, 2,349 expected incidents (2,366 realised), never seen by any model |

Includes the Cairo-Alexandria desert road, the Cairo-Ain Sokhna and Red Sea corridors, the
Upper Egypt Nile valley trunk roads and the Sinai links.

## Reproduce it in one command

```bash
git clone <this repo> && cd roadguard
python3 -m pip install -r requirements.txt     # pinned: numpy 2.2.6, scipy 1.15.3, flask 3.1.3, pillow 12.3.0
make all
```

`make all` downloads the OpenStreetMap extract (Overpass, no key), the geoBoundaries
country and governorate outlines, builds the network, runs the simulation with the fixed
seed `20261230`, trains the models, regenerates `reports/eval_report.md`,
`reports/vision_report.md` and `reports/capmas_check.json`, and runs the test suite.
Targets are independent, so `make data`, `make network`, `make world`, `make eval`,
`make vision`, `make capmas`, `make ablations` and `make test` each run alone. `make app` serves the app on
http://127.0.0.1:5000.

Runtime measured on a 2-core container with a warm pip cache: **about 2 minutes 30 seconds**
for `make all` (download + network build + world + training 67 s, evaluation 45 s,
vision + CAPMAS check + tests 40 s). A cold `pip install` adds roughly 20 s. The evaluation seeds are fixed, so the
tables in this README come out identical on every run; the real-image work needs
`python3 scripts/fetch_data.py --mapillary 4` first, because those tiles are ~200 MB each
and are not downloaded by default.

## Results (mean of 3 simulation seeds)

Scored against the hidden ground truth: the latent incident rate in a six-month window that
no model ever sees.

> **The generator changed on 30 December 2026.** Crashes used to be a deterministic
> function of the observed attributes, so the model was inverting a formula. The incident
> rate now carries two unmeasured multipliers (a per-segment effect and an
> enforcement/behaviour factor), and every model is scored against the *achievable ceiling* -
> the best ranking the observed attributes **and the segment's own crash history** permit -
> not against 1.0. The table below is the
> current generator; the ablation table further down is still from the earlier one.
> Method and full sweep: `reports/method_note_ceiling.md`.

| Model | precision@10 | precision@25 | precision@50 | NDCG@25 | Spearman |
|---|---|---|---|---|---|
| Current practice (manager heuristic) | 0.20 | 0.24 | 0.31 | 0.61 | 0.53 |
| Hand-tuned deck weights (urban 26/22/18/15/10+9) | 0.03 | 0.03 | 0.07 | 0.37 | 0.40 |
| Learned: learning-to-rank on past decisions | 0.20 | 0.29 | 0.33 | 0.66 | 0.62 |
| Learned: outcome-calibrated, ranked by rate | 0.17 | 0.20 | 0.35 | 0.67 | 0.73 |
| **Learned: outcome-calibrated, ranked by expected incidents (deployed)** | **0.30** | **0.21** | **0.35** | **0.72** | **0.74** |
| Ceiling: best possible from observed attributes and history | 0.40 | 0.48 | 0.57 | 0.86 | 0.83 |
| Chance | 0.005 | 0.0125 | 0.025 | - | 0 |

`precision@k` = share of the model's top k that also sits in the true top k. **Sample size:
1,999 segments, 3 simulated seeds, a 6-month future window.** 95% intervals from 2,000
segment-level bootstrap resamples per seed: deployed p@25 0.213 [0.09-0.40] against the
manager rule's 0.240 [0.08-0.40] - not distinguishable at this sample size, which is why the
claim is made on rank correlation: deployed Spearman 0.738 [0.72-0.76] against the rule's
0.529 [0.50-0.56], and the ceiling's 0.833 [0.82-0.85]. `reports/bootstrap_ci.json`.

Three findings worth reading:

1. **The deck's urban weights do not transfer.** Applied to a national network the
   hand-tuned 26/22/18/15/10 score collapses to 0.05 precision@25 - worse than doing
   nothing structured. Urban weighting is not a national policy.
2. **Learning from decisions inherits the manager's blind spots** (0.25): the historical
   approvals never reveal speed, truck or junction effects, because the manager never used them.
3. **Fitting to outcomes with region interactions is what works** (NDCG@25 0.72, Spearman
   0.74, against a ceiling of 0.86 and 0.83). The learned weights show the regional split
   directly: junction density enters with +0.18 for urban segments and +0.53 interurban,
   speed +0.11 urban and +0.23 interurban, fog +0.41 overall.
4. **What the model beats the rule on is the ordering, not the top-25 list.** Once behaviour
   is unmeasured, the manager rule picks a top-25 set that overlaps the truth as well as the
   model does (0.24 vs 0.21); the model's advantage shows in NDCG and Spearman. The model
   keeps 88-90% of the ceiling's rank correlation at every setting of the hidden-SD sweep.

### What each component adds

`scripts/ablations.py` scores every rung the same way: once, at the end, against the hidden
six-month future. Nothing is tuned on the future. `precision@k` = share of the rung's top k
that sits in the true top k; the interval is a segment-level bootstrap, averaged over the
three seeds.

| Rung | p@10 | p@25 | p@25 95% CI | p@50 | NDCG@25 | change in p@25 |
|---|---|---|---|---|---|---|
| Baseline: 12-month incident count | 0.133 | 0.173 | 0.04-0.35 | 0.247 | 0.551 | - |
| Baseline: current practice (manager heuristic) | 0.200 | 0.240 | 0.08-0.40 | 0.313 | 0.606 | +0.050 [-0.107, +0.213] |
| + region-aware outcome model, ranked by rate | 0.167 | 0.200 | 0.07-0.35 | 0.353 | 0.671 | -0.029 [-0.213, +0.160] |
| **+ target alignment, ranked by expected incidents (deployed)** | **0.300** | **0.213** | **0.09-0.40** | **0.353** | **0.718** | **+0.027 [-0.107, +0.147]** |
| + stratified outcome calibration | 0.267 | 0.267 | 0.12-0.45 | 0.373 | 0.715 | +0.042 [-0.093, +0.200] |
| Comparator: iRAP-style star rating (our SRS) | 0.000 | 0.040 | 0.00-0.13 | 0.067 | 0.272 | not a rung |
| Camera feed, shipped fallback role | 0.300 | 0.213 | 0.08-0.40 | 0.353 | 0.718 | not a rung |
| Camera feed as primary condition | 0.267 | 0.213 | 0.09-0.37 | 0.313 | 0.698 | not a rung |

Reading it honestly:

- **The gain is in the ordering, not in the top-25 count.** Against the manager rule the
  learned model's NDCG@25 rises 0.61 -> 0.72 and its Spearman 0.53 -> 0.74, while its
  precision@25 is level (0.240 -> 0.213) and its own interval spans zero. Once behaviour is
  unmeasured, a fixed exposure-weighted rule lands as many true top-25 segments as the model;
  what the model adds is a better overall ordering. Rank correlation is the metric to read.
- **The 89% claim.** The model recovers 89% of the achievable ordering (Spearman 0.738 against
  the ceiling's 0.833; 95% interval on the share 0.87-0.91; per seed 0.896, 0.868, 0.892;
  88-90% at every setting of the hidden-SD sweep). The remaining 11% is unobservable by construction: it is the enforcement and
  driver-behaviour factor the generator applies and no open dataset carries. That sentence is
  the strongest honest claim the project has.
- **Outcome calibration does not improve the order** (0.213 to 0.267 p@25 but 0.718 to 0.715
  NDCG, 2 of 3 seeds up). It
  rescales the forecast so the displayed numbers are honest, which is why it is in the app,
  but it is not a ranking gain and is not counted as one.
- **The planner adds no measurable benefit** on this simulation: fixing the ranked list in
  order avoids 42.1 incidents under the medium budget, the MILP plan 41.5. What it adds is a
  plan that respects the budget, crew-day and coverage constraints explicitly, with a stated
  bound. Greedy ordering is slightly best of the three.
- **The camera is a null result in its shipped role and a small loss when used as the
  condition value** (NDCG@25 0.718 to 0.698) - the third time a filled-in field from an open
  source has cost more than it bought.
- **The published methodology, used as a ranking, is the weakest comparator we have.** The
  iRAP-style Star Rating Score alone reaches 0.040 precision@25 (NDCG 0.27) against 0.213
  (NDCG 0.72) for the deployed list, and its Spearman against the hidden truth is far below
  the model's. It ranks risk per vehicle and ignores how many vehicles there are, which
  is the same target-alignment point from the other direction. This is our approximation of the
  method on our attribute subset, not a certified rating, so it measures our implementation.

Full numbers, per-seed intervals and the paired bootstrap are in `reports/ablations.md`.

### Constrained planning

Every plan is scored with the hidden truth, so the planner's own estimate is never the
yardstick. `ranked` = fix the highest-scoring segments in order; `greedy` = best expected
effect per EGP; `milp` = exact constrained optimum under the model; `oracle` = optimum under
the hidden truth. Incidents avoided over the six-month horizon:

| Scenario | ranked | greedy | milp | oracle | best regret |
|---|---|---|---|---|---|
| Tight (EGP 30M, 150 crew-days) | 17.5 | **20.6** | 18.4 | 56.2 | 63.4% |
| Medium (EGP 80M, 400 crew-days) | 42.1 | **46.1** | 41.5 | 123.8 | 62.8% |
| Loose (EGP 200M, 900 crew-days) | 86.6 | **91.7** | 86.8 | 232.4 | 60.5% |

**Honest reading:** the optimiser does not beat rank-and-fix on this simulation. Greedy
ordering is best in all three scenarios; the MILP plan lands 1% behind the ranked list in the
medium scenario, 5% ahead in the tight one and level in the loose one, and all three sit
60-63% behind a perfect-information oracle. The planner's value is feasibility and a stated
bound - it respects budget, crew-days, crew skills and the coverage rule and never emits an
infeasible plan - not extra risk reduction. Reporting the weaker result rather than hiding it
is the point.

### iRAP-style star rating

Each segment is star-rated for vehicle occupants using the published Star Rating Score
structure (crash-type score = likelihood x severity x speed x flow x median traversability)
and the published vehicle-occupant bands (5 stars < 2.5, 4 < 5, 3 < 12.5, 2 < 22.5, 1 above).

| Star | Segments | Share | Indicative FSI crashes per billion veh-km (iRAP Appendix A, LMIC) |
|---|---|---|---|
| 5 | 57 | 2.9% | 10-60 |
| 4 | 127 | 6.4% | 10-60 |
| 3 | 521 | 26.1% | 30-160 |
| 2 | 726 | 36.3% | 80-600 |
| 1 | 568 | 28.4% | 200-600 |

35.3% of the network rates 3 stars or better. This is an approximation of the iRAP
vehicle-occupant model, **not a ViDA-certified rating**: iRAP codes ~60 attributes per 100 m
from survey imagery and calibrates against local crash data, and several of our inputs are
simulated. Sources: iRAP "How iRAP calculates Star Ratings" (model v3.10 bands) and the iRAP
"Guide to Producing Star Ratings and Safer Roads Investment Plans", Appendix A.

### Computer vision for pavement and lighting

`roadguard/vision.py` turns a road image into a pavement class (GOOD/FAIR/POOR, mapped to a
PCI estimate) and a lighting class, and feeds it into the score. The pipeline is real; the
**images are synthetic**, rendered from procedural asphalt, crack, pothole, patch and
lighting models, because no licensed labelled Egyptian road-image dataset is available
offline. Full report in `reports/vision_report.md`.

| Task | Accuracy | Baseline | Macro F1 | Notes |
|---|---|---|---|---|
| Pavement GOOD/FAIR/POOR, synthetic | 63.9% | 46.1% | 0.63 | MAE 9.8 PCI points; measures recovery of what the renderer drew, not real cameras |
| Lighting LIT/UNLIT, synthetic | 98.9% | 54.4% | 0.99 | close to separable on synthetic night frames; an upper bound |
| Pavement GOOD vs DEGRADED, **real Mapillary frames** | 77.4% | 71.6% | - | 576 hand-labelled frames, sequence-grouped CV; balanced accuracy 0.689, DEGRADED recall 0.50 |
| Lighting LIT/UNLIT, **real Mapillary frames** | 78.0% | 73.9% | - | same frames; balanced accuracy 0.677, LIT recall 0.90 |
| Synthetic models on the same real frames | 47.8% / 33.3% | - | - | they call almost every frame DEGRADED/UNLIT: no transfer |

Fed into the score, the vision output is a **noisier observation** than the inspection record
it replaces: precision@25 is 0.200 with the vision output against 0.213 with the simulated
inspection, a difference inside seed noise. So the pipeline uses the camera where the
inspection is missing or older than 12 months, and keeps the survey where it exists. That
choice is visible on every segment page in the "Real or simulated" panel, which names the
source of the pavement and lighting values.

### What did and did not improve the ranking

The ranking was attacked four ways (`scripts/experiment_ranking.py`, results in
`reports/ranking_experiment.json`). Nothing was tuned against the hidden truth: the model
sees the segment's own history, its covariates and the calendar, and the truth is used once,
to score the output.

| Variant | precision@10 | precision@25 | precision@50 | NDCG@25 |
|---|---|---|---|---|
| Ranked by rate (the previous behaviour) | 0.167 | 0.200 | 0.353 | 0.671 |
| **Ranked by expected incidents** | **0.300** | **0.213** | **0.353** | **0.718** |
| + temporal features (recency, trend, year-on-year) | 0.200 | 0.200 | 0.307 | 0.595 |
| + per-segment random intercept (Gamma-Poisson) | 0.233 | 0.213 | 0.340 | 0.658 |

The one real gain was target alignment. The model is trained on a rate per vehicle-km, but
the question the ranking answers is which segments will produce the most incidents, and
exposure varies more than sevenfold across the network. Ranking by rate put low-traffic
segments above high-traffic ones with the same risk per vehicle; ranking by expected
incidents is what the decision actually needs, and it lifts precision@10 from 0.167 to 0.300
and NDCG@25 from 0.671 to 0.718.

The other three did not work, and are reported rather than buried:

- **Per-segment random intercept.** The persistent unobserved effect is real in the
  simulation, but a Gamma-Poisson multiplier estimated from a segment's own monthly history
  correlates only 0.08 with the true latent effect at these counts, and it left NDCG@25 lower
  than the plain count model (0.658 against 0.718).
  The snapshot features already carry the trailing 12- and 24-month counts, so the residual
  the multiplier sees is mostly Poisson noise.
- **Temporal features.** Recency-weighted rate, trend and year-on-year ratio made the panel
  worse, for the same reason: they add variance the outcome cannot support.
- **Gradient boosting.** Hand-rolled depth-2 Poisson boosting (`roadguard/boosting.py`, no new
  dependency) ranked below the linear model on every metric under the earlier generator
  (precision@25 0.16 against 0.48) and was not re-run under the current one: the non-linearity
  did not pay for its variance at this sample size.

### Two-stage ranking, and a third asset type that failed

**A hybrid ranking was pre-registered and tested.** Stage 1 keeps the linear model's top N, stage
2 re-ranks those N with the learning-to-rank model, N fixed at 100/200/400 before the run. It does
what it was designed to do on average - precision@25 rises from 0.213 to 0.293 at N = 200 (0.307 at
N = 100) while Spearman stays at 0.738 to three decimals - but NDCG@25 falls from 0.718 to 0.677
and the paired p@25 interval spans zero (-0.120 to +0.253). The honest line: it raises coverage of
the true top-25 and keeps the network ordering, at the cost of top-of-list sequence, and the gain is
not statistically distinguishable at 25 items. `reports/two_stage.md`.

**Street flooding is the third asset type, and it did not survive testing.** 7,574 street units of
about 250 m in Alexandria and Cairo were built from open data (Copernicus GLO-30 elevation, slope
and a depression measure; OSM streets, landuse, drains and water; WorldPop population), with 20% of
units sitting more than 2 m below their 1 km surroundings. A news-derived incident record reached
50 events for 2014-2026 with a source URL each, 41 resolving to register streets and 243 street
units matched. Two pre-registered tests followed, both committed before they ran:

| Test | Precision@25 | Null 95th pct | AUC [95% CI] | Result |
|---|---|---|---|---|
| v1, all events | 0.000 | 0.080 | 0.501 [0.463-0.537] | flat |
| v2, rain-conditioned labels | 0.000 | 0.080 | 0.485 [0.446-0.523] | flat |

v2 added NASA POWER daily rainfall (an incident counts only if there was measurable rain on the day
or the day before, which dropped 13 of 50 events) and storm-day-first searching (which recovered
four events v1 had missed). Neither changed the answer. Both pre-registrations stated in advance
that a negative result is **not** evidence the physical proxies are wrong, because the labels are
news and at this event count label noise and absence of signal cannot be told apart. No further
variant was tried. `reports/flood_register.md`, `reports/flood_test.md`, `reports/flood_test_v2.md`.

Two data walls were hit and are documented: NASA POWER's ~50 km grid misses convective storms
(Cairo 2024-11-04 shows 0.0 mm despite documented flooding), and no anonymously downloadable 10 m
DEM covers Egypt, so elevation stays at 30 m and cannot resolve kerb-level ponding.

### Which inputs are real

| Field | Real coverage | Field | Real coverage |
|---|---|---|---|
| Geometry, name, class | 100% | AADT | 5.3% |
| Surface type | 54% | Street lighting | 2.3% |
| Lanes | 50% | Incidents, pavement, backlog, junctions, weather | 0% |
| Operating speed | 39% | | |

Traffic volume and pavement condition are what the ranking leans on (leverage 0.17 each,
everything else under 0.08). Filling pavement from OSM surface or the CV classes changes nothing
measurable: NDCG@25 0.697 (OSM surface) and 0.705 (CV classes) against 0.720 with the
simulated inspection, precision@25 0.240 and 0.227 against 0.213 - all inside the seed
spread. Under the earlier generator these looked like clear losses (0.480 to 0.347 and
0.387); that finding does not survive the generator change and is withdrawn. Traffic counts
behave the same way: perfect AADT on every segment scores 0.227 precision@25, counts with 35%
error 0.253, the shipped feed 0.213. Nothing separates them. Counts are worth having because
exposure is then measured rather than invented, not because the ranking moves. Full audit,
including what a GARBLT data request would ask for, in `reports/field_audit.md`.

- **Egyptian road-damage dataset** (HuggingFace, CC BY 4.0 / Apache-2.0): a detector
  trained on its 3,566 annotated images reaches 0.693 on the dataset's own validation split
  but 0.468 on its held-out split and 0.182 accuracy (0.473 balanced, chance) on our
  Mapillary frames, against 0.879 for the in-domain classifier on the frames it was trained
  on (sequence-grouped CV puts that classifier at 0.774 / 0.689). The
  domain gap is close-up distress photos versus wide dashcam views. Not adopted; written up
  in `reports/damage_detector.md`.
### Real imagery and the external crash check

- **Real Mapillary frames** (CC BY-SA 4.0): 576 hand-labelled Egyptian frames from twelve
  tiles, 2015-2025, models retrained on them, then run over every segment the mirror covers:
  a real pavement and lighting observation now exists on **227 segments (470 km, 11.4% of the
  network)** instead of 20. It does not improve the ranking - in its fallback role it changes
  nothing (only 9 covered segments have a missing or stale inspection record, none in the top
  25), and as a primary condition value it moves NDCG@25 from 0.718 to 0.698, a loss inside
  seed noise. A
  dashcam class is a noisier condition estimate than the inspection it would replace. The
  pass costs 35.7 GB of tiles (deleted afterwards), 28 s of compute, and 130 MB of kept frames. Pavement GOOD vs DEGRADED 77.4% (majority
  baseline 71.6%, balanced accuracy 0.689); lighting LIT vs UNLIT 78.0% (baseline 73.9%).
  The synthetic models score 47.8% and 33.3% on real frames - they do not transfer. Adding
  336 frames to the first 240 bought +3.1 points of balanced accuracy and halved the
  fold-to-fold spread, so more labelling of this imagery is near flat. Zero frames in 490
  judgeable ones show POOR pavement (rutting, potholes, missing surface), so the classifier
  stays binary: that is a property of the imagery, not a labelling shortcut. Details, the
  learning curve and the labelling rule are in `reports/realdata_report.md`.
- **Real traffic counts** where they exist: Transport for Cairo's 2024 Greater Cairo counts
  (open data, joinable by `osm_id`) give real AADT on 105 of the 1,999 segments (251 km). The
  ranking is unchanged to within seed noise (precision@25 0.213 either way) - the point is that
  exposure is measured rather than invented on those segments.
- **CAPMAS 2025 as the external check** (bulletin ref 71-21121-2025, cited, not redistributed),
  now a **pre-specified test** (`reports/capmas_prespec.md`, committed before it was run;
  result in `reports/capmas_test.md`). Ten named corridors cover 12.2% of network length.
  The model's top 50 puts 26% of its segments there (lift 2.14, hypergeometric p = 0.009) and
  its top 100 puts 29% (lift 2.39, p < 0.0001). **The pre-specified primary endpoint, k = 25,
  fails**: 6 of 25, lift 1.98, bootstrap interval 0.99-3.95, p = 0.094, below the null's 95th
  percentile. The earlier "4.9x" figure does not reproduce against the current ranking and is
  withdrawn. Per governorate our score tracks deaths per 100 km of network (+0.54 Spearman,
  95% CI 0.14-0.80) but not deaths per 100k population (-0.19, CI -0.56-0.24).
- **iRAP Egypt 2014** is a single comparison line only: 46% of their surveyed network rated
  3 stars or better, against 35% of ours, twelve years apart.

### Explanation grounding

- 9 sentences and 29 numbers per explanation; 100% of numeric claims traceable to the score
  payload, 0 unsupported claims in 120 explanations.
- Injected-hallucination set: 82.5% of corrupted explanations caught, 0% false alarms.
- Simulated LLM at a 50% error rate: flagged before display in the large majority of cases.

## How the pieces are built

**Simulation with hidden ground truth** (`roadguard/sim.py`). 36 months of history over the
real network: latent condition per segment, incidents drawn from a Poisson rate whose
coefficients are **per region** (`TRUE_COEF_BY_REGION`), plus an unobservable per-segment
effect. A simulated manager approves work monthly from a biased heuristic. The scoring code
never reads a latent variable; only `scripts/run_eval.py` does, and only to score.

**Learned weights** (`roadguard/models.py`). A Poisson GLM with an exposure offset on a lagged
panel, excluding months in which the segment was under work, with an interurban flag
interacted with speed, truck share, junctions and lighting so highway segments get their own
slope. A RankNet model fitted to the historical approve/reject decisions is included for
comparison.

**Real OSM attributes** (`scripts/build_network_national.py`). 12,302 motorway/trunk ways
fetched for Egypt, split into 1,999 segments, region-classified, with real `maxspeed`,
`lanes`, `surface`, `lit`, `bridge`, `tunnel`, `oneway` where tagged, and a `provenance` map
per segment.

**iRAP star rating** (`roadguard/irap.py`).

**Optimisation** (`roadguard/optimize.py`). 0/1 program solved with scipy's HiGHS MILP:
budget, total crew-days, crew-skill capacity scaled to the planner's crew-day allowance, one
intervention per segment, and a coverage rule for the ten highest-risk segments.

**Computer vision** (`roadguard/vision.py`, `scripts/run_vision_eval.py`). Image synthesis,
feature extraction (edge and texture statistics, dark-defect and thin-structure ratios,
contrast-normalised), multinomial logistic regression, held-out evaluation, and a
per-segment inspection pass that writes `data/vision_observations.json`.

**Numbers-grounded explanations** (`roadguard/explain.py`). Deterministic backend always
available; any OpenAI-compatible endpoint plugs in with `ROADGUARD_LLM_BASE_URL`,
`ROADGUARD_LLM_API_KEY`, `ROADGUARD_LLM_MODEL`, and every LLM sentence is verified against
the payload or replaced by the template.

## Honest limitations

- The incident generator is synthetic: these numbers validate the method, not Egyptian roads.
- Real OSM attributes cover 40-52% of segments for speed, lanes and surface, and 2% for
  lighting. Missing values are simulated from the regional profile and flagged.
- The star rating is an approximation of the iRAP model, not a certified rating.
- The vision module is trained and evaluated on synthetic images; its accuracy is a pipeline
  check, not a claim about performance on real camera footage.
- The planner's own "incidents avoided" figure is optimistic relative to the hidden truth;
  the evaluation's true-benefit numbers are the ones to quote.
- Regret against a perfect-information oracle is 63-69% nationally: the benefit model, not
  the solver, is the binding constraint.

## Screenshots

| Risk overview (national map) | Segment detail, evidence and grounding |
|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Segment](docs/screenshots/segment.png) |

| Segment with the vision feed in use | Maintenance plan |
|---|---|
| ![Vision](docs/screenshots/segment_cv.png) | ![Plan](docs/screenshots/plan.png) |

| SAP orders and approval | Live maintenance orders read from the SAP sandbox |
|---|---|
| ![Orders](docs/screenshots/orders.png) | ![Live SAP orders](docs/screenshots/sap_live_orders.png) |

| Data readiness: what is real, what is missing, what it costs |
|---|
| ![Readiness](docs/screenshots/readiness.png) |

| Audit trail |
|---|
| ![Audit](docs/screenshots/audit.png) |

| About the data: what is real, what is simulated, licences, limits |
|---|
| ![About](docs/screenshots/about.png) |

| Arabic interface, RTL | Arabic maintenance plan |
|---|---|
| ![Arabic overview](docs/screenshots/index_ar.png) | ![Arabic plan](docs/screenshots/plan_ar.png) |

## Run it

```bash
pip install -r requirements.txt
python scripts/build_network_national.py   # rebuild the network from data/osm_egypt.json
python scripts/run_eval.py                 # evaluation report + trained models
python webapp/app.py                       # http://localhost:5000
```

Docker: `docker build -t roadguard . && docker run -p 8080:8080 roadguard`
python scripts/run_vision_eval.py            # vision models + reports/vision_report.md
Tests: `python -m unittest discover -s tests -v`   (46 tests)

## SAP layer: mock today, real OData client ready

The app talks to SAP through one narrow surface: `Assets`, `Teams`, `Materials`, and the
maintenance-order draft set. That surface is served by the in-memory mock, and every response
says so (`"backend": "mock"`).

`webapp/sap_client.py` adds the other side of it: a small OData V2/V4 client (metadata
discovery, list, get, create, basic or bearer auth) behind a gateway that uses a real service
when one is configured and falls back to the mock when it is not, or when the service does not
expose the entity sets the app needs. Configure it with:

```
ROADGUARD_SAP_BASE_URL   e.g. https://sandbox.api.sap.com/s4hanacloud
ROADGUARD_SAP_SERVICE    e.g. /sap/opu/odata/sap/API_MAINTENANCEORDER
ROADGUARD_SAP_TOKEN      API key or bearer token (or ROADGUARD_SAP_USER / _PASSWORD)
```

`GET /sap/api/v1/$metadata` then reports `_backend` and the discovered entity sets. The client
is tested against recorded OData responses (V2 and V4 envelopes, metadata parsing, the missing-
entity-set failure, the fallback path) and **has not been run against a live SAP system yet**:
SAP's BTP trial environment was offline when it was written, and the Business Accelerator Hub
sandbox needs an SAP ID. Until a live call succeeds, this README, the About page and the API
all describe the SAP layer as a mock.

## Mock SAP API

Header `X-API-Key: demo-sap-key-2026` (override with `ROADGUARD_SAP_API_KEY`).

```
GET  /sap/api/v1/$metadata
GET  /sap/api/v1/Assets | Teams | Materials
POST /sap/api/v1/MaintenanceOrderDrafts        (Idempotency-Key supported)
POST /sap/api/v1/MaintenanceOrderDrafts('<id>')/Approve
GET  /sap/api/v1/MaintenanceOrders
```

## Layout

```
roadguard/        config (regional profiles), simulation, features, models, irap,
                  optimiser, explainer, closed-loop feedback
scripts/          build_network_national.py, run_eval.py
webapp/           Flask app, templates, static assets, SQLite store
data/             network, world, trained models, SQLite database
reports/          eval_results.json, eval_report.md
docs/screenshots/ screenshots of the running app
tests/            simulation, features, models, planner, explainer, iRAP and SAP API tests
```
