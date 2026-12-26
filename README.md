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
edits. It compares ten localization formats using the same English and Chinese
texts. The reports separate file integrity from translation quality, token
usage, and latency.

| Question | Evidence |
| --- | --- |
| How does 1.2 compare on size, retention and SDK behavior? | [Full offline results](benchmark/offline-v1.2/report.md) · [JSON](benchmark/offline-v1.2/summary.json) · [Core CSV](benchmark/offline-v1.2/core.csv) |
| Which failures block acceptance? | [Acceptance criteria](docs/acceptance-criteria.md) |
| How well do the formats preserve real text? | [External audit](benchmark/external-v1.2/report.md) |
| How can I test whether a model uses context? | [Context study](docs/context-study.md) · [Dataset card](datasets/context-v1/README.md) |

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

Use `python -m benchmark accept --help` to list the commands. Run them from
the repository root. The following operations work offline after setup.

| Task | Command |
| --- | --- |
| Check conformance, round trips, and edits | `python -m benchmark accept check` |
| Estimate the pilot budget | `python -m benchmark accept plan` |
| Estimate the full budget | `python -m benchmark accept plan --profile full` |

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

## Optional translation experiments

### Context placement and semantic retention

Use `python -m benchmark context plan --profile focused` to inspect the
multilingual UI controls. Use `--profile relay` for matched translations across
four domains, including cross-language chains and repeated round trips.
Both plans work offline. They share a [versioned dataset](datasets/context-v1/README.md)
and a [scoring protocol](docs/context-study.md). Only `context collect` and
`context judge` send prompts to a model.

### Document translation

Run `python -m benchmark accept plan` to inspect the 40-request pilot or
add `--profile full` to inspect the 960-request plan. Neither plan sends
requests. Within this protocol, only `accept collect` contacts a model. Use a fresh directory
under `results/` for each experiment. See [acceptance criteria](docs/acceptance-criteria.md).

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
[core corpus licenses](datasets/clarion-core/DATA-LICENSES.md) and
[external data card](docs/external-data.md) for text usage conditions.
