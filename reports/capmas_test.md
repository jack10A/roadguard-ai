# CAPMAS 2025 external test: result

Pre-specified in `reports/capmas_prespec.md`, committed as `6aba5e4` before this was run.
Script `scripts/capmas_test.py`, machine output `reports/capmas_test.json`. Current shipped
model, current network (1,999 segments, 4,199 km), 259 segments (510 km, 12.2% of network
length) on the ten named corridors.

## Verdict: the pre-specified primary endpoint fails

| Endpoint | Hits in top k | Share | Base share (by length) | Lift | Lift 95% CI | Hypergeometric p | Null 95th pct count | Result |
|---|---|---|---|---|---|---|---|---|
| **k = 25 (primary)** | **6 / 25** | **0.240** | **0.122** | **1.98** | **0.99 - 3.95** | **0.094** | **7** | **not significant - claim falsified** |
| k = 50 (secondary) | 13 / 50 | 0.260 | 0.122 | 2.14 | 1.32 - 3.46 | 0.0088 | 12 | significant |
| k = 100 (secondary) | 29 / 100 | 0.290 | 0.122 | 2.39 | 1.65 - 3.13 | 0.00001 | 20 | significant |

The pre-specified rule was: enrichment is claimed only if the k = 25 hit count exceeds the
null's 95th percentile and the lift is at least 1.5. The observed count is 6 against a
threshold of 7, and the bootstrap interval on the lift contains 1.0. **By the rule written
before the test, the enrichment claim fails at the list length the app displays.** The
secondary endpoints at k = 50 and k = 100 do clear the null comfortably, so the honest summary
is: the model's longer lists are enriched on the named corridors, its top 25 is not
demonstrably enriched at this sample size.

## The 4.9x figure previously quoted does not reproduce

The earlier check (`reports/capmas_check.json`) reported 15 of the top 25 on the corridors, a
lift of 4.94. Re-running the same construction against the current ranking gives 6 of 25. The
corridor set, the name matching and the base share (0.122) are identical; the ranking is what
changed. The 4.9x figure was measured on an earlier state of the model and is withdrawn. It
must not be quoted.

## Governorate correlation

| Comparison | Spearman | 95% CI (bootstrap over 27 governorates) |
|---|---|---|
| Our mean segment risk vs CAPMAS deaths per 100 km of our network | **0.538** | 0.135 - 0.796 |
| Our mean segment risk vs CAPMAS deaths per 100k population | -0.194 | -0.561 - 0.235 |

The per-100-km correlation is positive with an interval excluding zero, though wide. The
per-100k correlation is negative and its interval spans zero: we do not reproduce a
population-normalised relationship, and should not imply one. The earlier quoted 0.57 is
consistent with this run (0.538); it is the same correlation with a different sample of seeds.

## What this establishes, and what it does not

Establishes: the model's top 50 and top 100 land on the routes the national statistical agency
names as most dangerous at roughly twice their share of the network, and that is unlikely to be
chance given the pre-specified null.

Does not establish:

- **Point-level accuracy.** The source names ten routes, not crash locations. A segment on a
  named corridor counts whether or not it is the dangerous part of it.
- **Independence from exposure.** Both our model and CAPMAS favour traffic-heavy inter-urban
  routes. Agreement there is expected from exposure alone.
- **Anything about most of the network.** 87.8% of network length is not on a named corridor
  and this test says nothing about it.
- **A precision-like claim.** This is a coverage test of the top of the ranking against a
  coarse external list, not a validation of the score.

The pre-specified failure at k = 25 stands as the result. It is not re-run with a different
corridor set, a different base share or a different k to obtain a pass.
