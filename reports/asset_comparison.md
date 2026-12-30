# What a pound buys: road against rail

Seed 20261230. One solver, one constraint set, two asset types. Each plan is scored by the model's estimate and against that asset type's own hidden truth.

| Scenario | Asset | Orders | Spend (EGP) | Avoided (model) | Avoided (true) | EGP per true event | Share of network risk |
|---|---|---|---|---|---|---|---|
| tight | Roads | 25 | 18,922,300 | 141.9 | 18.7 | 1,011,347 | 0.80% |
| medium | Roads | 66 | 50,438,550 | 314.7 | 42.8 | 1,179,849 | 1.82% |
| loose | Roads | 147 | 113,419,880 | 563.5 | 90.3 | 1,255,756 | 3.85% |
| tight | Rail | 18 | 29,951,600 | 10.1 | 7.4 | 4,047,514 | 2.38% |
| medium | Rail | 42 | 79,999,300 | 16.4 | 12.2 | 6,535,891 | 3.93% |
| loose | Rail | 89 | 199,971,400 | 24.0 | 19.1 | 10,469,707 | 6.13% |

## How to read it

- The rail network is 6,494 km of track against 4,199 km of road, but a train accident and a road incident are different events with different severity, so the two 'avoided' columns are not commensurable. The usable comparison is **EGP per event avoided inside each simulation**, and the share of that network's own risk a budget removes.
- Both sides are simulated: road incidents from the road generator, train accidents from the rail one. Neither is a real accident record.
- The rail model's external check is weak (CAPMAS regional correlation -0.09, see `reports/rail_eval.md`), so its cost-per-event figure is the least trustworthy number in this table.

