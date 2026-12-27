# CLIFF 1.2 translation quality and cost

**CLIFF entry context (E0) ranked first for quality and value** among the
three native layouts on six English UI labels. It passed 98 of 108 trials
(90.74%) and cost an estimated 15.92 credits per 1,000 translations.
This result depends on accepting some English key names and blend modes
in Japanese and German. No human reviewer has confirmed those decisions.

[Method](../../docs/context-study.md) · [Dataset](../../datasets/context-v1/README.md) ·
[Aggregate data](aggregate.json) · [Comparisons](comparison.csv) · [Receipt digests](evidence.json)

## Official comparison

The three layouts carry the same scene and use the same translation
instruction. Each has two scenes per label, three targets and three repeats.
The quality range counts unresolved trials as failures at the lower bound
and passes at the upper bound. It describes uncertainty in scoring.

| Native layout | Before scene review | Final quality | Pass / fail / unresolved | Quality rank | Credits per 1,000 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CLIFF entry (E0) | 83.33–96.30% | **90.74%** | 98 / 10 / 0 | 1 | **15.92** |
| CLIFF group (G0) | 84.26–90.74% | 87.04% | 94 / 14 / 0 | 2 | 16.74 |
| PO with comments (P0) | 85.19–90.74% | 85.19–87.04% | 92 / 14 / 2 | 2–3 | 17.21 |

E0 led G0 by 3.70 percentage points and P0 by 3.70 to 5.56 points. G0
could tie P0 or lead by up to 1.85 points. Both unresolved PO trials share
one disputed reading. Before scene review, every layout could rank first
and none met the two-point limit on its worst possible quality deficit.
After review, E0 alone remained on the Pareto frontier. It also won at
tolerances of 0, 1, 3 and 5 points.

The [comparison table](comparison.csv) marks these three rows `official`.
The remaining rows show how the results change with the sample, prompts
and review stage. The extra 294 German *Add* trials carry no weight in the
official ranking.

## Where the difference arose

In 108 paired E0 and G0 trials, both passed 91 times and both failed
7 times. Only E0 passed in 7 pairs and only G0 passed in 3. *Add*
accounted for three net wins and *Delete* for one. The other four labels
each had zero net difference. With *Add* removed, E0 led G0 by 1.11
points. Resampling the six English labels 2,000 times gave a central 95%
range of **0 to +9.26 points** for E0 minus G0. The sample is too small
to establish a general advantage.

| Target (36 trials per layout) | E0 | G0 | P0 |
| --- | ---: | ---: | ---: |
| Simplified Chinese | 83.33% | 88.89% | 80.56% |
| Japanese | 97.22% | 86.11% | 83.33% |
| German | 91.67% | 86.11% | 91.67–97.22% |

**German Add.** In the extended sample, all three layouts passed all 24
menu trials. For arithmetic color blending, E0 and P0 passed 24 of 24.
G0 passed 14 of 24. The other 10 used the menu sense. Explaining group
scope raised the count to 22 of 24, while an equal-length general reminder
gave 14 of 24. The original project keys and scene text were verified
before rendering each layout. Moving the context also changes its distance
from the label. This experiment cannot identify the model's training
exposure or establish why it chose a particular sense.

**Prompt controls.** Across all seven conditions E0 still had the highest
quality. It ranked fourth by cost. The group reminder (GM) cost the least
at 15.61 credits per 1,000 and passed 81.48%. These controls change the
instruction, so they stay outside the native comparison.

## Why scene review changed the ranking

The same 1,050 translations were scored twice. GPT-5.6 Luna (low) produced
the translations. GPT-6.3 Astra (high) reviewed them in separate sessions.
The first two readings saw 55 distinct translations without scene or format.
Local checks against the project and the competing senses left 75 trials
unresolved. The review kept all 975 determinate scores.

The 75 trials reduced to 14 distinct scene and translation combinations.
Two masked readings agreed on 13 of 14 combinations and passed all four
hidden checks. This resolved 27 trials as passes and 42 as failures.
Five German key-name trials remained disputed. One German *Add* trial
still lacked agreement on meaning in the initial review.

| Sample across all seven conditions | Pass | Fail | Unresolved | Total |
| --- | ---: | ---: | ---: | ---: |
| Balanced sample | 645 | 105 | 6 | 756 |
| Full run including extra German trials | 912 | 132 | 6 | 1,050 |

### Sensitivity to retained English

Of the eight newly accepted E0 trials in the balanced sample, seven kept
the English label. Five used *Home* or *Delete* as Japanese key names and
two used *Screen* as a German blend mode. The same rule affected three G0
trials and no P0 trials. The alternatives below change only newly accepted
translations that match the English label after normalization. Apply the
same decision to every occurrence in the same scene and locale.

| Treatment | E0 | G0 | P0 | Value selection |
| --- | ---: | ---: | ---: | --- |
| Accept conventional terms under the scene rubric | 90.74% | 87.04% | 85.19–87.04% | E0 |
| Leave all such terms unresolved | 84.26–90.74% | 84.26–87.04% | 85.19–87.04% | None |
| Reject all such terms | 84.26% | 84.26% | 85.19–87.04% | P0 |

Deferring either language on its own still selects E0. A project that
requires localized key names or blend modes should check its terminology
before applying this result. The two passes measure agreement within one
model. They provide no independent human validation.

## What the cost includes

| Layout | Local prompt tokens (mean) | Cached input | Measured | Including interruptions | No cache |
| --- | ---: | ---: | ---: | ---: | ---: |
| E0 | 122.00 | 71.70% | 15.921 | 16.219 | 43.569 |
| G0 | 122.00 | 69.71% | 16.740 | 16.740 | 43.620 |
| P0 | 130.33 | 68.30% | 17.209 | 17.793 | 43.572 |

The last three columns use estimated credits per 1,000 translations.
E0 cost 4.90% less than G0 and 7.49% less than P0 at the observed cache
rates. Both CLIFF prompts had the same token count. Charging all input
at the uncached rate nearly eliminates the difference. Request order,
caching and output length can change the cost ranking.

The archive contains 1,063 translation attempts, including 13 interrupted
attempts replaced with the same prompt. The original run used one, five
and two concurrent sessions in different phases. Excluding every matched
block affected by a replacement still selects E0. The E0 to G0 quality
gap is then 3.94 points with equal source weighting.

| Stage | Calls | Input (cached subset) | Output | Estimated credits |
| --- | ---: | ---: | ---: | ---: |
| Translation, including interruptions | 1,063 | 9,124,682 (6,407,808) | 20,926 | 17.416054 |
| Minimal review | 8 | 74,336 (49,536) | 5,288 | 10.743360 |
| Scene review | 2 | 19,257 (13,312) | 2,131 | 3.453120 |

The total was **31.612534 credit equivalents** under the frozen rates.
Reviewer costs are separate from layout costs. Actual subscription charges
can differ. See the [offline replay instructions](../../docs/context-study.md#verify-the-published-results)
for the required local evidence.

All ranked layouts supplied context. The results apply to these six UI
labels under this model and rubric. The [supplementary relay study](../../docs/context-study.md#supplementary-relay-study)
tests context availability and semantic retention across hops separately.
