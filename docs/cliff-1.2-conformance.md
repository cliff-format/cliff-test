# CLIFF 1.2.0 verification

These observations cover the local 1.2 working trees. Historical benchmark
results retain their original format versions.

| Suite | Checks passed | Scope |
| --- | ---: | --- |
| Specification examples | 53 | Files, embedded documents, grammar and vocabulary checks |
| CLIFF Test Suite | 735 | Historical tests and the [1.2 corpus](../tests/conformance/1.2) against Python, including the optional ICU probe |
| Python | 378 | Parser, validator, serializer, converters and CLI |
| JavaScript | 373 | Core, JSON, i18n, translation and Vite packages |
| .NET | 339 | Core, conformance, CLI and i18n projects |

## Shared expectations

Each implementation ran 118 document cases, 18 identity cases, seven static
message cases and 4,096 combinations of format declarations. The matrix checks
the effective format, the declaring level and the last operation. The .NET
test runner counts each loop as a single test. Do not add the vector counts
to the suite totals.

Native edit tests saved 1.0 and 1.1 documents with their original versions.
Saving a 1.0 uppercase identifier or a 1.1 cross-group short-ID collision failed.
The width checks distinguish missing and empty targets, line breaks, tab stops,
emoji sequences and unverified coverage.

## Integration observations

With sibling checkouts and built JavaScript packages, run
`node tools/check_sdk12.mjs` from `cliff-test`. The script compares the JSON
vectors in the SDK checkouts with this repository, checks accepted UTF-8 bytes,
compares 13 HUD entries, and exercises seven-byte chunks, incomplete reads and
out-of-order completion. The editor simulation owns the revision counter.

- ICU4J 78.1 accepted the structure of M1 and M2 and rejected their en-US
  styles at compilation. It rejected the nested unknown type in M3.
- The JavaScript runtime kept `@a=two` in M4 and reported `unknown-function`
  for M7 without a custom function. Fallback text did not establish success.
- With a four-cell limit, `Hi A` measured four cells and `Hi Ada` measured six.
  Two selections on the same flag produced `AX` and `BY` for the tested values.

## Limits

The corpus tests selected MF1 and MF2 syntax and model rules. It does not
establish equivalence to every ICU or Unicode MessageFormat implementation.
The static results do not certify deployment-specific argument contracts,
custom functions, locale data, markup rendering or all possible selector paths.
Run those checks in the consuming application with its formatter configuration.
