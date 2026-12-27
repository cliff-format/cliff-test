<h1 align="center">CLIFF Test Suite</h1>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/cliff-wordmark-dark.svg">
    <img alt="CLIFF — the Contextual Localization Integrated File Format"
         src="docs/assets/cliff-wordmark-light.svg"
         width="420">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.2.0.md"><img alt="CLIFF 1.2" src="https://img.shields.io/badge/CLIFF-1.2-2ea043"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 or later" src="https://img.shields.io/badge/Python-3.11%2B-3776AB"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2ea043"></a>
</p>

---

**CLIFF Test Suite** checks CLIFF 1.0, 1.1 and 1.2 conformance, lossless round trips, and
edits. The offline audit compares ten localization formats. The translation
benchmark ranks three ways to supply context for six ambiguous UI labels.

| Question | Evidence |
| --- | --- |
| How does 1.2 compare on size, retention and SDK behavior? | [Full offline results](benchmark/offline-v1.2/report.md) · [JSON](benchmark/offline-v1.2/summary.json) · [Core CSV](benchmark/offline-v1.2/core.csv) |
| Which failures block acceptance? | [Acceptance criteria](docs/acceptance-criteria.md) |
| How well do the formats preserve real text? | [External audit](benchmark/external-v1.2/report.md) |
| Which layout leads on translation quality and cost? | [Results](benchmark/focused-v1.2/report.md) · [Context study](docs/context-study.md) · [Dataset card](datasets/context-v1/README.md) |

## CLIFF 1.2 conformance

Run `python -m pytest tests/test_cliff12.py` with the matching `cliff-python`
checkout beside this repository or installed in the environment. The
[versioned vectors](tests/conformance/1.2) provide independent expectations
for document validity, canonical UTF-8, duplicate positions, format inheritance
and message checks. The standalone validator delegates 1.2 checks to the SDK.
Set `ICU4J_JAR` to a local ICU4J 78.1 JAR and put a JDK 17 or newer on `PATH`
to include the independent MF1 parser and en-US style compilation probe.
Run `node tools/check_sdk12.mjs` after building the sibling JS packages to
compare the SDK fixtures and exercise the compiled runtime. See the
[observations and verification scope](docs/cliff-1.2-conformance.md).

## Reproduce the checks

Use Python 3.11 or later and Node.js. Keep the CLIFF 1.2 checkouts of
`cliff`, `cliff-python` and `cliff-test` in the same parent directory.
The full SDK check also needs `cliff-js` and `cliff-dotnet`. Use version branches for older benchmarks.

1. Open the `cliff-test` directory and activate a fresh Python virtual environment.
   A previously installed parser takes precedence over the sibling checkout.
2. Install the development dependencies and cache the two token tables.
   This step requires network access on a new machine.

   ```sh
   python -m pip install -e ".[dev,external]"
   python -m benchmark accept cache
   ```

3. Run the release checks offline.

   ```sh
   python tools/check.py
   ```

The command exits with a nonzero status if any stage fails. A successful run
checks the 1.2 corpus, validators and offline controls. It makes no model
calls. The full external audit runs separately.

### Run individual checks

Run the following commands offline after setup. Use `python -m benchmark
context --help` to inspect the translation workflow.

| Task | Command |
| --- | --- |
| Check conformance, round trips, and edits | `python -m benchmark accept check` |
| Inspect the official translation plan | `python -m benchmark context plan` |
| Inspect the supplementary relay plan | `python -m benchmark context plan --profile relay` |

## Verify the external audit

The [CLIFF 1.2 audit](benchmark/external-v1.2/report.md) covers 28,437 records
from ten sources. All 4,560 packets passed all applicable checks across ten
formats. The audit preserves literal braces as plain text.

Review the [data sources and terms](docs/external-data.md). Run
`python -m benchmark accept external fetch` once to prepare the cache.
Build the sibling JavaScript packages with `pnpm build` in `cliff-js`.
Build the .NET runner with the .NET 10 SDK or later and the net10.0
targeting pack. Prepare the dependencies before working offline.

From `cliff-test`, use fresh output paths for each run.

```sh
dotnet build tools/sdk12/Runner.csproj -c Release -p:NuGetAudit=false
node tools/check_sdk12.mjs
python -m benchmark accept external verify --out results/external --require-clean
python -m benchmark accept sdk --out results/sdk
python -m benchmark accept offline --external results/external --sdk results/sdk --out results/core --verify
```

The final command checks external evidence and the SDK log, runs both versions
on every core document and compares `summary.json` and `core.csv` with the
[published data](benchmark/offline-v1.2/). Omit `--verify` to generate a
new local comparison. Keep the external rows and references local.

## Translation quality and value

**CLIFF entry context ranked first for quality and value** in the
[six-label UI benchmark](benchmark/focused-v1.2/report.md). Each layout
used the same instruction and scene for 108 matched translations from
English into Simplified Chinese, Japanese and German.

| Native layout | Quality after scene review | Estimated credits per 1,000 translations |
| --- | ---: | ---: |
| CLIFF entry (E0) | **90.74%** | **15.92** |
| CLIFF group (G0) | 87.04% | 16.74 |
| PO with comments (P0) | 85.19–87.04% | 17.21 |

The ranking uses the balanced part of the 1,050-trial run. The range
reflects unresolved judgments. If all newly accepted English terms stay
unresolved, no layout qualifies under the two-point rule. Charging every
input token at the uncached rate nearly eliminates the price difference.
See the [analysis](benchmark/focused-v1.2/report.md), [aggregate data](benchmark/focused-v1.2/aggregate.json)
and [comparison table](benchmark/focused-v1.2/comparison.csv).

Only the [focused first-hop benchmark](docs/context-study.md) determines
this ranking. The [relay study](docs/context-study.md#supplementary-relay-study)
measures semantic retention across languages and repeated round trips
separately. The [document pilot](docs/acceptance-plan.md) is available
for historical replay only.

## Version branches

`main` contains the current corpus, methodology and evidence. For earlier
versions check out [v1.1](https://github.com/cliff-format/cliff-test/tree/v1.1)
or [v1.0](https://github.com/cliff-format/cliff-test/tree/v1.0) together with
the matching `cliff` and `cliff-python` branches. Older document fixtures
on `main` test backward compatibility only.

## Contribute

See the [contribution guide](CONTRIBUTING.md) for the directory layout,
fixture expectations, and pull request workflow.

## License

The [MIT License](LICENSE) covers the code. See the
[core corpus licenses](datasets/clarion-core/DATA-LICENSES.md),
[external data card](docs/external-data.md) and [context dataset](datasets/context-v1/README.md) for text usage conditions.
