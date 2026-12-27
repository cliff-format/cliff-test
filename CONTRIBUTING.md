# Contribute to the CLIFF Test Suite

Set up the [development environment](README.md#reproduce-the-checks) before
you change the validator, a format adapter, or an experiment. Run commands
from the repository root.

## Find the relevant code

| Directory | Contents |
| --- | --- |
| [`benchmark/acceptance/`](benchmark/acceptance/) | Protocol 2, conformance checks, offline audits, and report generation |
| [`benchmark/context/`](benchmark/context/) | Focused UI ranking, masked review, offline scoring and supplementary relay schedules |
| [`benchmark/focused-v1.2/`](benchmark/focused-v1.2/) | UI results, aggregate comparisons and receipt digests |
| [`benchmark/formats/`](benchmark/formats/) | Format adapters and checks for each exported dialect |
| [`benchmark/metrics/`](benchmark/metrics/) | Scoring, token counts, and control measurements |
| [`configs/`](configs/) | Experiment plans, source manifests, and corpus checksums |
| [`datasets/`](datasets/) | Versioned corpora, licenses, and import recipes |
| [`tests/benchmark/`](tests/benchmark/) | Regression tests and the historical token benchmark |
| [`tools/`](tools/) | Release checks, the validator, and analysis tools |

The `benchmark/` directory also holds published experiments. Keep generated
runs under `results/` and downloaded text in the local cache. Use a new output
directory for each run. Change a frozen input only as part of a reviewed
protocol or corpus revision.

## Add a conformance test

1. Identify the rule in the [CLIFF 1.2 specification](https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.2.0.md)
   or its [grammar](https://github.com/cliff-format/cliff/blob/main/spec/abnf/cliff-1.2.abnf).
2. Add a minimal example to the appropriate [fixture directory](tests/fixtures/).
   Include the expected diagnostic and line in [the negative fixture manifest](configs/invalid-v2.json)
   for each invalid example.
3. Update the [validator](tools/cliff_validator.py) and the corresponding
   regression tests. For a tolerant repair, include a case that Appendix C
   requires the parser to refuse.

| Fixture directory | Expected result |
| --- | --- |
| `valid/` | Exit 0 with no errors. |
| `invalid/` | Exit with a nonzero status and the expected diagnostic. |
| `layout/` | Warn by default. Fail with `--check-layout`. |
| `style/` | Exit 0 and emit a `STYLE` warning with `--style`. |
| `tolerant/` | Repair eligible inputs with `--tolerant` and reject forbidden repairs. |

Treat the [style guide](https://github.com/cliff-format/cliff/blob/main/style/README.md)
as advisory. An identifier can use letters, digits, underscores, and hyphens.
Preserve spelling and case. A single trailing comma or semicolon is valid in
CLIFF 1.2. A second terminator is a syntax error. Use the
[reference lists](https://github.com/cliff-format/cliff/tree/main/references)
for emotion and status tags.

## Change a benchmark

Document each format's dialect and the fields it preserves. Add controls that
expose lost or altered text. Keep scoring changes separate from changes to
the measured inputs. For external data, review the
[data card](docs/external-data.md) before downloading or sharing any material.

For the [UI benchmark](docs/context-study.md), version changes to the
input protocol, sample and scoring policy separately. Check scoring changes
against archived evidence. Publish only aggregate data, receipt digests
and the interpretation. Keep source files, responses and reviews local.
Only the balanced native comparison after scene review determines rank.
Report prompt controls, relay routes and historical document scores separately.

Add reference translations to [the core corpus](datasets/clarion-core/) and
deterministic edits to [the edit tasks](tests/edit-robustness/tasks.json).
Keep failed examples in the denominator.

## Submit a change

1. Create a work branch from `dev`.
2. Run `python tools/check.py` and review the
   [acceptance criteria](docs/acceptance-criteria.md). For changes to the
   external audit, also [replay the full audit](README.md#verify-the-external-audit).
3. Open a pull request against `dev`. Summarize the changes, checks, and any
   remaining failures. Follow the [version control policy](docs/version-control.md)
   for commit subjects and release merges.

Code contributions use the [MIT License](LICENSE). Third-party texts retain
their own licensing terms.
