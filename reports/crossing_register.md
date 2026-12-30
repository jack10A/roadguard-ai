# Crossing register: which crossings are busy, and what we could not find out

2335 distinct at-grade crossings, derived from road and rail geometry. Ranked by exposure: road traffic at the crossing times population within 1 km.

## What each crossing carries

| Field | Source | Status |
|---|---|---|
| coordinates, rail segment | OSM geometry | real |
| road class, AADT | OSM tag / Transport for Cairo counts where a counted road is at the crossing | real where counted, class weight elsewhere |
| population within 1 km | WorldPop 2020 Egypt 1 km | real |
| distance to nearest station | OSM stations | real |
| ENR region | nearest station's published ENR area | real assignment |
| protection (barrier, lights, none) | imagery | **not determined** |

## Protection: what happened when we tried

The classification was attempted from free imagery and did not succeed:

- Satellite tiles at zoom 18 (about 0.6 m per pixel) and zoom 19 (0.3 m) were fetched for a
  sample of the highest-ranked crossings and for the crossings where accidents happened.
  At that resolution a boom barrier, a gate and a plain road surface are not reliably
  distinguishable, and half the samples are dominated by embankments, flyovers and shadow.
- Street-level imagery: the local Mapillary index holds 3,509 frames, 32 of them within 50 m
  of a crossing, covering 3 distinct crossings - and the image files for those are not in the
  local mirror.

So protection is recorded as **unknown for all 2,335 crossings** rather than guessed. An
honest register of what is known beats a fabricated column: the ranking below is exposure,
not risk, and it says so.

## The ten busiest crossings

| Rank | Crossing | Region | Road class | AADT at crossing | Population within 1 km | Nearest station |
|---|---|---|---|---|---|---|
| 1 | X-2270 | Central | trunk | 91205 | 483,649 | 1.19 km |
| 2 | X-2272 | Central | trunk | 91205 | 483,649 | 1.19 km |
| 3 | X-1700 | West Delta | trunk | 71893 | 443,904 | 1.07 km |
| 4 | X-1708 | West Delta | trunk | 71893 | 443,904 | 1.5 km |
| 5 | X-1709 | West Delta | trunk | 71893 | 443,904 | 1.47 km |
| 6 | X-2280 | Central | trunk | 63364 | 483,649 | 1.18 km |
| 7 | X-2282 | Central | trunk | 63364 | 483,649 | 1.18 km |
| 8 | X-1699 | West Delta | trunk | 71893 | 369,417 | 1.06 km |
| 9 | X-1701 | West Delta | trunk | 71893 | 369,417 | 1.14 km |
| 10 | X-1315 | Central | motorway | 86482 | 288,988 | 3.56 km |

## Coverage, and one thing it tells us

All 22 of the 22 accidents the reports place at a named crossing fall inside this register - but that is circular: those accidents were placed at crossings derived from the same road geometry, so it measures the join, not the coverage.

What is not circular and matters more: **every crossing in this register is on the trunk or
motorway network**, because that is the only road geometry in the pipeline. The minor rural
roads where most Egyptian crossing collisions happen are not in this layer at all, so the
register covers the busiest roads and misses the ones the accident record is full of.

