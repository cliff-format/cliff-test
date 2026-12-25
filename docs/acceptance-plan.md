# CLARION 2 experiment record

The comparison covers ten encodings of the same files in both translation directions.
Freeze the plan before collecting responses. Use independent ephemeral Codex CLI
sessions with the ChatGPT login, GPT-5.6 Luna and low effort. Allow one attempt per
cell, no tool calls, no substitute model and no retry of failed answers.

The pilot crosses ui-console (24 English UI strings) and lit-classical (11 Chinese
literary passages) with ten encodings and two arms, once each. That yields 40 calls.
The full matrix needs separate approval. The pilot tests the pipeline only. Its
directions are confounded with domain, and neither document has reviewed gold.

## Decisions made before sampling

* The bare and context arms share the identical source file. Add a common, read-only
  brief in the context arm. Evaluate native context retention separately.
* Keep the raw answer. Require a complete resource in the specified dialect, exact
  keys, nonblank targets and unmodified bilingual source strings. No Markdown
  extraction, repairs, source matching or additional deliverables.
* The primary automatic outcome is document SacreBLEU chrF++ (word order 2),
  zero for an unusable response. Report usability, rule results, provider usage,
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

## Work log

Collection note after slot 2. The first two launches were serial. Slot 2 emitted
an error event and then a complete message with usage. Keep its failure in the
primary analysis. Also show file-only scores for completed messages with transport
errors. Schedule remaining slots in batches of up to four and record concurrency.
Wall times include startup and contention. Do not compare them as model speed.

- [x] Preserve historical evidence and keep pre-existing benchmark edits out of commits.
- [x] Check corpus counts and align model, scope and budget with the maintainer.
- [x] Complete the offline gate and mutation controls.
- [x] Collect the two-direction pilot, verify and report the observed usage.
- [x] Generate two randomized review packets locally. No reviews have been sent or scored.
- [ ] Obtain independent blind bilingual review and expand the held-out data.
- [ ] Obtain explicit approval before any full run.

The [pilot bundle](../benchmark/luna-low-2026-12-25/report.md) is complete.
The design and collection entry point were committed locally before the first
model request. Commit `043270c1d036` preserves that file tree. Commit subjects
were edited before publication. The scorer, reporting code and some
implementation details were completed during and after collection. This
is an internal project record without independent public registration.
For a confirmatory study, freeze the entire release and a new held-out
corpus before collecting. Never rerun the pilot to improve a score.

## External corpus follow-up

The maintainer approved public data discovery, local checks and usage estimates.
Additional Luna calls require a new decision. Keep the frozen pilot unchanged.

- [x] Pin and verify 20 upstream files, with no third-party text committed.
- [x] Replay the [ten-domain offline audit](../benchmark/external-v1/report.md)
  from a second download. Include all failures and estimate both prompt arms.
- [x] Identify duplicate sources and verse excerpts that overlap complete poems.
- [x] [Trace all 706 failed packets](external-failures-zh.md). Repair the Fluent
  and Android adapters and require two independent checks on the unchanged text.
- [ ] Review the two BMELD source anomalies and the translation references.
  The raw audit still rejects both packets under CLIFF 1.1.
- [ ] Arrange permissions, independent review and a separate held-out sample.

The [external data card](external-zh.md) describes the packet boundaries,
reference levels, follow-up design and the limits of this exploratory measurement.
