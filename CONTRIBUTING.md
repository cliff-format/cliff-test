# Contributing to cliff-test

This project owns the verification story for the CLIFF specification in the
sibling `cliff` repository.

## Branches and pull requests

Development integrates on `dev`; `main` is release-only. Create work branches from `dev` and
target `dev` with pull requests. Release pull requests merge `dev` into `main` with a merge
commit; tags are created on `main`. See [docs/version-control.md](docs/version-control.md).

## What we need

1. **Conformance fixtures** — one directory per question, under
   `tests/fixtures/`: `valid/`, `invalid/`, `layout/`, `style/`, `tolerant/`.
   Each suite is checked in the mode it is about, so put a fixture in the suite
   whose mode proves it: a document that is valid CLIFF but written in a shape
   the style guide discourages belongs in `style/`, not in `invalid/`.
2. **Validator changes** — keep `tools/cliff_validator.py` in lockstep with
   [cliff-1.1.0.md](https://github.com/cliff-format/cliff/blob/main/spec/cliff-1.1.0.md).
3. **Benchmark improvements** — add a dialect, controls and fairness notes under
   `clarion/acceptance/`. Version the protocol before changing the locked inputs.
4. **Quality corpus growth** — difficult translation cases plus gold
   references in `tests/quality/`.
5. **Robustness tasks** — realistic model-style edits in
   `tests/edit-robustness/tasks.json`.

## Before submitting

```bash
python tools/check.py
```

See the [acceptance criteria](docs/acceptance-criteria.md) for the ten release checks.
The legacy sub-suite `tests/run_all.py` prints the mode and expected exit code.
The expectations are:

| Suite | Expectation |
| --- | --- |
| `valid/` | exit 0, zero errors |
| `invalid/` | non-zero exit, at least one error |
| `layout/` | exit 0 by default (the finding is a warning in 1.1), non-zero under `--check-layout` |
| `style/` | exit 0 with `--style`, and at least one `STYLE` warning |
| `tolerant/` | exit 0 under `--tolerant` for the repairable files; non-zero for the ones Appendix C.5 forbids repairing |

Two rules about what a fixture may assert:

- **A style deviation is never an error.** A document with `snake_case` ids or a
  trailing `;` is valid CLIFF 1.1; only `--style` may complain, and only as a
  warning.
- **A tolerant fixture must be paired with its refusal.** If you add a document
  the tolerant parser should repair, also add one it must refuse, so Appendix
  C.5 stays covered (`tests/run_all.py` warns when the refusal set is empty).

## License

All contributions are under the MIT License.
