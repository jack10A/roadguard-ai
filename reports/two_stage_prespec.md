# Pre-registered: does a two-stage ranking get both objectives?

Written and committed before the run. The two objectives are in tension in the current results:
the linear outcome model orders the whole network best (Spearman 0.738) while the
learning-to-rank model does better at the very top (precision@25 0.293) and orders worse
(Spearman 0.616). This tests whether a hybrid gets both.

## The hybrid

Stage 1: rank all 1,999 segments with the deployed model (outcome-calibrated linear, ranked by
expected incidents) and keep a fixed top N.
Stage 2: re-rank only those N by the learning-to-rank score.

**N is declared in advance at three separate settings: 100, 200 and 400.** These are three
pre-declared experiments, not a sweep to pick a winner from. N = 200 is the primary; 100 and 400
are secondary and reported beside it.

## Endpoints and decision rule

For each N, per seed, with a 2,000-resample paired bootstrap over segments:

- precision@25, precision@50, NDCG@25 and Spearman for the hybrid, the deployed model and the
  ceiling (attributes + history, as in `reports/method_note_ceiling.md`);
- paired differences hybrid - deployed for precision@25 and for Spearman, with 95% intervals.

**"Gets both" is declared only if, at the primary N = 200:**

1. the paired difference in precision@25 has a 95% interval entirely above 0, and
2. the paired difference in Spearman has a 95% interval whose lower bound is at or above -0.01
   (no material loss of ordering).

Anything else is reported as the trade-off holding. Secondary settings are reported with their
intervals and are not used to rescue the primary: if N = 200 fails and N = 100 passes, the result
is stated as "the primary failed; N = 100 passed" and no claim rests on it.

## Why this is not tuning

The hybrid has no free parameters beyond N, and N is fixed here. Nothing is fitted on the
evaluation window. If the hybrid fails, that is the answer: the two objectives trade off.

Script: `scripts/experiment_two_stage.py`. Output: `reports/two_stage.json`, `reports/two_stage.md`.
