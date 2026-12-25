# CLIFF Test Suite acceptance criteria

Use the [experiment design](acceptance-plan.md) and [pilot report](../benchmark/luna-low-2026-12-25/report.md)
to interpret the results. Passing the release checks shows that the tested
implementation satisfies the specified controls and reproduces the recorded
evidence. It doesn't establish which format delivers better translations.

## Release decision

Follow the [setup instructions](../README.md#reproduce-the-checks), then run
`python tools/check.py`. The runner verifies both cached token tables before
starting the offline checks. Each of the ten stages in
[the runner](../tools/check.py) must return zero. This includes the credential
scan, lint, corpus version, corpus validation and licensing checks, legacy controls,
strict acceptance checks, pipeline self-check, regression tests and published replay.
The checks require the sibling repositories and core corpus. Failed, unavailable and incomplete
checks block release. A malformed experiment packet blocks reporting.

The [external audit](external-data.md) runs separately. A matching replay can
reproduce a failed packet. Use `--require-clean` to require zero failures. The
[current audit](../benchmark/external-v1.1/report.md) still fails that requirement.

| Control | Required evidence | Failure condition |
|---|---|---|
| Conformance | 14 positive, 27 negative, 4 layout, 2 style and 12 tolerant fixtures plus specification examples | Wrong outcome, missing corpus, missing refusal, lost warning or wrong diagnostic |
| Identification | Unique document and entry identifiers on the locked corpus | Silent overwrite, unresolved rule, extra or missing reference |
| CLIFF round trip | Full parsed data equals the original after reserialization and canonical serialization is stable | Changed field, lost effective fact or repair on canonical data |
| Equivalent task | All 160 document and dialect combinations carry exactly the source values and identifiers | Import loss, nonblank bilingual answer field or disagreement with gold in a positive control |
| Editing | All 100 ordered CLIFF transitions stay strictly valid and match an independent semantic edit oracle | Wrong destination, payload, order or collateral change, unexpected no-op or invalid intermediate file |
| Other dialects | Strict validity and intent on every applicable operation in 40 deterministic chains of 12 proposed edits each | Failed applicable edit, empty chain or unreported inapplicability |
| Evidence | Fixed plan, complete member set, prompt match, per-record digest and deterministic reconstruction of every published output | Missing, extra, altered, partial or unverifiable evidence |

[Negative fixtures](../configs/invalid-v2.json) bind the required diagnostic class
and line for each file. Line zero denotes a document-level error such as an absent
header. Additional diagnostics are allowed. Layout deviations become errors only
when enforced. Each repairable fixture must generate a correction. Three forbidden
cases must remain rejected. The regression tests pin individual correction kinds.

The edit oracle mutates parsed data independently from the line editor and checks
the complete re-parsed state and its canonical equivalent. Comments and whitespace
must preserve semantics. Steps 8, 49 and 94 already meet their stated objective.
The 100 steps therefore include 97 text changes. These are **deterministic editor
tests**. No translation call is counted as a sequential editing trial.

## Comparison contract

[Configuration](../configs/acceptance-v2.json) fixes ten exporter dialects,
two arms, two directions, a shuffle seed and the model request. File-by-repeat
blocks and cells within blocks are shuffled. Each prompt is scheduled once per
repeat. No run fetches corpora, generates briefs with a model or selects a
successful retry. The pilot has 40 slots. The full profile has 960.

* The test reads the [locked CLARION-Core files](../configs/core-v2.lock.json)
  as UTF-8 with normalized newlines. Changes require a reviewed corpus revision
  and a new experiment identity. See the [dataset card](clarion-dataset-card.md).
* Both translation arms use the same blank resource per dialect. The context arm
  adds the same read-only JSON brief in all dialects. It carries selected document,
  group and entry metadata. It excludes targets, optional glossaries, alternatives,
  rules and reviewer information. Exact reference overlap checks include short
  strings and alternatives, except a string already present in its own source.
  These checks cannot detect paraphrases or prove absence of training overlap.
* The common instructions and dialect-specific placement instructions are
  [versioned](../benchmark/acceptance/protocol.py). No CLIFF-only spec or repair
  service is available. Monolingual resources keep values in place. Some exporters
  retain a duplicate source in comments and some flatten groups. The comparison
  concerns these explicit dialects and exporters.
* [Delivery](../benchmark/acceptance/scoring.py) rejects fences, extra documents,
  duplicate keys, changed identifiers, missing or blank targets, source drift,
  wrong columns and unrequested structural edits. It renders the recovered
  targets into a clean template and compares the understood shape. JSON and
  YAML use mappings, CSV uses ordered rows, XML uses structure and comments,
  CLIFF uses its parsed data and the line dialects use the emitted profile.
  These are strict interchange contracts. They can reject valid alternate
  serializations. They do not check every XLIFF schema rule, ICU runtime,
  native Fluent syntax or mobile compiler constraint.
* A separate offline table measures native blank resources and the retention
  of effective fields on translated resources. The denominator includes nonempty
  source, target, metadata and workflow facts. It is not an information-theoretic
  measure. A lower cost can reflect lost metadata. The gate requires identical
  source and target payloads on the relevant translation controls and lossless
  semantic CLIFF round trips. Metadata loss in a peer remains visible.
* The local count uses the entire user prompt and the named `o200k_base` table.
  No heuristic fallback is accepted. Reported input includes session overhead.
  Report cached input and reasoning output as subsets. Missing counters are
  unknown. Token counts alone cannot establish a price.
  Elapsed time includes startup, transport and recovery.

## Translation measurement

One observation is a document in a specified direction and arm. Compute
[SacreBLEU](https://github.com/mjpost/sacrebleu) chrF++ per document with one primary
reference, case retained, character orders 1–6 and word orders 1–2. Publish the
actual metric signature with the result. See [Popović 2017](https://aclanthology.org/W17-4770/)
and [Post 2018](https://aclanthology.org/W18-6319/). This measures surface overlap.
Word boundaries vary across languages. Never rank translation directions together.

An unusable attempt receives zero primary points and fails its rules. Store
diagnostics, exact source copies, covered entries and the rule-level trace.
File-only similarity is a secondary diagnostic when a completed file accompanied a
transport event. A zero-rule file supplies no rule evidence. The aggregate rule
fraction pools actual checks. Some rules test preferences absent from the bare
prompt, so interpret this as agreement with a project rubric. Valid paraphrases,
untranslated names and incorrect but lexically similar answers all need review.

For the primary contrasts subtract each peer from CLIFF at matched document and
repeat identifiers. Average repeats within a document. Use equal document weights
and separate directions and arms. [The analysis](../benchmark/acceptance/analysis.py)
uses 10,000 seeded document bootstrap samples for marginal 95% percentile intervals,
inspired by [Koehn 2004](https://aclanthology.org/W04-3250/). Enumerate all sign
flips for the two-sided paired test of exchangeability. Holm correction covers
9 peers × 2 arms × 2 directions. Suppressed contrasts count as p = 1 for adjustment
but display no p-value. Intervals are not simultaneous. No inference for the pilot
or fewer than ten documents. This floor is a reporting decision, not a power
calculation. Even the full run has only 13 English and 3 Chinese source documents.
Document independence is an approximation, particularly for related projects.
All contrasts are exploratory. There is no automatic winner or minimum saving.

## Human review

The 118 upstream verification flags in the corpus describe the recorded provenance.
Neither pilot document has independent sign-off. Use `accept blind` twice with
different new output directories. Distribute only `review.jsonl` to each independent
bilingual reviewer. Keep each random assignment map separate. Each case includes
the whole document, its brief and the candidate text. Identifiers, languages
and text remain visible, format and arm labels and reference translations do not.

Following [Freitag et al. 2021](https://aclanthology.org/2021.tacl-1.87/), inspect
accuracy, terminology, fluency, style and locale in context. Record the affected
span, category, severity (minor, major or critical) and explanation in `errors`.
Mark every assessed segment `reviewed`, including those without errors.
Use a third reviewer for disagreements. Retain both initial ratings, agreement
and the adjudication. Report language-specific distributions and missing reviews.
The packet covers usable deliveries only. Keep delivery failures in the original
experiment denominator. No human evaluation has been completed for this pilot.

## Run recovery

Only `accept collect` within this protocol contacts GPT-5.6 Luna Low.
The collector starts ephemeral, read-only sessions outside the
checkout, disables shell tools, memory reads, web search, plugins and subagents,
and rejects unexpected tool items.

A slot is reserved before dispatch. Rerunning with the same plan, collector version and
directory skips recorded slots, including failures. `--limit N` bounds new
dispatches. `--jobs N` permits 1–4 concurrent sessions. The required `--calls`
value is the exact plan size. A batch without usage pauses collection. An
interrupted or corrupt reservation is evidence of an incomplete experiment.
Preserve it and start a separate authorized run if a replacement is necessary.

`accept report` creates missing derived files after checking existing ones.
`accept verify` recomputes all derived files and compares them without writing.
The SHA-256 inventory detects changes relative to the trusted Git revision.
It cannot prove who generated an answer. Retain independent copies of the
commit and checksums before distributing evidence.

## Replay environment

- Python 3.13 on Windows, PyYAML 6.0.5, tiktoken 0.14.0, SacreBLEU 2.5.1.
- [Specification revision](https://github.com/cliff-format/cliff/tree/d82afc0115f055e1d41d604a07f3889d87fa448d)
  and [original pilot converter](https://github.com/cliff-format/cliff-python/tree/80719ec119688607f1b18d7c6982689a143c4395).
- For the current suite use the sibling cliff-python commit
  `9f77111a067b9f1714c3e35376aa2d4cf14ab84f`. It still reports version 0.2.1.
  The pilot profile retains its original verbatim ICU patterns for replay.
  The external 1.1 audit and full profile encode literal content explicitly.
- [Task manifest](../benchmark/luna-low-2026-12-25/plan.json)
  and [raw attempt checksums](../benchmark/luna-low-2026-12-25/checksums.json).
- The previous [historical criteria](acceptance-v1.md) and [DeepSeek bundle](../BENCHMARK.md)
  use a different protocol. With the current parser one archived Godot answer
  repeats a target-language tag. The old context reading was 44/48 with 13 repairs.
  Current replay gives 43/48 and 12 repairs. The archived responses and scores remain unchanged.
