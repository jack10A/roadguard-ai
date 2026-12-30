# Trains per day per line, from real station timetables

Source: egypttrains.com station pages, 649 stations with a daily train count (site last updated 3 Dec 2026). 90 of them matched an OSM station by name.

Segments with two matched endpoints: 2000, one: 1013, none (median fallback): 1115.

Implied mean trains per day across the network: **31.8** (the national figure from ENR is 894 trips/day, so this counts services per segment, not departures).

| ENR region | km | train-km/day | Predicted 2025 | Actual 2025 | Error |
|---|---|---|---|---|---|
| Central | 2185 | 79,510 | 84.6 | 36 | +48.6 |
| East Delta | 888 | 18,041 | 19.2 | 16 | +3.2 |
| West Delta | 816 | 22,207 | 23.6 | 19 | +4.6 |
| Mid Delta | 873 | 28,357 | 30.2 | 41 | -10.8 |
| Mid Region | 398 | 12,792 | 13.6 | 41 | -27.4 |
| South | 1334 | 45,886 | 48.8 | 17 | +31.8 |

**Rank correlation with the 2025 regional counts: -0.14.** Mean absolute regional error 21.1 accidents. National scale fixed on 2024, so the national error is the year-on-year drop (+29.4%).


### Adding level-crossing density

| ENR region | crossings/km | Predicted 2025 | Actual 2025 |
|---|---|---|---|
| Central | 0.369 | 85.5 | 36 |
| East Delta | 0.566 | 20.6 | 16 |
| West Delta | 0.260 | 23.1 | 19 |
| Mid Delta | 0.561 | 32.3 | 41 |
| Mid Region | 0.219 | 13.1 | 41 |
| South | 0.114 | 45.4 | 17 |

Rank correlation with crossing density added: **-0.14**, mean absolute regional error 20.5.

## How to read it

- The station counts are real published timetables, not a model. A segment's service count is the lower of its two nearest stations, because a train stopping at both must run between them.
- Station counts include all services that stop, so a busy commuter station on a short line can outrank a long-distance trunk station. That is the correct measure of traffic on the segment, not of distance travelled.
- The regional test is unchanged and still out of sample: one parameter fixed on 2024, scored on 2025.

