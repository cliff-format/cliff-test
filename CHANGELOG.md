# cliff-test Changelog

## Unreleased

- Rank translation quality and value with the [six-label UI benchmark](docs/context-study.md).
  Add masked scene review for unresolved translations and publish the
  [results and sensitivity analysis](benchmark/focused-v1.2/report.md).
- Keep multilingual relay and repeated round trips separate. Retire live
  document collection and preserve offline replay of historical runs.

## 1.2.0 — 2026-12-25

- Add CLIFF 1.2.0 coverage for explicit message formats, recursive metadata and document-wide identity checks. Keep historical versions separate.

- Add the [1.2 offline comparison](benchmark/offline-v1.2/report.md) and
  three-SDK replay. Keep 1.1 source files, failure diagnostics and pilot evidence
  available through versioned readers.

The [v1.1](https://github.com/cliff-format/cliff-test/tree/v1.1) and
[v1.0](https://github.com/cliff-format/cliff-test/tree/v1.0) branches contain
the previous test protocols, data and release notes.
