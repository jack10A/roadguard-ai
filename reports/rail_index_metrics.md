# Rail index, measured the way an engineer would

44 located accidents on 32 distinct segments of 4,128. Base rate: 0.78% of segments carry an accident.

| k | Plain index: hits | Precision | Lift | Poisson (5-fold spatial CV): hits | Precision | Lift |
|---|---|---|---|---|---|---|
| 10 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 25 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 50 | 0 | 0.000 | 0.0x | 0 | 0.000 | 0.0x |
| 100 | 1 | 0.010 | 1.3x | 3 | 0.030 | 3.9x |
| 412 | 2 | 0.005 | 0.6x | 6 | 0.015 | 1.9x |

Poisson coefficients (log link, length as offset): intercept -2.914, log1p_crossings -0.045, log1p_population 0.299, log1p_traffic 0.038, log1p_length -2.941

Severity: 4% of the total severity weight (1 + 0.2 per stated death) falls in the top decile.

## How to read it

- Precision at k is the share of the top k segments that carry a real accident; lift is that divided by the base rate. k values were fixed before the run.
- The Poisson model uses exposure as an offset and is fitted on four blocks, scored on the fifth, so no segment is scored by a model that saw it.
- With 44 events over 4,128 segments the counts are small: a lift of 2x on k=100 is 8 hits against 4 expected, and that is the precision of the estimate.

