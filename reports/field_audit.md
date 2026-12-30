# Which inputs are real, which are invented, and which gap is worth chasing

Measured on the shipped network (1,999 segments) with the deployed model.
Machine-readable version: `reports/field_audit.json`,
`reports/realfields_experiment.json`.

## 1. Coverage: what is real today

| Field | Real | Segments | Note |
|---|---|---|---|
| Geometry, name, highway class | 100% | 1,999 | OpenStreetMap |
| Surface type | 54% | 1,087 | OSM `surface`; 4,723 ways country-wide |
| Lanes | 50% | 999 | OSM `lanes` |
| Operating speed | 39% | 773 | OSM `maxspeed` |
| Traffic volume (AADT) | 5.3% | 105 | Transport for Cairo 2024 counts, joined by `osm_id` |
| Street lighting | 2.3% | 46 | OSM `lit`; 519 ways country-wide |
| Incidents | 0% | 0 | simulated |
| Pavement condition | 0% | 0 | simulated inspection |
| Maintenance backlog and orders | 0% | 0 | simulated |
| Junction density, fog, truck mix, drainage | 0% | 0 | simulated |
| Costs, crews | 0% | 0 | simulated |

OSM dead ends, checked on the raw extract: `smoothness` exists on 3 ways in the
whole country, `width` on 27, `turn:lanes` on 82. There is nothing more to take
from OSM tags for pavement or geometry.

## 2. Leverage: which fields the score actually leans on

Neutralise one feature at a time (replace it with its mean) and measure how much
the ranking changes (1 - Spearman against the full ranking).

| Feature | Field | Source today | Weight x sd | Leverage |
|---|---|---|---|---|
| log_aadt | traffic volume | 5% real | 0.678 | 0.174 |
| pci_deficit | pavement condition | simulated | 0.086 | 0.168 |
| backlog_norm | maintenance history | simulated | 0.187 | 0.077 |
| junction_norm | junctions | simulated | 0.132 | 0.063 |
| fog_index | weather | simulated | 0.083 | 0.047 |
| eb_log_rate | incident history | simulated | 0.024 | 0.038 |
| light_deficit | lighting | simulated | 0.025 | 0.003 |

Two fields dominate: traffic volume and pavement condition. Everything else moves
the ranking by less than 8%.

## 3. What happened when the gaps were filled

Each variant replaces only the observation the model sees; the hidden truth is
untouched, so this is the deployment question exactly.

| Variant | precision@10 | precision@25 | precision@50 | NDCG@25 |
|---|---|---|---|---|
| Baseline (simulated inspection) | 0.367 | 0.480 | 0.553 | 0.865 |
| OSM surface mapped to a PCI prior | 0.133 | 0.347 | 0.440 | 0.772 |
| Mapillary CV pavement class | 0.167 | 0.387 | 0.393 | 0.770 |
| Both | 0.167 | 0.387 | 0.393 | 0.770 |

Regenerate with `python3 scripts/experiment_realfields.py` (writes
`reports/realfields_experiment.json`). The script also has a `realistic_inspection` switch that
degrades the simulated inspection itself (PCI error sigma 12, 40% of segments not inspected in
the last year) for the question "what if the inspection record were realistic rather than
exact"; it is off by default and the numbers above are the exact-inspection case.

Read plainly: **the simulated inspection is a better observation than any open
substitute**. OSM surface says asphalt, not how worn the asphalt is; the CV class
is a three-way bucket from 311 segments. Neither carries the within-class
variation the model needs. Filling these gaps with what is actually obtainable
makes the product worse, not better.

## 4. Traffic volume is the field worth chasing

AADT is the highest-leverage input and the least covered (5.3% real).

| AADT observation | precision@25 |
|---|---|
| Feed as shipped | 0.480 |
| Perfect AADT on every segment | 0.480 |
| AADT with 35% log-normal error | 0.413 |

Regenerate with `python3 scripts/experiment_aadt.py` (writes
`reports/aadt_experiment.json`); the model is retrained on each variant.

So counts pay off asymmetrically: getting them wrong by a third costs 0.07
precision@25, while having them perfect on every segment buys nothing measurable
over the shipped feed. The value of a count is avoiding a bad one. Every
additional counted segment is real exposure in a model whose top feature is
exposure, and the 105 segments with real counts are the only place exposure is
measured rather than invented.

## 5. Other open sources checked

| Source | Status |
|---|---|
| Transport for Cairo 2024 counts | **Used.** 145 directional segments, 128 OSM ways, joins by `osm_id`, open licence. Beyond the 105 matched segments the survey does not reach our inter-urban network. |
| TfC vehicle occupancy, passenger and vehicle flow datasets | Same 60 survey locations; adds no new national coverage. |
| CAPMAS "Survey of Roads and Bridges" | Exists in the CAPMAS catalogue. The mirror I tried is gated (HTTP 401) and I could not confirm its contents or licence; not used. |
| CAPMAS road accident bulletin 2025 | Used for the external check (black spots, governorate totals); no segment-level crash records. |
| EGY_PDD, a multi-sensor Egyptian pavement distress dataset (2025, Multimedia Tools and Applications) | Real labelled Egyptian distress images - the most promising fix for the CV module's weak real-image accuracy. Not yet obtained; the paper is paywalled at the publisher. |
| "Forecasting AADT in Egypt through socio-economic indicators" (2026, IJEASOU) | Method paper, not a dataset. Could supply an AADT prior where no count exists; unverified. |
| World Bank / AfDB project datasets | The iRAP 2014 report is the only road-condition product they published for Egypt; no pavement or count datasets. |
| Governorate open data portals | Cairo, Giza and Alexandria publish budgets and services, not road condition or counts. |
| GARBLT | Publishes network maps and project news, no data. See below. |

## 6. What a data request to GARBLT would need

GARBLT (الهيئة العامة للطرق والكباري), Ministry of Transport. Public contact:
info@garb.gov.eg, +202 19487, Nasr City, Cairo. The unit that owns the iRAP work
is the road-safety side of the authority; the maintenance sector holds the
condition surveys, and the information centre the counts.

Ask for, in this order (the first item makes the rest usable):

1. **The link reference system** - link IDs and km posts for the corridors, so any
   data can be joined to geometry. Without this, a spreadsheet of PCI values is
   unusable.
2. **Pavement condition** - the latest PCI or RDI survey per link, with survey
   dates and the method used.
3. **Traffic** - AADT and classified counts per link, with the count year.
4. **Crashes** - geocoded records by km post for the same corridors (injury
   severity, date, vehicle types).
5. **iRAP** - the ViDA coding files behind the 2014 assessment, and any later
   star-rating work.

How to send it: a formal letter on university or company letterhead to the
Chairman, naming the academic supervisor, listing the corridors, stating the
purpose (research, no commercial use), and offering to share the results and to
credit the authority. Ask for a data-sharing agreement rather than a one-off
file, and offer to accept aggregate or anonymised data. I could not find a
public freedom-of-information route for Egypt that would compel release, so the
realistic path is the letter plus a memorandum of understanding; personal data
is separately restricted by the data-protection law, so asking for aggregated
crash records rather than case files is both easier and more appropriate.

## 7. Recommendation

Chase traffic counts first: highest leverage, lowest coverage, and the only field
where a real value demonstrably changes the number. Then geocoded crash records,
which would replace a simulated incident history with an observed one. Pavement
condition is the second-highest lever but the open substitutes are worse than
what the model already has, so it is worth pursuing only through a real survey -
GARBLT, or the EGY_PDD dataset for the camera path.
