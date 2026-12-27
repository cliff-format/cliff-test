# Historical document translation pilot

This plan documents the 1.2 pilot for [offline replay](acceptance-criteria.md#replay-a-document-run)
only. The [focused UI study](context-study.md) now supplies the sole
translation quality and value ranking.

The pilot compared ten formats in two translation directions. Each task
used one independent GPT-5.6 Luna Low session without tools, model
substitutions or retries.

| Document | Direction | Entries | Formats | Context conditions | Attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| `ui-console` | English to Chinese | 24 | 10 | 2 | 20 |
| `lit-classical` | Chinese to English | 11 | 10 | 2 | 20 |

This design tests the collection and scoring workflow. With one document per
direction, language and subject matter vary together. Neither document has
independently reviewed references. The full schedule remains available for inspection.

## Decisions made before sampling

* The bare and context arms share the identical source file. Add a common, read-only
  brief in the context arm. Evaluate native context retention separately.
* Keep the raw answer. Require a complete resource in the specified dialect, exact
  keys, nonblank targets and unmodified bilingual source strings. No Markdown
  extraction, repairs, source matching or additional deliverables.
* The primary automatic outcome is document SacreBLEU chrF++ (word order 2),
  zero for an unusable response. Report usability, rule results, measured usage,
  local token counts and elapsed time separately. Keep all planned trials in the
  denominator. Missing evidence blocks a report.
* Average repeats within documents. Compare CLIFF to each peer within direction
  and arm, with paired document bootstrap intervals and two-sided paired sign
  permutations. Apply Holm correction over all 36 primary contrasts. Suppress
  inference for pilot data and strata with fewer than ten documents. Never
  infer human preference from an automatic metric.
* The deterministic gate covers strict conformance, semantic round trips, exact
  edit replay and evidence integrity. Translation scores do not determine whether
  the implementation conforms to CLIFF.

## Collection and analysis

The first two requests ran sequentially. The second request returned an error
event followed by a complete response with usage data. The primary analysis
counts it as a failure. The file-only analysis also scores the surviving
response. The remaining requests ran in batches of up to four. Elapsed times
include startup and contention.

See the [offline audit](../benchmark/external-v1.2/report.md) for current
file measurements. Raw model responses stay in the local run directory.
