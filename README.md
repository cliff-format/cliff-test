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
  <a href="https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.1.0.md"><img alt="CLIFF 1.1" src="https://img.shields.io/badge/CLIFF-1.1-2ea043"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 or later" src="https://img.shields.io/badge/Python-3.11%2B-3776AB"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-2ea043"></a>
</p>

---

**CLIFF Test Suite** checks CLIFF 1.1 conformance, lossless round trips, and
edits. It compares ten localization formats using the same English and Chinese
texts. The reports separate file integrity from translation quality, token
usage, and latency.

| Question | Evidence |
| --- | --- |
| Which failures block acceptance? | [Acceptance criteria](docs/acceptance-criteria.md) |
| How well do the formats preserve real text? | [External audit](benchmark/external-v1.1/report.md) and [failure analysis](docs/external-failures.md) |
| How did the translation pilot perform? | [Pilot results](benchmark/luna-low-2026-12-25/report.md) and [experiment record](docs/acceptance-plan.md) |

## Reproduce the checks

Use Python 3.11 or later and Node.js. Keep the `cliff`, `cliff-python`, and
`cliff-test` checkouts in the same parent directory. For an exact replay, use
the [recorded revisions](docs/acceptance-criteria.md#replay-environment),
including [cliff-python at `9f77111`](https://github.com/cliff-format/cliff-python/tree/9f77111a067b9f1714c3e35376aa2d4cf14ab84f).

1. Open the `cliff-test` directory and activate a fresh Python virtual environment.
   A previously installed parser takes precedence over the sibling checkout.
2. Install the development dependencies and cache the two token tables.
   This step requires network access on a new machine.

   ```sh
   python -m pip install -e ".[dev]"
   python -m benchmark accept cache
   ```

3. Run all ten release checks offline.

   ```sh
   python tools/check.py
   ```

The command exits with a nonzero status if any stage fails. A successful run
checks the published results against the recorded inputs. It makes no model
calls. The full external audit runs separately.

### Run individual checks

Use `python -m benchmark accept --help` to list the commands. Run them from
the repository root. The following operations work offline after setup.

| Task | Command |
| --- | --- |
| Check conformance, round trips, and edits | `python -m benchmark accept check` |
| Recompute the pilot and verify its checksums | `python -m benchmark accept verify --run benchmark/luna-low-2026-12-25` |
| Estimate the pilot budget | `python -m benchmark accept plan` |
| Estimate the full budget | `python -m benchmark accept plan --profile full` |
| Prepare an independent review packet | `python -m benchmark accept blind --run benchmark/luna-low-2026-12-25 --out results/reviewer-a` |

## Verify the external audit

The audit covers 28,437 records from ten sources. **4,558 of 4,560 packets**
passed all applicable checks across all ten formats. CLIFF 1.1 rejected two
packets with unmatched closing braces. The [failure analysis](docs/external-failures.md)
accounts for all 706 failed packets in the [first audit](benchmark/external-v1/report.md).

1. Review the [data sources and terms of use](docs/external-data.md).
2. Download and verify the public inputs.

   ```sh
   python -m benchmark accept external fetch
   ```

3. Recompute the audit offline and compare it with the published results.

   ```sh
   python -m benchmark accept external verify
   ```

Verification succeeds when the results match, including the two known failures.
Add `--require-clean` to require zero failures. This stricter check currently
returns exit code 1. Use a new `--out` directory for each additional run.

The audit measures text preservation and estimates usage. It doesn't translate
the external corpus or measure translation quality on it.

## GPT-5.6 Luna Low

The pilot used one English user interface document and one Chinese literary
document. Each format received the same items twice, once with a shared brief
and once without it. **35 of 40 attempts** met the delivery requirements.
All four CLIFF attempts passed the structural checks. Four CSV files contained
extra columns, and one Fluent response changed source comments. One of the
CSV attempts also recorded a transport error.

Each direction has only one document. The results don't support a format ranking
or an estimate of human translation accuracy. See the [pilot report](benchmark/luna-low-2026-12-25/report.md)
for scores, failures, usage, and a separate offline comparison of all 392
entries in the [core corpus](docs/clarion-dataset-card.md).

### Run a new pilot

**The collection command sends up to 40 model requests.** Review the plan and
budget before starting. Use a new directory for each experiment.

```sh
python -m benchmark accept collect --run results/my-pilot --calls 40
python -m benchmark accept report --run results/my-pilot
python -m benchmark accept verify --run results/my-pilot
```

If collection stops, check the [recovery instructions](docs/acceptance-criteria.md#run-recovery).
Resuming fills only unattempted slots. A complete report includes failed
attempts. The full 960-call profile requires separate approval.

## Historical results

[Protocol 1](docs/acceptance-v1.md), the [DeepSeek study](BENCHMARK.md), and
the [16-unit token fixture](tests/benchmark/README.md) remain available for
replay. Their prompts, scoring rules, and denominators differ from protocol 2.
The original corpus license file is part of the frozen evidence. Use the
current commands above in place of the historical module name in that file.

## Contribute

See the [contribution guide](CONTRIBUTING.md) for the directory layout,
fixture expectations, and pull request workflow.

## License

The [MIT License](LICENSE) covers the code. See the
[core corpus licenses](datasets/clarion-core/DATA-LICENSES.md) and
[external data card](docs/external-data.md) for text usage conditions.
