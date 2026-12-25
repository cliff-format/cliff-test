# CLIFF Test Suite experiment record

The pilot compared ten formats in both translation directions. Each task used
an independent GPT-5.6 Luna Low session. The protocol allowed one attempt per
task, with no tools, model substitutions, or retries.

| Document | Direction | Entries | Formats | Context conditions | Attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| `ui-console` | English to Chinese | 24 | 10 | 2 | 20 |
| `lit-classical` | Chinese to English | 11 | 10 | 2 | 20 |

This design tests the collection and scoring workflow. With one document per
direction, language and subject matter vary together. Neither document has
independently reviewed references. The full study requires a separate decision.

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

The [pilot report](../benchmark/luna-low-2026-12-25/report.md) includes all
40 attempts. Two randomized review packets were generated locally. No reviewer
has received a packet or submitted a score.

The design and collection entry point were committed locally before the first
model request. [Commit `043270c1d036`](https://github.com/cliff-format/cliff-test/commit/043270c1d036) preserves that file tree. Commit subjects
were edited before publication. The scorer, reporting code and some
implementation details were completed during and after collection. This
is an internal project record without independent public registration.
For a confirmatory study, freeze the entire release and a new held-out
corpus before collecting. Never rerun the pilot to improve a score.

## External corpus follow-up

The external study covers local checks and usage estimates. It made no model
calls. Keep the pilot frozen and approve a separate plan before collecting new
translations.

- [x] Pin and verify 20 upstream files, with no third-party text committed.
- [x] Replay the [ten-domain offline audit](../benchmark/external-v1/report.md)
  from a second download. Include all failures and estimate both prompt arms.
- [x] Identify duplicate sources and verse excerpts that overlap complete poems.
- [x] [Trace all 706 failed packets](external-failures.md). Repair the Fluent
  and Android adapters and require two independent checks on the unchanged text.
- [ ] Review the two BMELD source anomalies and the translation references.
  The raw audit still rejects both packets under CLIFF 1.1.
- [ ] Arrange permissions, independent review and a separate held-out sample.

The [external data card](external-data.md) describes the packet boundaries,
reference levels, follow-up design and the limits of this exploratory measurement.
