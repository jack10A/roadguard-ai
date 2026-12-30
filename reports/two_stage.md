# Two-stage ranking: result

Pre-specified in `reports/two_stage_prespec.md`, committed as `155765a` before the run. Script
`scripts/experiment_two_stage.py`, output `reports/two_stage.json`. Three seeds, shipped setting.

## Verdict: the two objectives trade off, and the hybrid does not get both

| Ranking | p@25 | p@50 | NDCG@25 | Spearman |
|---|---|---|---|---|
| Deployed (linear, ranked by expected incidents) | 0.213 | 0.353 | **0.718** | 0.738 |
| **Hybrid, N = 100** | **0.307** | **0.387** | 0.693 | 0.738 |
| **Hybrid, N = 200 (primary)** | **0.293** | 0.367 | 0.677 | 0.738 |
| Hybrid, N = 400 | 0.293 | 0.333 | 0.669 | 0.737 |
| Ceiling (attributes + history) | 0.480 | 0.573 | 0.862 | 0.833 |

Paired bootstrap over segments, hybrid minus deployed:

| N | Δp@25, 95% interval | ΔSpearman, 95% interval |
|---|---|---|
| 100 | -0.120 to +0.253 | -0.0002 to +0.0002 |
| 200 (primary) | -0.120 to +0.253 | -0.0008 to +0.0006 |
| 400 | -0.147 to +0.267 | -0.0029 to +0.0019 |

The pre-registered rule for "gets both" required the Δp@25 interval to sit entirely above zero
and ΔSpearman not to fall materially. The first condition fails at every N: the interval spans
zero by a wide margin, because precision@25 at 25 items is a noisy statistic and the paired
differences swing by a quarter of the list between resamples.

## What the point estimates say

The hybrid does what it was designed to do on average: **precision@25 rises from 0.213 to 0.293
at N = 200 (and 0.307 at N = 100), a gain of 38-44%, while Spearman is unchanged to three decimal
places.** Ordering the whole network is preserved because only the top N is re-ordered, and that
re-ordering is where the ranker is better.

It is not free. **NDCG@25 falls from 0.718 to 0.677**: the ranker puts more true top-25 segments
into the list but orders them worse inside it, so the top of the list gains coverage and loses
sequence. That is the trade-off, visible in the metrics rather than inferred.

## Reading it honestly

- The honest statement is: **"a two-stage hybrid raises precision@25 from 0.21 to 0.29 and leaves
  the network ordering unchanged, at the cost of NDCG@25 (0.72 to 0.68); at 25 items the gain is
  not statistically distinguishable from zero."**
- No claim that the hybrid is better rests on this run. The point estimates favour it on the
  metric it targets and disfavour it on the one it does not, and the intervals do not settle it.
- The ceiling comparison is unchanged and unflattering either way: the best of these rankings
  reaches 0.307 against a ceiling of 0.480 on p@25, and 0.693-0.718 against 0.862 on NDCG.
- N was fixed at three values in advance and the primary was N = 200. N = 100 looks slightly
  better on p@25; that is not used to rescue the primary, and no claim is made from it.
