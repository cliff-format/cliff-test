# CLARION · CLIFF conformance and translation benchmarks

Use this repository to test [CLIFF 1.1](https://github.com/cliff-format/cliff) implementations
and compare localization files on the same translation tasks. A release check verifies
the implementation and the evidence. Translation results are reported separately by
language direction, format and context.

[Acceptance criteria](docs/acceptance-criteria.md) · [Luna pilot](benchmark/luna-low-2026-12-25/report.md) · [Experiment log](docs/acceptance-plan.md) · [中文说明](docs/acceptance-zh.md)

## Reproduce the checks

Use Python 3.11 or later and Node.js for the historical bundle tests. Keep the
[cliff](https://github.com/cliff-format/cliff) and
[cliff-python](https://github.com/cliff-format/cliff-python) checkouts beside
this repository. Use a fresh virtual environment to avoid loading a different
installed parser. Use cliff-python commit `9f77111` for the converter fixes.
See the [replay environment](docs/acceptance-criteria.md#replay-environment).

~~~sh
python -m pip install -e ".[dev]"
python -c "import tiktoken as t; t.get_encoding('cl100k_base'); t.get_encoding('o200k_base')"
python tools/check.py
~~~

The first two commands need network access on a new machine. The ten-stage gate
runs locally with both token tables cached. It exits nonzero on any failed stage.
The equivalent Make target is `make check`. Neither command launches a translation.

| Task | Command |
|---|---|
| Check fixtures, round trips, controls and edits | `python -m clarion accept check` |
| Recompute the published results without a model | `python -m clarion accept verify --run benchmark/luna-low-2026-12-25` |
| Inspect the pilot budget | `python -m clarion accept plan` |
| Inspect the full budget without collecting | `python -m clarion accept plan --profile full` |
| Prepare independent bilingual review | `python -m clarion accept blind --run benchmark/luna-low-2026-12-25 --out results/reviewer-a` |

## Audit real text without a model

The [external comparison](benchmark/external-v1.1/report.md) covers 28,437 records
from ten sources. Of 4,560 packets, 4,558 passed all applicable checks across
ten formats. CLIFF rejected two packets with unmatched braces. The
[failure analysis](docs/external-failures-zh.md) accounts for all 706 failures
in the [original run](benchmark/external-v1/report.md).
See the [data card and usage conditions](docs/external-zh.md)
before fetching third-party text. The comparison includes source-only material,
sense annotations, terminology and parallel texts. It measures structural
behavior and estimated usage. Translation quality remains unmeasured on this set.

~~~sh
python -m clarion accept external fetch
python -m clarion accept external verify
~~~

After installation with the dev extra, only the fetch step needs network access.
Verification replays the complete comparison against the public aggregate files.
Add `--require-clean` to fail on any loss, including the known failures.
Keep raw inputs and generated details local. The external corpus is isolated
from the model collection command and the frozen pilot.

## What the pilot established

We asked GPT-5.6 Luna at low effort through Codex CLI to translate an English UI
document and a Chinese literary document. Each of ten dialects received the same
source items once with a shared brief and once without it. **35 of 40** attempts
met the strict delivery contract. All four CLIFF attempts passed the structural
checks. Four CSV files had an extra column and one Fluent answer changed source
comments. One CSV attempt also emitted a CLI error. Each direction has one
document. This pilot cannot support a ranking or a claim of human translation
accuracy.

The [report](benchmark/luna-low-2026-12-25/report.md) includes every format,
all failed attempts, measured token usage and the separate offline comparison
on 16 documents with 392 entries. The [data card](docs/clarion-dataset-card.md)
describes six domains and the limits of reference verification.

## Run a new experiment

The following commands start a **new 40-call pilot** and build a separate report.
They require Codex CLI with a ChatGPT login and consume subscription usage.
Check the plan and available quota first. Use a new directory for a new experiment.

~~~sh
python -m clarion accept collect --run results/my-pilot --calls 40
python -m clarion accept report --run results/my-pilot
python -m clarion accept verify --run results/my-pilot
~~~

A nonzero collection exit can mean a recorded transport failure. Check the files
before continuing. The same command fills unattempted slots only. A report requires
all slots, including failures. See [run recovery](docs/acceptance-criteria.md#run-recovery).
The full 960-call profile requires separate authorization.

## Historical results

[CLARION 1](docs/acceptance-v1.md), the [DeepSeek bundle](BENCHMARK.md) and the
16-unit token fixture remain available for historical replay. The original
`pipeline`, `translate`, `retry` and related commands are research tools. Their
settings, prompts, denominators and tolerant readings differ from protocol 2.

## Relation to the specification

- Normative spec: [cliff-1.1.0.md](https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.1.0.md)
  ([1.0](https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.0.0.md) is the frozen, superseded definition; every 1.0 document is a valid 1.1 document)
- Grammar: [cliff-1.1.abnf](https://github.com/cliff-format/cliff/blob/main/spec/abnf/cliff-1.1.abnf)
- Style guide (informative, never enforced): [style/README.md](https://github.com/cliff-format/cliff/blob/main/style/README.md)
- Identifiers: `A-Z a-z 0-9 _ -`, never `.`, case-sensitive, and never
  rewritten by a parser. A project's spelling habit is style, not validity.
- Terminators: one optional trailing `,` / `;` per line is standard CLIFF 1.1
  and never re-emitted; a second one is a syntax error.
- Layout: both the recommended folder layout `<target-language>/<clan>.cliff`
  and the flat layout `<clan>.<target-language>.cliff` are accepted. The four
  header fields (`namespace`, `clan`, `source-language`, `target-language`)
  are required; the layout is checked for consistency with the header and a
  mismatch is a **warning** unless `--check-layout` is passed.
- Tolerant parsing: `--tolerant` delegates to `cliff_format`, the single
  implementation of specification Appendix C, so this repository does not carry
  a second contract that could diverge from the reference one.
- Emotion/status tag definitions:
  [content/emotion/status tag references](https://github.com/cliff-format/cliff/tree/main/references)
- Spec changes that affect parsing MUST be accompanied by validator and
  fixture changes in this project.

## License

[MIT License](LICENSE).
