# Rail regions: our approximation against ENR's own area assignment

649 stations carry an ENR area from egypttrains; 90 matched our OSM stations by name, which reassigns 3453 of 4128 segments (the rest keep the latitude/longitude heuristic).

| Region | km, our latitude heuristic | km, ENR station area | Change |
|---|---|---|---|
| Central | 2,185 | 1,038 | -1,147 |
| East Delta | 888 | 1,367 | +479 |
| West Delta | 816 | 1,295 | +478 |
| Mid Delta | 873 | 748 | -125 |
| Mid Region | 398 | 529 | +131 |
| South | 1,334 | 1,517 | +183 |

| Region | Predicted 2025 | Actual 2025 | Error |
|---|---|---|---|
| Central | 56.5 | 36 | +20.5 |
| East Delta | 31.3 | 16 | +15.3 |
| West Delta | 30.8 | 19 | +11.8 |
| Mid Delta | 33.9 | 41 | -7.1 |
| Mid Region | 17.4 | 41 | -23.6 |
| South | 50.0 | 17 | +33.0 |

**Rank correlation with CAPMAS 2025: -0.26.** Mean absolute regional error 18.6 accidents.

## How to read it

- This is the same test as before with one thing changed: which region a segment belongs to. Exposure is the real station timetable count, the scale is fixed on CAPMAS 2024, and the score is 2025.
- Menoufia stations carry a combined Central Area/Middle Delta label on the source site; they are assigned to Mid Delta here.

