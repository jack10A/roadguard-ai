# Real rail incidents against the rail ranking

Seed 20261230. 20 incidents compiled from news and the Wikipedia lists for 2016-2026; 14 placed at a named station, 6 could not be placed.

| Top-k segments | Incidents inside | Share of incidents | Share of network km | Lift |
|---|---|---|---|---|
| top 10 | 0/14 (0/11 distinct) | 0% | 0.3% | 0.0x |
| top 25 | 1/14 (1/11 distinct) | 7% | 0.8% | 8.9x |
| top 50 | 1/14 (1/11 distinct) | 7% | 1.6% | 4.6x |
| top 100 | 1/14 (1/11 distinct) | 7% | 2.9% | 2.4x |

## How to read it

- The incident set is the news-visible subset of 170-220 accidents a year: fatal and multi-casualty events are over-represented, minor ones almost never appear. A hit rate here is a sanity check on location, not evidence of calibration.
- Each incident is placed at the station named in the report, so placement is accurate to a station, not to a km post; several reports name only a district.
- The rail model has no demonstrated regional validity (see reports/rail_calibration.md), so a poor hit rate here is consistent with what the CAPMAS test already showed.

Not placed: Giza (2016-01-31), Khorshid (2017-08-11), Tahta (2021-03-26), Toukh (2021-04-18), Mallawi (2022-06-17), El-Bostan (2022-06-23)
