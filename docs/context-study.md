# Translation quality and value

The `focused` profile is the only benchmark that ranks translation quality
and value. It compares three native layouts for six English UI labels.
Read the [results](../benchmark/focused-v1.2/report.md) and the
[dataset card](../datasets/context-v1/README.md) before interpreting a rank.

The [input protocol](../configs/context-v1.json) fixes the original sources,
prompts, schedules and rates. The [scoring protocol](../configs/context-score-v2.json)
pins those inputs and the [UI selection](../datasets/context-v1/focused.json).
It adds masked scene review to the original two readings and local checks.
This revision was evaluated retrospectively on the same translations.

## Official comparison

Run `python -m benchmark context plan` after [setup](../README.md#reproduce-the-checks).
It prints the plan offline. Each label has two scenes, three target languages
and three repeats. The resulting 108 blocks each contain seven independent
requests for the same scene, target and repeat. The scheduler shuffles blocks
and balances condition order across consecutive sets of seven blocks.

| Instruction | CLIFF group | CLIFF entry | PO with comments |
| --- | --- | --- | --- |
| Original | G0 | E0 | P0 |
| Additional reminder to consider context | GM | EM | |
| Additional rule explaining the scope of each field | GR | ER | |

Each file contains one source value. The two CLIFF layouts differ only in
the location of the same `context` line. The reminder and the rule each add
27 tokens with `o200k_base`. The PO control keeps the extracted scene and
metadata comments. Both formats include the same source locations.

Only G0, E0 and P0 use the original instruction. All three provide the
scene. E0 places the field on the entry, and G0 places it on its parent
group. P0 keeps PO comments. The primary paired contrast is E0 minus G0.
Compare each separately with P0. This design isolates placement within
CLIFF, including distance to the source. It cannot measure the effect of
adding context to a bare input or infer model training exposure.

The 756 balanced trials include four instruction controls. GR minus GM
and ER minus EM compare a scope rule to a reminder of equal length.
The remaining 294 trials bring both German *Add* scenes to 24 repeats.
The German diagnostic shares 42 trials with the balanced sample. The
`add` and `balanced` profiles are smaller diagnostics only.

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

In the archived run, none of 36 original key and translation combinations
survived the raw SDK round trip unchanged. All 252 distinct controlled
inputs passed. The benchmark used only the verified mapping.

## How a translation earns credit

1. **Minimal review.** Deduplicate on English text, target language and
   trimmed translation. Each packet contains up to 16 candidates. Two
   separate sessions see only a random-looking ID, English units, target
   language and translation. The second reading reverses the order and
   changes the IDs. Both readings use the same model.
2. **Local checks.** Compare the focus unit with project usage and
   [sense rules](../datasets/context-v1/senses.json). Check for a competing
   sense, a major language defect or an unsupported addition. A shared
   label can be compatible with both scenes. Keep unresolved outcomes
   separate from failures. Freeze all determinate scores.
3. **Scene review.** Deduplicate only unresolved trials, now including the
   scene in the key. Give each reviewer an ID, English label, target
   language, scene and translation. Withhold format, condition, project
   identifiers, references, prior judgments and frequency. Each packet
   has up to 14 candidates and two hidden controls. The same Chinese
   *Add* label must fit creation and miss arithmetic blending. Reverse the
   order and replace all IDs for the second reading. A failed control
   blocks the report. Controls cannot settle an experimental score.
4. **Decision.** Two `miss` readings fail the trial. Two `fit` readings
   pass only if the earlier semantic and language checks passed and found
   no unsupported additions. Other cases stay unresolved. A retained
   English term needs conventional use for that function in the locale.
   Recompute the decision with newly accepted English terms deferred or
   rejected. Compare labels after Unicode normalization, case folding,
   whitespace normalization and trimming common edge punctuation.

## Ranking and cost

Average repeats and languages within each scene, then scenes within a
label. Weight the six labels equally. Failed translations stay in the
denominator. The lower bound counts passes and the upper bound includes
unresolved trials. In paired differences and rank calculations, identical
unresolved candidates in the same scene share a decision. Ties share
rank. The bounds concern unresolved judgments. A separate bootstrap
resamples English labels 2,000 times to show sampling sensitivity.

For translation usage, subtract cached input from total input. Charge
uncached input, cached input and total output once each. Reasoning tokens
are already in output. Frozen rates per million tokens are 5, 0.5 and 30
credits for translation and 200, 10 and 1,000 for review. Compare measured
translation costs per 1,000 matched trials. Report review costs, superseded
attempts and the no-cache scenario separately.

Keep failures in quality estimates. Compare costs only for blocks with
successful, metered translations in every layout under comparison. If no
blocks qualify, leave costs and cost ranks blank and issue no value
recommendation. Alternate pricing requires the full balanced native sample.

Remove a layout if a peer has at least its quality under every unresolved
decision, costs no more and improves at least one of the two. Among the
remaining layouts, keep those whose largest possible paired deficit
against any peer is at most two percentage points. Select the cheapest
eligible layout, preserve ties and return no recommendation if none qualify.
Repeat at 0, 1, 3 and 5 points. The only official rows in `comparison.csv`
have `sample=all`, `pool=native` and `stage=scene`.

## Verify the published results

The repository includes [receipt digests](../benchmark/focused-v1.2/evidence.json)
and aggregate results. The original split archive and upstream PO files
stay local. For a replay, prepare the six catalogs as above and point
`--run` at the archive root containing `run/`, the translation phases,
`blind/` and `scene-review-20261227/`.

```sh
python -m benchmark context replay --run results/context-focused-20261226
```

Replay checks each receipt inventory, reconstructs prompts and replacement
links, and compares both published data files byte for byte. Add `--out`
with a new directory to save local details. Without the archive, inspect
the published aggregates and run `python -m pytest tests/benchmark/test_context_scene.py`
for offline controls. The public aggregates alone cannot reproduce individual
judgments.

## Collect a new run

Only `context collect` and `context judge` start model sessions. Both
consume usage and require Codex CLI with ChatGPT login. The translator
is GPT-5.6 Luna at low effort. The reviewer is GPT-6.3 Astra at high
effort with a 258,000-token window. Each request starts a separate session
with tools, search, plugins, memory and subagents disabled.

Use a fresh run directory. The first command below limits collection to
one new call. Repeat without `--limit 1` to finish. The required `--calls`
always specifies the full phase size, including completed slots.

```sh
python -m benchmark context collect --run results/ui --calls 1050 --limit 1
```

After translation, run each `blind` command offline to obtain the count
for the following `judge` command. Replace `N` and `M` with those counts.
Skip the corresponding judge command if the count is zero.

```sh
python -m benchmark context blind --run results/ui
python -m benchmark context judge --run results/ui --calls N
python -m benchmark context blind --run results/ui --scene
python -m benchmark context judge --run results/ui --scene --calls M
```

The focused runner shares a lock across phases. It starts one session at
a time, at least 60 seconds after the previous start and two seconds after
exit. A limit, reconnect, malformed answer, missing meter or failed request
pauses collection. Inspect the receipt before resuming. For a recorded
`limit-or-reconnect` translation, `collect --retry-interrupted` permits one
replacement with the same prompt. Both attempts remain in the ledger.
A poor translation never qualifies for replacement. An empty reservation
or failed review blocks completion.

Generate a local report and verify it offline.

```sh
python -m benchmark context report --run results/ui --out results/ui-score
python -m benchmark context verify --run results/ui --out results/ui-score
```

Keep `baseline.jsonl`, `scores.jsonl`, `scene-readings.json` and the detailed
`summary.json` local. The focused report requires both review stages when
eligible trials exist. It rejects manual `--readings` overrides.

## Supplementary relay study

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

Inspect the schedule with `python -m benchmark context plan --profile relay`.
Prepare the full cache and use `collect --profile relay` in a separate
directory. Use the same `--wave` for collection, masking and review.
Complete the six waves in order. Odd waves have 1,296 translation slots
and even waves have 1,134. Finish each wave's minimal reviews before
starting the next. The relay protocol uses its own scoring rules and
does not use `--scene`.

Use `report --through N` to include complete waves 1 through N. Verification
reads the saved wave count. For optional bilingual review, give the reviewer
only `review-queue.json`. Record each candidate's `label` from the sense
rules and a nonempty `reason`. Omit undecidable items. Freeze the readings
before inspecting comparisons. Save a separate report with `--readings PATH`.

Report endpoint retention and continuous retention separately. Continuity
requires a unit to survive every step. Failed translations and descendants
blocked by missing translations receive zero credit. Compare formats within
each context condition and route. Relay results never enter the official
ranking. The [document experiment](acceptance-plan.md) remains available
only for historical replay.
