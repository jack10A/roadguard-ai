# Crossing register, widened to every road class

**2,916 crossings**: 703 formal (primary, secondary, tertiary) and 2,213 informal (residential, service, track, path, unclassified).

Protection: **unknown for all of them.** Nothing here is a risk score; the ranking is exposure only.

## Do the accidents sit near crossings that were missing before?

| Measure | Old register (trunk only) | Widened register |
|---|---|---|
| Median distance, accident to nearest crossing | 0.0 km | 0.616 km |
| Accidents within 100 m | 22/43 | 6/43 |
| Accidents within 1 km | 27/43 | 30/43 |

Accidents that moved from more than 1 km away to within 100 m: **6**.

## The worst informal crossings by exposure

| Rank | Crossing | Road class | Traffic proxy | Population within 1 km | Nearest station |
|---|---|---|---|---|---|
| 41 | XC-0041 | residential | 0.12 | 369,417 | 0.07 km |
| 81 | XC-0081 | residential | 0.12 | 281,728 | 1.24 km |
| 98 | XC-0098 | residential | 0.12 | 230,104 | 1.5 km |
| 99 | XC-0099 | residential | 0.12 | 230,104 | 2.27 km |
| 100 | XC-0100 | residential | 0.12 | 230,104 | 1.94 km |
| 108 | XC-0108 | residential | 0.12 | 208,689 | 1.65 km |
| 118 | XC-0118 | residential | 0.12 | 197,296 | 0.53 km |
| 119 | XC-0119 | residential | 0.12 | 197,296 | 0.26 km |
| 120 | XC-0120 | residential | 0.12 | 197,296 | 0.6 km |
| 121 | XC-0121 | residential | 0.12 | 197,296 | 0.44 km |

## A correction

The first register (2,335 crossings) was derived with a test against the infinite line of each rail chord, which counted intersections on extensions far from the railway: its top entry sat 49 km from the nearest chord of its own rail segment. That register is superseded by this one, which requires the intersection to fall inside both chords and indexes rail chords over every cell they touch. The numbers above compare against the old layer only to answer the coverage question.

## Limits

- Traffic is a road-class proxy for every crossing here; the counted AADT belongs to the separate trunk layer and is not carried across.
- Rail yard, siding and spur tracks are excluded, so a street crossing a yard is not counted.
- Protection remains unknown: free satellite at 0.3-0.6 m/pixel does not separate a barrier from tarmac, and street-level coverage of crossings is three crossings with no local frames.

