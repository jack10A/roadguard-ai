# Rail: the final answer on predictive validity

Four independent attempts, each with a better exposure measure than the last, all scored
against real Egyptian accident counts and none of them passing. This is the closed result.

## The four tests

| Exposure used | Region rank correlation with CAPMAS 2025 | Mean absolute regional error |
|---|---|---|
| OSM track-km x crossing density, scale on 2024 | -0.49 | 20.8 |
| Real national 894 trips/day, split by track count and usage | -0.60 | 21.2 |
| Real per-station timetables (649 stations), trains per segment | -0.14 | 21.1 |
| Same timetables, segments assigned by ENR's own area labels | -0.26 | 18.6 |

Plus a location test with a different data source: of 14 placeable real accidents from
2016-2026, one falls in the model's top 25 segments.

## What the last test settles

The regional assignment was genuinely wrong in our favour of Cairo: our latitude heuristic
gave the Central region 2,185 km where ENR's own station areas give it 1,038 km, and it
moved 1,147 km out of Central into the Delta and the south. Correcting it changed the
correlation from -0.14 to -0.26 and the error from 21.1 to 18.6. So the region boundary
was a real error, it was worth fixing, and fixing it does not rescue the model.

## The residual pattern, stated plainly

The Middle Region carries the most train accidents of any region in 2025 (41) on 529 km of
network, and every model we built predicts it lowest (17.4). The South carries 17 accidents
on 1,517 km and every model predicts it near the top (50.0). Traffic does not explain this:
the Middle Region has fewer trains per km than the Cairo approaches. What plausibly drives
it - informal crossings, trespass, single-track working, and reporting practice - is not in
any open dataset at segment level, and the one variable we can measure (level crossings in
OSM) is itself incompletely mapped.

## What the project claims for rail, and what it does not

- Claims: the engine generalises. The same registry, solver, constraint set, audit trail and
  explanation layer run on a second asset type with no change to the method. Rail plans are
  feasible, costed and explainable, and the simulated evaluation shows the method works
  inside its own world.
- Does not claim: that the rail ranking finds where Egyptian train accidents happen. Four
  exposure definitions and two independent external datasets say it does not, and the
  binding constraint is missing district-level exposure and missing segment-level incidents,
  neither of which exists in the open record.

## The last attempt: a plain exposure index, no learned model

Rather than keep fitting a ranking, the index an engineer would draw on a map:

    index = level crossings x road traffic within 1 km x population within 1 km of the line

Level crossings from OSM (4,670), population from WorldPop 2020 Egypt at 1 km (183,701
populated cells assigned to the network, 3,672 of 4,128 segments have population beside
them), road traffic from the road model's own AADT where a counted road is within 1 km and
an OSM class weight elsewhere.

Validated the way an engineer would: do the 14 real accident sites land in the top decile?

| Score | In top decile (of 4,128) | In top 25 | Median rank of a real site |
|---|---|---|---|
| Learned rail model | 2 / 14 | 1 / 14 | 2,486 (60th percentile) |
| Crossings x traffic x population | 4 / 14 | 1 / 14 | 1,274 (31st percentile) |
| Crossings x traffic | 4 / 14 | 1 / 14 | 1,097 (27th percentile) |
| Population only | 2 / 14 | 0 / 14 | 1,046 (25th percentile) |

The index doubles the model's top-decile hits, 4 against 2, where chance would give 1.4.
But the median real accident site sits at the 31st percentile of the index - below the
middle of the ranking - and three variants were tried, so a one-sided binomial p of 0.044
is not a result to lean on. The honest reading is that neither the model nor the index
locates Egyptian rail accidents: a handful of crossings are caught, and the typical
accident site is mid-to-low in every ranking we built.

## On 14 points

The regional test never had 14 points; it had **6**, one per ENR operating region (the 14
is the count of individually located accidents, a different and smaller test). With 6
points the 5% critical value for a rank correlation is 0.89, so no ordering short of
perfect could have been significant. The -0.49 and -0.26 figures were descriptions of a
mismatch, never statistical tests, and the report should have said so at the time.

## Closed

Rail's claim is the engine, not the ranking. The registry, solver, constraint set, audit
trail and explanation layer run unchanged on a second asset type; rail plans are feasible,
costed and explainable. What does not exist is a validated way to say which Egyptian rail
segment is more dangerous than another, and the binding constraint is data: no open
district-level exposure, no open segment-level incident record, and OSM crossing and
attribute coverage too incomplete to substitute.

## Going back for the data

The closed answer above assumed the open record was exhausted. It was not, and this
section records what was actually obtained when we went looking.

**CAPMAS.** The Annual Bulletin of Car and Train Accidents 2025 is free and public. Its
train tables run at one level only: the six ENR operating regions (table 30), plus
responsibility and cause breakdowns (tables 28-31). Car accidents are published by
governorate; train accidents are not. There is no per-incident table and no km post.
Granularity: six regions, which is where this report started.

**Arabic news archives.** Youm7, Masrawy, Al-Masry Al-Youm, Al-Watan, Ahram, El-Balad,
Cairo24, Maspero, plus AP, BBC and DW, searched year by year 2014-2026: **60 located
accidents** collected with date, place, what happened and the source URL
(`data/rail_incidents_expanded.json`), against the 20 of the first pass. 44 of the 60
place at a named station on the network; 16 name only a governorate or a village with no
station node and are not placed.

**Level crossings.** Deriving crossings from road and rail geometry, rather than trusting
OSM tags, finds **4,642 crossings where 2,251 are tagged on segments**, and puts at least
one crossing on 1,040 segments against 951. The gap is real: OSM crossing coverage is
incomplete by roughly half. The derived candidates have not each been checked against
satellite imagery, and the derivation cannot tell a level crossing from a bridge, which
shows up in the test below.

## The index against the enlarged set

| Crossings | Incidents in top decile | Expected by chance | Median percentile of a real site |
|---|---|---|---|
| OSM tagged | 8 / 44 | 4.4 | 35.7 |
| Geometry-derived | 5 / 44 | 4.4 | 33.5 |

With 44 placed accidents the index puts 18% of real sites in the top decile where chance
gives 10% (one-sided binomial p = 0.068), and the median real site sits at the 36th
percentile. That is better than the model and better than chance, and it is still not a
locator: half the real accidents are outside the top third of the ranking, and the result
is not significant at 5%.

The derived crossings do worse than the tagged ones, which is informative rather than
disappointing: geometry counts every place a road crosses the rail alignment, including
bridges and flyovers, so a more complete crossing layer without classification adds noise
rather than signal.

## Where that leaves the claim

Unchanged, and now with the search documented. The engine generalises; the ranking has no
demonstrated predictive validity. The binding constraints are district-level exposure and
segment-level incidents, and neither is published: CAPMAS stops at six regions and the
news record yields tens of located accidents, not hundreds.

## Working the problem: four steps, four numbers

**1. Classifying the derived crossings.** Of 4,642 derived crossings, 4,116 are at grade
and 526 are grade-separated by OSM bridge or tunnel tags. Using only the at-grade layer
made the plain index *worse*: 2 of the 32 accident-bearing segments land in the top
decile, against 8 of 44 incidents for the tagged layer. A cleaner crossing layer is not
a better predictor, which says the crossing count is not the binding term.

**2. Do accidents actually sit at crossings?** Yes, weakly. Distance from each of the 44
located accidents to the nearest at-grade crossing: median **2.14 km**, with 11.4% within
100 m, 22.7% within 500 m and 31.8% within 1 km. Random points on the network give a
median of 3.63 km (90% of permutation draws between 2.50 and 6.06), permutation
p < 0.001. So accidents cluster near crossings relative to chance, but most of them are
kilometres away from one, because the placement is at the station named in the report, not
at the crossing.

**3. Metrics an engineer would use.** 44 accidents on 32 of 4,128 segments; base rate
0.78%. Precision at k, k fixed before the run:

| k | Plain index hits | Precision | Lift | Poisson (5-fold spatial CV) hits | Precision | Lift |
|---|---|---|---|---|---|---|
| 10 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 25 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 50 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 100 | 1 | 0.010 | 1.3x | 3 | 0.030 | 3.9x |
| 412 | 2 | 0.005 | 0.6x | 6 | 0.015 | 1.9x |

The Poisson model uses length as an offset, is fitted on four spatial blocks and scored on
the fifth. Its coefficients: population 0.299, traffic 0.038, **crossings -0.045**, length
-2.94. Population carries the signal; crossings carry none. At the scale that matters to an
engineer - a shortlist of 25 or 50 segments to inspect - neither method finds a single real
accident site.

**4. Severity weighting.** Weighting each accident by 1 + 0.2 per stated death, **4% of
the total severity weight falls in the top decile** against 10% expected. On the measure
that matters most, the index is worse than chance.

## What each step changed

| Step | Effect on the result |
|---|---|
| Classified crossings | Made the plain index worse (2 of 32 segments against 8 of 44 incidents) |
| Crossing-proximity test | Confirmed weak clustering (p < 0.001) but a median distance of 2.14 km |
| Precision at k + Poisson CV | Found the only positive signal: 3.9x lift at k = 100, from population |
| Severity weighting | 4% of severity weight in the top decile against 10% expected |

The honest number for the report: at k = 100 the Poisson model puts 3 real accident
segments in a shortlist of 100 where chance gives 1, and it puts none in a shortlist of 25.
That is a weak, population-driven signal, not a locator, and it is worse than chance once
severity is weighted.

## Tightening the accident locations, and what it did to the result

The previous section ended with a plausible excuse: accidents were pinned to the station
named in the report, so a median 2.14 km from the nearest crossing might be our error, not
the railway's. So the locations were tightened.

Each report was read for the positional cue it carries and placed at the point the text
supports, with the precision class kept in the data:

| Precision class | Accidents | How it was placed |
|---|---|---|
| exact | 22 | report names a level crossing; placed at the crossing nearest the named place |
| between_stations | 0 | no report in the set says "between stations X and Y" |
| village | 19 | village or landmark found in the OSM gazetteer, projected onto the rail alignment |
| station_only | 2 | only a station name is supported |
| unplaced | 17 | a governorate or a place not in the gazetteer; not placed |

41 of 60 accidents moved out of station-only. The proximity test before and after:

| Subset | n | Median km to nearest at-grade crossing | Within 100 m |
|---|---|---|---|
| station only (the old treatment) | 2 | 4.80 | 0% |
| village or landmark | 19 | 3.22 | 0% |
| named crossing | 22 | 0.00 | 100% (at a crossing by construction - not evidence) |
| all placed | 43 | 0.00 | 51.2% |

The named-crossing subset cannot be used to test proximity, because those points were
placed on crossings. The usable comparison is the village subset, and it did not sharpen
anything: a median 3.22 km from a crossing, with none within 100 m.

Precision at k on the better-located subset (22 accidents on 17 segments):

| k | All placed (43) | Lift | Better-located (22) | Lift |
|---|---|---|---|---|
| 25 | 0 | 0.0x | 0 | 0.0x |
| 50 | 1 | 2.43x | 0 | 0.0x |
| 100 | 2 | 2.43x | 0 | 0.0x |
| 412 | 6 | 1.77x | 2 | 1.18x |

Tightening the locations made the ranking **no better** - slightly worse on lift. That
kills the measurement-error explanation: the accidents really are not where a
crossings x traffic x population index puts them, and putting them at the right crossings
does not help, because the index's other terms push dense urban segments to the top
regardless.

Note also that 17 of 60 accidents could not be placed at all once the loose name matching
was removed - the earlier 44-of-60 placement depended on substring matches that put
Matrouh and Sharqia on the same Sinai station. The honest placed count is 43.
