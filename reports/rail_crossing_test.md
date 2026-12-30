# Do real rail accidents happen at level crossings?

Derived crossings: 4,116 at grade, 526 grade-separated (road or rail tagged bridge/tunnel). 1,040 segments carry at least one at-grade crossing.

Distance from each of 44 located accidents to the nearest at-grade crossing:
median **2.14 km**; 11.4% within 100 m, 22.7% within 500 m, 31.8% within 1 km.

Null: random points on the network give a median of 3.63 km (90% of draws between 2.50 and 6.06). Permutation p = 0.000.

## How to read it

- A p value near 1 means real accidents are no closer to crossings than random points, and no crossing-based index can work; a small p means they cluster, and the index has something to rank on.
- Classification uses OSM bridge/tunnel tags only. A grade-separated crossing whose bridge is untagged is counted as at grade, which makes the at-grade layer noisier, not cleaner.

