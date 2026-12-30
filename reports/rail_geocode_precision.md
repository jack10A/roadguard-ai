# Tightening the accident locations

60 reports, 43 placed.

| Precision class | Count |
|---|---|
| exact | 22 |
| between_stations | 0 |
| village | 19 |
| station_only | 2 |
| unplaced | 17 |

Accidents moved out of station-only: **41** (22 at a named crossing, 19 at a village or landmark).

## Distance to the nearest at-grade crossing

| Subset | n | Median km | Within 100 m | Within 1 km |
|---|---|---|---|---|
| station only (before) | 2 | 4.795 | 0.0% | 0.0% |
| village or landmark | 19 | 3.217 | 0.0% | 26.3% |
| named crossing (placed AT a crossing: circular) | 22 | 0.0 | 100.0% | 100.0% |
| all placed | 43 | 0.0 | 51.2% | 62.8% |
| exact + between-stations | 22 | 0.0 | 100.0% | 100.0% |

## Precision at k, tagged-crossing index

| k | All placed | Lift | Better-located | Lift |
|---|---|---|---|---|
| 10 | 0 | 0.0x | 0 | 0.0x |
| 25 | 0 | 0.0x | 0 | 0.0x |
| 50 | 1 | 2.43x | 0 | 0.0x |
| 100 | 2 | 2.43x | 0 | 0.0x |
| 412 | 6 | 1.77x | 2 | 1.18x |

Better-located subset: 17 segments carry 22 accidents.

