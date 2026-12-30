# Kilometre-level CAPMAS test: feasibility, and why it is not run

**Outcome: the km-level test is not supportable against this network. No protocol was written
and nothing was scored.** The instruction was to establish resolution before scoring and to say
so rather than force a test; this is that report.

## 1. What the source actually contains

Downloaded 30 Dec 2026: CAPMAS *Annual Bulletin of Car and Train Accidents 2025*, ref
71-21121-2025, 61 pages, 8.7 MB, `metadata.capmas.gov.eg/en/index.php/catalog/814/download/2406`.
Text extracted with `pdftotext -layout`. The bulletin is cited and not redistributed.

Table 26, "Most dangerous points on the roads, ambulance points and the number of cars for the
year 2025", is the relevant table. It lists about 29 numbered roads. For each road it gives the
governorates it crosses and a free-text list of named dangerous points: villages, bridges,
factories, checkpoints, mosques, cemeteries, sometimes a km value.

- **Point phrases in the table: roughly 250-470** depending on how multi-clause cells are split.
- **Phrases carrying an explicit kilometre value: 38 occurrences, 27 distinct values**:
  4.5, 10, 19, 20, 25, 28, 30, 35, 40, 50, 55, 60, 62, 65, 67, 70, 75, 80, 90, 100, 109,
  120, 145, 155, 190, 200, 230, plus one range ("between 80 and 45").
- The rest are landmarks with no distance. They cannot be placed without geocoding each name,
  and village names repeat across governorates.

## 2. Which markers sit on a road this network contains

Attributed by reading each occurrence in context (governorate column plus road-name cell):

| Road (bulletin) | km markers | In our network? |
|---|---|---|
| Cairo-Suez desert (road 1) | 4.5, 109 | corridor present, 8 segments, 17.1 km |
| Cairo-Alexandria desert (road 4) | 55, 60 | present, 36 segments, 80.8 km |
| Cairo-Aswan western desert (road 7) | 62, 80, 90, 120 | present, 30 segments, 58.2 km |
| Aswan-Abu Simbel-Toshka (road 21) | 75, 155 | no segments |
| Manfalut-Tenida (road 23) | 100 | no segments |
| Aswan-Wadi Alaqi (road 28) | 30, 100 | no segments |
| Wadi El Natrun-Alamein | 25, 65 | no segments |
| Mahwar El Dabaa (road 33) | 40 | no segments |
| New Valley roads | 10, 20, 25, 35, 40, 50, 65, 70, 80, 100, 120, 145, 190, 200, 230 | no segments |
| Red Sea coastal, South Sinai (road 41, 5) | 19, 100, 50 | no segments |

**Eight markers fall on roads our network nominally contains. Thirty fall on roads it does not
contain at all.** The network is 1,999 units sampled along national corridors, not a complete
road inventory; the New Valley and Sinai roads are simply absent.

## 3. Why the eight cannot be placed

Placing "km 55" needs a continuous chain along the road with a known km datum. Our corridor
segments give neither:

| Corridor | Segments | Total km | Connected components | Largest component | Median gap between consecutive units |
|---|---|---|---|---|---|
| Cairo-Suez desert | 8 | 17.1 | 8 | 2.3 km (14%) | - |
| Cairo-Alexandria desert | 36 | 80.8 | 30 | 5.2 km (6%) | 10.6 km |
| Cairo-Aswan western desert | 30 | 58.2 | 26 | 6.2 km (11%) | - |
| Cairo-Alexandria agricultural | 35 | 69.4 | 27 | 5.5 km (8%) | - |

The network stores 2 km units sampled from the corridors. Only 526 of the 1,999 segments share
an endpoint with any other segment. A km value measured from a datum at one end of a 220 km road
therefore cannot be mapped onto a set of disconnected 2 km pieces whose own positions along the
road are unknown: the placement error is unbounded, not merely wide.

**Markers that resolve to a network segment with a defensible tolerance: 0 of 8.** Resolution by
cumulative length would be inventing positions, which is the one thing this project has been
careful not to do since the crossing-register error.

## 4. What this means

- The corridor-level test in `reports/capmas_test.md` stands unchanged as the project's external
  check: primary endpoint at k = 25 failed, secondary endpoints at k = 50 and k = 100 passed.
- The external validation answer for the project is that result. It cannot be sharpened with
  this source against this network, and no amount of re-running the corridor test differently
  would change it.
- The source is not the limitation: the bulletin is finer-grained than we used. **Our network is
  the limitation** - it samples corridors rather than representing them.

## 5. What would make the km-level test possible

1. Build the corridor geometry as continuous OSM ways (not 2 km samples) for the ten named
   routes, so chainage can be measured from a stated datum (normally the Cairo end).
2. Then 8 markers could be placed within a stated tolerance of roughly one segment length.
3. Even then, 8 points support a point-hit test with very wide intervals, not a k = 25 ranking
   test: the null probability of a top-25 list containing any one point is 25/1999, so the
   expected number of hits under the null is about 0.1 per marker.

That is a build of the network, not a re-run of the test, and it should be its own piece of work
with its own pre-registration if it is ever done.
