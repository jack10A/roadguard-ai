# Data readiness check

A one-page test for whether open data can support place-level risk modelling for a given country
and asset type. It exists because three asset types in this project gave three different answers
and the difference was never the modelling.

Run it before fitting anything. It costs about a day and it predicts the answer.

## The five tests

| # | Test | Threshold | How to measure |
|---|---|---|---|
| 1 | Asset geometry and the attributes the model uses | ≥ 95% coverage | Count assets with geometry, class and the model's inputs present |
| 2 | A real condition or state signal at scale | ≥ 50% of assets with a real measurement | Count assets whose condition field came from a survey or sensor, not a generator or a proxy |
| 3 | Place-level incident record | ≥ 100 place-resolved events, ≥ 50% resolvable to a named asset | Geocode incidents; count those matching a named street or asset |
| 4 | Environmental covariates finer than the hazard scale | DEM ≤ 5 m for street-scale ponding; rainfall ≤ 10 km for convective storms | Check the product's native resolution, not its interpolated one |
| 5 | An independent external check that can pass | One place-level source, pre-specified | Write the protocol before running it, including the falsification rule |

## What the three cases scored

| Test | Roads | Rail | Street flooding |
|---|---|---|---|
| 1 Geometry and attributes | pass (100% OSM) | pass (network mapped) | pass (street network) |
| 2 Real condition signal | **fail** (pavement 0% real, lighting 2.3%, AADT 5.3%) | **fail** (crossing register ~1/3 complete) | **fail** (elevation 30 m, no rain in the register) |
| 3 Place-level incidents | **fail** (none; CAPMAS corridors only) | **fail** (43 of 60 placeable, 22 exact) | **fail** (50 events, 31 street-resolved) |
| 4 Covariates finer than the hazard | pass (segment scale) | pass | **fail** (no open 10 m DEM; 50 km rainfall) |
| 5 External check passes | **fail at the primary endpoint** | **fail** (four exposure definitions negative) | **fail** (two pre-registered tests flat) |

**Verdicts**: roads - ordering claim only; rail - no claim; street flooding - no claim.

Two of three would have been stopped at test 2 or 3, before any model was fitted.

## Using it on a new case

1. Measure the five quantities. Write the numbers down before modelling.
2. Compare to the thresholds. Any failure at test 2 or 3 means the model will be scored against a
   generator or a news archive rather than against the world; say so in advance.
3. If tests 1-4 pass and test 5 is possible, the modelling is worth doing. If test 5 is not
   possible, the result will not be externally checkable, whatever it says.

## Limits of the check itself

The thresholds come from three cases in one country. They are a starting discipline, not a
validated instrument. Test 4's numbers are the resolution at which the hazard operates, not a
statistical result: street ponding is a kerb-scale phenomenon and convective storms are
tens-of-kilometres phenomena, so a product coarser than those cannot see them whatever the model
does.
