# Method note: a simulated ground truth with a known ceiling

**Status:** the road-side headline numbers quoted elsewhere in this repository (precision@25
0.480, precision@10 0.367, NDCG@25 0.864) come from an earlier generator that made crashes a
deterministic function of the observed attributes. This note records what changed, why, and
what the honest numbers are afterwards. The ceiling was corrected on the same day after a
first version ignored the crash-history channel; the corrected definition and numbers are
below, and the earlier (too narrow) ceiling is shown only where it explains the discrepancy.

## 1. The defect

The generator drew incidents from a Poisson rate that was a fixed function of the segment's
observed attributes plus one small latent term (`RANDOM_EFFECT_SD = 0.10`, about 10% on the
log rate). Everything that drove crashes was in the feature vector. A model with the right
functional form could therefore recover the generator almost exactly, and it did: 0.86
NDCG@25 against a rule that scores 0.20. That number measured *the model's ability to invert
a formula we wrote*, not its ability to find dangerous roads in Egypt. The leak test in
`reports/leakage.md` confirmed the model was not reading the answer key directly, which is a
different question from whether the answer key was the only thing in the world.

## 2. The fix

Two unmeasured components now multiply the rate, on the log scale:

```
log lambda_i = b_region + sum_k b_k x_ik  +  u_i  +  e_i
```

- `x_ik` - the observed attributes (pavement condition, AADT, lighting, curvature, drainage,
  night share, maintenance backlog, bridge, speed, truck share, junction density, fog).
- `u_i ~ N(0, 0.10)` - a small per-segment latent term (unchanged).
- `e_i ~ N(0, sigma)` - **new**: enforcement intensity and driver behaviour. No open dataset
  for Egypt carries these, and two roads that match on every measured attribute still differ
  on them. This is the factor that makes real crash data hard.

`sigma` is set in `roadguard/config.py` (`UNMEASURED_SD`, overridable with
`ROADGUARD_UNMEASURED_SD`). The shipped default is **0.40**: large enough that crashes are no
longer a function of observed attributes, small enough that the simulation still contains
learnable signal. Section 5 shows the whole sweep, including 0.55, where even a perfect model
fails.

The historical window and the future window share the same `e_i`, so a segment's unmeasured
character persists, as it would in reality.

## 3. The ceiling

Because we wrote the generator, the best achievable ranking is computable - but only once we
say what the model is allowed to observe. A first version of this note defined the ceiling as
the rate with both hidden terms at their mean, using the static attributes alone. That was
**wrong, and it produced a contradiction**: the deployed model's NDCG@25 (0.718) came out
above that ceiling (0.669). A model cannot beat the best possible ranking, so the ceiling was
under-specified.

It was under-specified because a model also observes each segment's own crash history, and
history carries information about the hidden multiplier: a segment whose unmeasured
enforcement and behaviour are bad has had more crashes than its attributes predict. The
correct ceiling conditions on everything observed, history included:

```
ceiling_i = base_future_i * E[ m_i | N_i ],   m_i = exp(u_i + e_i)
```

with `m_i` log-normal with sd `sqrt(0.10^2 + sigma^2)`, `N_i` the segment's 24-month history
count, `N_i ~ Poisson(m_i * base_history_i)`, and the posterior mean evaluated by
Gauss-Hermite quadrature. Two variants are computed: with the base rate from the true
attribute values (an upper bound - it assumes pavement, lighting and traffic are measured
perfectly) and from the values a model actually receives (`pci_obs`, `lux_obs` with missing
ones imputed, `aadt_obs`). The second is the honest ceiling and is the one quoted.

With the corrected ceiling the model sits below it on every metric at every setting, as it
must. Script: `scripts/experiment_ceiling_v2.py`, output `reports/ceiling_v2.json`.

## 4. Protocol

Identical to the existing evaluation and run in one pass, with **no change to the model**:
same features, same hyperparameters, same 3 seeds (20261230, 20260101, 20260704), same
1,999-segment national network, same 6-month future window, same manager rule as the
baseline. The model is refit inside each simulated world, as it always was; "not retuned"
means no feature or hyperparameter was touched after seeing these results. Only the generator
changed.

## 5. Results

Chance precision@25 is 25/1999 = **0.0125**. Three seeds averaged, shipped setting
(sigma = 0.40):

| Ranking | p@10 | p@25 | p@50 | NDCG@25 | Spearman |
|---|---|---|---|---|---|
| Manager rule (baseline) | 0.200 | 0.240 | 0.313 | 0.606 | 0.530 |
| **Deployed model (ranked by expected incidents)** | **0.300** | **0.213** | **0.353** | **0.718** | **0.738** |
| Ceiling: observed attributes + history (honest) | 0.400 | 0.480 | 0.573 | 0.862 | 0.833 |
| Ceiling: also with perfectly measured attributes | 0.433 | 0.493 | 0.567 | 0.862 | 0.852 |
| Chance | 0.005 | 0.0125 | 0.025 | - | 0 |

Across the hidden-heterogeneity sweep, with the same corrected ceiling at each setting:

| Hidden SD | Deployed p@25 | Ceiling p@25 | NDCG model / ceiling | Spearman model / ceiling | Share of ceiling (Spearman) |
|---|---|---|---|---|---|
| 0.10 (old) | 0.413 | 0.720 | 0.813 / 0.951 | 0.844 / 0.949 | 0.889 [0.875-0.911] |
| 0.25 | 0.307 | 0.520 | 0.760 / 0.864 | 0.804 / 0.899 | 0.895 [0.883-0.903] |
| **0.40 (shipped)** | **0.213** | **0.480** | **0.718 / 0.862** | **0.738 / 0.833** | **0.886 [0.868-0.896]** |
| 0.55 (stress) | 0.227 | 0.467 | 0.651 / 0.789 | 0.699 / 0.793 | 0.881 [0.875-0.885] |

Two checks the scan raised, settled:

- **Does the model beat the ceiling on NDCG?** It did, 0.718 against 0.669, under the
  under-specified ceiling. Under the corrected one it does not: 0.718 against 0.862.
- **Does the manager rule already sit at the ceiling on p@25?** No. The rule scored 0.240
  against the narrow ceiling's 0.240 - an exact tie, and a coincidence. Against the corrected
  ceiling the rule's p@25 is 0.240 against 0.480, and its Spearman is 0.530 against 0.833:
  the rule lands a similar number of true top-25 segments by luck of the draw, not by ranking
  well.

### Uncertainty

Every figure above is a mean over 3 simulated seeds of 1,999 segments each, scored on a
6-month future window. Intervals are 2,000 segment-level bootstrap resamples per seed
(`scripts/bootstrap_ci.py`, `reports/bootstrap_ci.json`):

| Ranking | p@25 | p@25 95% CI | Spearman | Spearman 95% CI |
|---|---|---|---|---|
| Deployed | 0.213 | 0.093-0.400 | 0.738 | 0.716-0.759 |
| Manager rule | 0.240 | 0.080-0.400 | 0.529 | 0.498-0.562 |
| Learning-to-rank | 0.293 | 0.133-0.440 | 0.616 | 0.588-0.644 |
| Ceiling | 0.480 | 0.307-0.653 | 0.833 | 0.816-0.849 |

Share of the ceiling on rank correlation: **0.885, 95% CI 0.865-0.905**. The precision@25
intervals for the model and the rule overlap almost completely, so no precision claim is made
between them; the Spearman intervals do not overlap, which is why the claim rests on ordering.

## 6. How much of 0.86 survives

- **NDCG@25: 0.864 -> 0.718** at the shipped setting. The ceiling at that setting is 0.862,
  so the old figure was close to the ceiling of the *old* generator and the new one is 83% of
  the ceiling of the new one.
- **Precision@25: 0.480 -> 0.213**, against a ceiling of 0.480. On this metric the model
  recovers 45% of the ceiling.
- **Rank correlation, the stable comparison: the model recovers 89% of the achievable
  ordering** (Spearman 0.738 against the ceiling's 0.833; per seed 0.896, 0.868, 0.892; 88-90%
  at every setting of the sweep). The remaining 11% is unobservable by construction - it is
  the enforcement and driver-behaviour factor the generator applies and no open dataset
  carries. That is the strongest honest claim the project has.
- **Against the rule the advantage is in the ordering.** NDCG 0.718 vs 0.606 and Spearman
  0.738 vs 0.530 favour the model; p@25 (0.213 vs 0.240) does not, and that difference is
  inside seed noise. The honest claim is a better ordering, not a better top-25 list.
- **Why p@25 recovers less than rank correlation:** top-25 overlap is a coarse, high-variance
  statistic at n=25 (per-seed range 0.08-0.44); rank correlation uses all 1,999 segments.

What this does **not** show: that the model ranks Egyptian roads at NDCG 0.72. It shows that a
model of this shape recovers 89% of the ordering that a known, partly unobservable process
permits. The real-world check remains the CAPMAS black-spot enrichment, not this number.

## 7. Why this is a stronger validation design

A simulation whose ground truth is a deterministic function of the features can only test
whether a model can invert a formula. Adding an unmeasured component and computing the
resulting ceiling turns the evaluation into a question with a defined answer: *how much of
the achievable ordering did the model recover?* That question survives the generator changing
under it, and it reports a number that can go down without the project pretending otherwise.
It is also falsifiable in a way the old one was not - if a future change to the model pushes
it past the ceiling, that is evidence of leakage, not of skill.
