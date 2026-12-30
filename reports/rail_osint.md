# Rail OSINT: what is actually obtainable

Searched for the two fields the rail model is missing - real train frequency and real
incident records - plus the international statistics bodies.

## 1. Train frequency: obtainable at national level, not per line

| Figure | Value | Source | Date |
|---|---|---|---|
| Daily train trips (all services) | **894 trips/day** | ENR chairman Mohamed Amer, interview in Dostor | 3 Mar 2024 |
| Daily passengers | ~1.2 million | same interview | 3 Mar 2024 |
| Trains operating daily | ~900, with ~1,000 locomotives and 4,000 railcars | Daily News Egypt via Zawya, quoting the transport ministry | 2026 |
| Daily passenger services | 920 | Roger Farnworth, citing ENR statistics | 2026 |
| Passengers per weekday | 1.4 million | World Bank feature on Egyptian railways | 14 Nov 2023 |
| Passengers per day / year | 0.86M/day, 313.7M/year | EBRD project document, ENR 10th Ramadan link | 20 Nov 2024 |
| Network length | c. 9,570 km (EBRD); 10,000 km (World Bank); 60% in the Delta and Nile valley | EBRD / World Bank | 2024 / 2023 |
| Stations | 705 | EBRD | 2024 |

**What this gives:** a defensible national exposure figure - roughly **900 train trips a day**
across ~9,600-10,000 km of route. **What it does not give:** any split by line, district or
region. No open source publishes train-km per ENR operating region.

## 2. OSM route relations: effectively absent

An Overpass query for `route=train` and `route=light_rail` relations in the Egypt bounding box
returns **26 relations**, of which most are Israeli lines clipped by the box; one Egyptian line
(the Alexandria-Aswan corridor) is mapped as a route relation, with no frequency tags. OSM
therefore cannot supply trains per day, and it cannot even supply a service inventory.

No GTFS feed for Egyptian rail was found (Transitland carries Cairo public transport operators,
not ENR mainline rail).

## 3. Rail incident records: news archives only, not a dataset

No open dataset of Egyptian rail accidents exists at segment level. What exists:

- **CAPMAS, Annual Bulletin of Car and Train Accidents** - the authoritative count: 170 train
  accidents in 2025, 220 in 2024, by ENR operating region for 2025 only, with causes
  (level-crossing, collisions, derailments, person accidents). No location finer than region.
- **News archives** (Ahram, Youm7, Masrawy, Enterprise, Egypt Independent, Reuters/AP) carry
  individual accident reports with a date, a line name, sometimes a nearest station or km post,
  casualties and cause. They are extractable by hand or by scraping, but they are unstructured,
  duplicative across outlets, and biased towards fatal or spectacular events: a handful of
  well-located incidents a year, against 170-220 recorded accidents.

**What this gives:** a possible validation set of a few dozen geocodable incidents over a decade -
enough to check whether a ranking puts its top segments near real accidents, not enough to fit or
calibrate a model on.

## 4. UIC, World Bank, AfDB

- **UIC** publishes `Railisa` (the UIC statistics database) and a `Synopsis` of members' data;
  Egypt is not a UIC member, and the public extracts do not carry Egypt.
- **World Bank** has Egypt rail figures in project documents and features (passenger counts,
  network length, traffic density) but no line-level train-km or accident data.
- **AfDB** has no Egypt rail statistical series that is open.

## What can be wired, and what it is worth

1. **National train exposure (894 trips/day)** - real, citable, and it replaces the invented
   "trains per day" field with a real national total. Allocating it to segments still requires an
   assumption (track count, line usage), so regional exposure remains modelled.
2. **Incident-level validation set from news** - buildable, slow, and small. It would let the rail
   ranking be checked against real accident locations for the first time, at the cost of a manual
   extraction pass.
3. **No per-region train-km exists in the open record.** That is the field the model needs and
   cannot get, and it is the honest reason the regional out-of-sample test fails.
