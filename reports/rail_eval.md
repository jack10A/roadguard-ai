# Rail evaluation

Three seeds (20261230, 20260101, 20260704). Every ranking is scored once, at the end, against the hidden six-month future that no model saw. `precision@k` = share of the ranking's top k that sits in the true top k by expected accidents.

| Ranking | precision@10 | precision@25 | precision@50 | NDCG@25 | Spearman |
|---|---|---|---|---|---|
| Current practice (worst track, crossings) | 0.033 | 0.067 | 0.120 | 0.188 | 0.433 |
| Level crossings per km only | 0.033 | 0.067 | 0.093 | 0.189 | 0.364 |
| Fitted model, ranked by rate per train-km | 0.167 | 0.240 | 0.340 | 0.509 | 0.777 |
| **Fitted model, ranked by expected accidents (deployed)** | 0.367 | 0.587 | 0.653 | 0.842 | 0.930 |
| Oracle (hidden truth) | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

## Per seed

| Seed | segments | expected accidents | realised | model p@25 | current practice p@25 |
|---|---|---|---|---|---|
| 20261230 | 4128 | 311.4 | 317 | 0.68 | 0.08 |
| 20260101 | 4128 | 306.8 | 298 | 0.56 | 0.08 |
| 20260704 | 4128 | 282.4 | 271 | 0.52 | 0.04 |

## Reading it

The deployed rail ranking puts 0.587 of its top 25 in the true top 25, against 0.067 for current practice. Interval per seed: 0.52-0.84; 0.40-0.72; 0.36-0.72.

Caveat that belongs with every rail number: OSM tags line speed on 2% of segments and track count on 4%, so the model leans on simulated values for those two more heavily than the road model does. The rail network is also much smaller than the road network, so the top-25 metrics are noisier.

## External check: CAPMAS 2025 train accidents by ENR region

The bulletin (ref 71-21121-2025, table 30) reports **170 train accidents in 2025** with 39 deaths
and 139 injured, split over Egyptian National Railways' six operating regions: Central 36, East
Delta 16, West Delta 19, Mid Delta 41, Mid Region 41, South 17.

Our segments are geographic, not ENR districts, so each is mapped to the nearest operating region
by position and OSM region label. That mapping is approximate; this is a directional check.

| Region | our segments | our km | share of network | share of our top 25 | CAPMAS share of accidents | lift |
|---|---|---|---|---|---|---|
| Central | 1676 | 2184.8 | 40.6% | 52% | 21.2% | 1.28 |
| East Delta | 577 | 888.2 | 14.0% | 24% | 9.4% | 1.72 |
| West Delta | 424 | 816.3 | 10.3% | 4% | 11.2% | 0.39 |
| Mid Delta | 599 | 873.2 | 14.5% | 16% | 24.1% | 1.10 |
| Mid Region | 214 | 398.0 | 5.2% | 4% | 24.1% | 0.77 |
| South | 638 | 1334.0 | 15.5% | 0% | 10.0% | n/a |

**Rank correlation between our mean score per region and CAPMAS accidents per region:
-0.09** - essentially none. Central takes 52% of our top 25
against 21% of the real accidents; the Mid Region carries 24% of the real accidents but only 4% of
our top 25; the South gets none of our top 25 and has 10% of the accidents.

The model also expects **186.7 accidents in six months against
CAPMAS's 85** (170 a year halved), so the simulated rate is
about 2.2x the real one.

What this means, stated plainly: the rail ranking is strong against its *own* hidden truth and
disagrees with the real regional accident pattern. The reason is visible in the inputs - trains per
day and track condition are simulated, and the simulated exposure field carries no regional
structure, so the model reproduces the truth we generated rather than the railway that exists.
Agreement here would have been weak evidence for the same reason; disagreement is the honest
signal that the rail simulation lacks the operational data (traffic density, crossing protection,
staffing) that actually drives ENR's regional pattern. The road pipeline's CAPMAS check does not
have this problem because road traffic counts are real on 105 segments and the network is far
larger.
