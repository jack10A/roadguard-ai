# Rail: anchoring the model to real CAPMAS counts

The first rail model invented exposure (trains per day, track condition) and so reproduced its own generator. This version takes exposure from OSM - track-km and level crossings per region, both real - and a structural rate fixed a priori:

```
accidents_region = scale x track_km_region x (1 + 0.35 x crossings_per_km_region)
```

`scale` is the only fitted quantity and it is fitted on the **2024 national total (220)**. The model is then scored against **2025** (170 nationally, table 30 by region). No parameter sees 2025.

| Region | track-km | crossings | crossings/km | predicted 2025 | actual 2025 | error |
|---|---|---|---|---|---|---|
| Central | 2185 | 807 | 0.369 | 74.5 | 36 | +38.5 |
| East Delta | 888 | 503 | 0.566 | 32.1 | 16 | +16.1 |
| West Delta | 816 | 212 | 0.260 | 26.9 | 19 | +7.9 |
| Mid Delta | 873 | 490 | 0.561 | 31.6 | 41 | -9.4 |
| Mid Region | 398 | 87 | 0.219 | 12.9 | 41 | -28.1 |
| South | 1334 | 152 | 0.114 | 41.9 | 17 | +24.9 |

- **Region rank correlation with 2025: -0.49** (track-km only: -0.49, crossing-density only: -0.20).
- Mean absolute regional error: 20.8 accidents.
- National scale error: the model predicts 220 against 170 actual, i.e. **+29%** - a structural exposure model cannot see a 23% year-on-year drop.

## What this means for rail

The regional allocation is weak out of sample (rank correlation -0.49 across six regions, with a 20.8-accident mean error and a +29% national scale bias). Six regions is a very small sample: a rank correlation over six points moves a long way on one region.

**Within a region there is no real segment-level accident record in the open data**, so the within-region ranking cannot be validated. It uses the factors we actually have - level-crossing density, curvature, bridges and tunnels, distance to stations, track type - and its only check is agreement with a crossing-density-only ranking, which is not evidence that it is right.

So the honest claim the rail side can make is narrow: **expected accidents can be allocated to ENR operating regions from real exposure, to within about a third, and ranked within a region by documented risk factors whose ordering is untested.** It cannot claim to identify which segments will have accidents, and the road side's precision@k numbers have no rail equivalent that means the same thing.

## Within a region

| Region | segments | rank correlation with crossing density | top-10 overlap |
|---|---|---|---|
| Central | 1676 | 0.47 | 0% |
| East Delta | 577 | 0.52 | 10% |
| West Delta | 424 | 0.32 | 60% |
| Mid Delta | 599 | 0.70 | 20% |
| Mid Region | 214 | 0.72 | 100% |
| South | 638 | 0.16 | 70% |

The composite uses level-crossing density (weight 0.50), curvature (0.20), bridges and tunnels (0.10) and closeness to a station (0.20), all real OSM fields. It agrees with crossing density alone at about 0.6 rank correlation, so the other factors reorder the list without any evidence that the new order is better: there is no segment-level accident record to check it against.

## Adding the real national train total

OSINT (see `reports/rail_osint.md`) found a real national exposure figure: **894 daily train
trips** (ENR chairman, Dostor, 3 Mar 2024; ~900/day per the transport ministry via Daily News
Egypt, 2026), on a network of c. 9,570 km (EBRD, 2024). That replaces the invented "trains per
day" with a real national total.

Allocating those 894 trips to segments by track count and line usage, then to regions as
train-km, gives a rank correlation with the 2025 regional counts of **-0.60** - worse than
track-km alone (-0.49) and worse than crossing density (-0.20). Mean absolute regional error
21.2 accidents.

So the real national total does not fix the regional allocation, because the thing that is
missing is not the national scale but the **split by operating district**, which no open source
publishes: ENR's own train-km by district is the field the model needs and cannot get.
