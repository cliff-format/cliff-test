# Context placement and semantic retention

Use the `context/1` protocol to measure whether moving a context field changes
the translation of an ambiguous label. Use the relay profile to measure how
much meaning survives successive translations. The two experiments use
different input projections and produce separate reports.

The [configuration](../configs/context-v1.json) fixes the models, prompts,
source manifests, schedule digests, and scoring policy. The
[dataset card](../datasets/context-v1/README.md) describes the sources and
reference limitations. The existing [document translation protocol](acceptance-plan.md)
continues to use its own corpus, prompts, and metrics.

## Inspect the plan offline

Run commands from the repository root after completing the
[development setup](../README.md#reproduce-the-checks). The plan command
doesn't read external files, authenticate, or contact a model.

```sh
python -m benchmark context plan --profile focused
python -m benchmark context plan --profile relay
```

| Profile | English texts | Scenes | Repeats per scene and target | Translation calls |
| --- | ---: | ---: | --- | ---: |
| `add` | 1 | 2 | 6 | 252 |
| `balanced` | 6 | 12 | 3 | 756 |
| `focused` | 6 | 12 | 3, increased to 24 for each German Add scene | 1,050 |
| `relay` | 24 | 33 | 1 per route and condition | 7,290 |

All profiles start in English and use Simplified Chinese, Japanese, and German
as first targets. The plan reports local token counts for the first hop.
Subsequent inputs depend on the previous translations. Review counts depend
on the number of distinct outputs.

### Compare placement and scope instructions

The UI profiles test Add, Start, Screen, Home, Delete, and Left, or just Add.
A block contains seven independent requests for one source, scene, target
language, and repeat. The scheduler shuffles blocks and balances the order of
conditions across consecutive sets of seven blocks.

| Instruction | CLIFF group | CLIFF entry | PO with comments |
| --- | --- | --- | --- |
| Original | G0 | E0 | P0 |
| Additional reminder to consider context | GM | EM | |
| Additional rule explaining the scope of each field | GR | ER | |

Each file contains one source value. The two CLIFF layouts differ only in
the location of the same `context` line. The reminder and the rule each add
27 tokens with `o200k_base`. The PO control keeps the extracted scene and
metadata comments. Both formats include the same source locations.

The primary comparison is E0 minus G0. GR minus GM measures the effect of
explaining the group rule relative to a reminder of equal length. Subtract
ER minus EM from that difference to estimate whether the rule helps the
group layout more. GM minus G0 and EM minus E0 measure the reminder effect.
Compare G0 and E0 separately with P0.

Moving the field also changes its distance from the source. A benefit from
the scope instruction cannot establish how often the model encountered
CLIFF during training.

### Compare context and format across hops

The relay profile uses CLIFF 1.2, PO, and JSON-CLIFF. Within each format,
compare these conditions on the same source and target language.

| Arm | Scene supplied to the translator |
| --- | --- |
| B | No scene. Both senses of the same English text share one request. |
| N | The file carries the scene in CLIFF metadata, a PO extracted comment, or a JSON-CLIFF field. |
| S | A separate JSON object carries the same scene ahead of the file. |

The first hop supplies both subsequent routes. Cross-language chains rotate
the order of Chinese, Japanese, and German before returning to English. The
other route goes from English to the same target and back three times.
Each step uses only the immediate parent's plain translation as its source.
All steps preserve the original condition. The review always uses the initial
English text.

| Route | Stages | Example |
| --- | --- | --- |
| Direct | `d1` | English → Chinese |
| Cross-language | `d1 x2 x3 x4` | English → Chinese → Japanese → German → English |
| Same target | `d1 r2 r3 r4 r5 r6` | English ↔ Chinese, three rounds |

The 810 first hops each have eight descendants. Shared inputs and branch
points are billed once. Scoring the shared no-context answers against each
applicable scene yields 8,019 observations across six waves.

## Prepare and validate sources

The explicit fetch command downloads missing files to
`.clarion-cache/context-v1/`. It never replaces a mismatched file. Use
`--cache PATH` to select a prepared cache. The relay profile also requires
`pdftotext` on `PATH` to extract the selected English PDF passages.

```sh
python -m benchmark context fetch --profile focused
python -m benchmark context check --profile focused
```

Choose `relay` for both commands to prepare all four domains. Each check
reconstructs the complete family of inputs, including all six words for
the UI profiles. The check verifies two distinct properties.

1. **Original PO keys.** The SDK imports the project catalog and exports it
   to PO. The audit counts entries that retain the same context, source, and
   translation. Use `--require-original-keys` to fail on any mismatch. A key
   change alone does not establish that a translation was lost.
2. **Experimental inputs.** An independent mapping uses the pinned project
   catalog, original key, and scene ID. Generated file IDs never join different
   catalogs. The file sent to the model uses the fixed ID `g.u`. The loader
   checks the extracted text, references, annotations, resolved fields,
   empty target, scope, and prompt digests. Any mismatch blocks collection.

Both experiments retain their PO scene comments. The relay projection keeps
project paths and source annotations local across all three formats. The UI
placement experiment additionally carries source locations in PO `#:` lines
and CLIFF `reference` fields. The controlled projections do not measure
end-to-end project migration.

## Collect translations and reviews

Only `context collect` and `context judge` start model sessions. Both require a
Codex CLI login through ChatGPT. Each request starts a separate session with
tools, search, plugins, memory, and subagents disabled. Translation uses
GPT-5.6 Luna at low reasoning effort. Review uses GPT-6.3 Astra at high
effort with a configured context window of 258,000 tokens.

**These commands consume model usage.** Use a new run directory for each
experiment. The following example limits the first invocation to one new
request. To continue, run the same command with a new limit or omit
`--limit` to finish that phase.

```sh
python -m benchmark context collect --profile focused --run results/placement --calls 1050 --limit 1
```

The `--calls` value must equal the scheduled count for the entire phase of
the selected wave, including completed slots. For `relay`, use `--wave 1`
through `--wave 6` in order. Odd waves have 1,296 translation slots. Even
waves have 1,134. Complete each wave's reviews before starting the next wave.

Once translations are complete, count review calls offline. Omit `--out`
if you don't need a separate set of anonymous packets.

```sh
python -m benchmark context blind --run results/placement --out results/placement-review
```

Use the printed count in place of `N` in this **model command**.

```sh
python -m benchmark context judge --run results/placement --calls N
```

Use the same `--wave` for collection, masking, and review. Within a wave the
harness deduplicates by English text, target language, and the translation
after trimming surrounding whitespace. Each batch contains at most 16
candidates. A second session reviews the reversed order under new IDs.
Each reviewer sees only the opaque ID, English slices, target language, and
translation. The two readings measure agreement within one model.

The two phases share one local lock per checkout. Starts are at least 20
seconds apart, with at least 2 seconds after exit. This pacing cannot
guarantee service availability. A failed request, rate limit, reconnect
signal, missing meter, or malformed reply stops the command. Check the
record before resuming. The next explicit invocation skips recorded attempts.
An empty reserved slot blocks replay because its delivery status is unknown.
Keep the original run intact.

## Recompute and verify offline

```sh
python -m benchmark context report --run results/placement --out results/placement-score
python -m benchmark context verify --run results/placement --out results/placement-score
```

For relay reports, `--through N` includes all waves from 1 through N.
Verification reads the saved wave count. It reconstructs the prompts and
evidence, recomputes the report, and compares the files byte for byte.

| Local file | Contents |
| --- | --- |
| `summary.json` | Protocol identity, usage by role, group estimates, paired contrasts, and cost comparisons |
| `scores.jsonl` | Individual scene judgments and their links to translation receipts |
| `review-queue.json` | Unresolved translations and the two anonymous glosses and notes |
| `readings.json` | Optional supplemental sense decisions used for this report |

For supplemental review, give a bilingual reviewer only the queue. Record
each decision under its candidate ID with a `label` from
[the sense rules](../datasets/context-v1/senses.json) and a nonempty
`reason`. Omit undecidable items. Freeze these decisions before inspecting
comparisons. Pass the file to `report --readings PATH` with a fresh output
directory. Keep the original report for sensitivity analysis.

## Interpret the measures

- **Raw retention** uses the two reviewers' agreement on each English unit.
  A disagreement is unresolved. Local evidence checks the focus unit against
  project usage, opposing senses, and explicit markers. A compatible shared
  label can fit both scenes without distinguishing them.
- **Quality** counts retained units only when the focus is preserved, the
  translation has no major language defect, and no unsupported fact was added.
  A project reference can resolve a focus disagreement. A correct term
  cannot restore dropped clauses. A narrowly documented antecedent can
  resolve a story reference flagged as an addition.
- **Continuity** requires the same unit to survive every step on the route.
  The hop tables also show the endpoint alone. Failed translations and
  descendants blocked by a missing source remain in the denominator with
  zero credit. An unstarted wave provides no experimental evidence.
- **Weighting** averages units within an observation, then repeats and
  languages within a scene, scenes within an English source, and sources
  equally. The focused profile uses three repeats in its primary estimate.
  The German Add stratum includes all 24 repeats. These estimates overlap.
- **Stability** measures how often two different successful attempts on the
  same input produce different text. The project control strata separate
  pairs with two opposing translations, identical translations, and ambiguous
  or one-sided evidence.
- **Uncertainty** uses lower and upper bounds for unresolved judgments.
  Shared uncertain candidates cancel in matched comparisons. Differences
  are in percentage points. Source-level leave-one-out results and separate
  bootstrap intervals for each bound describe sampling sensitivity. Repeated
  generations do not increase the number of independent English texts.
- **Cost** uses the frozen [standard token rates](https://learn.chatgpt.com/docs/pricing).
  Cached input is included in total input, and reasoning is included in
  output. Count each once. Report actual calls and unmetered failures
  separately from the matched cost comparison. The latter uses credits per
  1,000 routes or local prompt tokens per route. Reviewer cost is separate.
- **Selection** compares each relay arm separately. Placement decisions use
  G0, E0, and P0. Exclude candidates dominated on both quality and cost.
  Among those whose largest possible paired quality deficit is at most
  2 points, prefer the lowest measured translation cost. Preserve ties and
  report an empty set if no candidate qualifies. The sensitivity table varies
  the tolerance from 0 to 5 points.
