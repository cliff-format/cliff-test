# CLIFF 1.2 offline benchmark

**CLIFF used the fewest tokens with native context on the 392-entry core set.**
It used 47,375 tokens, 22.9% fewer than PO, the next smallest export.
Plain JSON was smallest on stripped inputs in both corpora. All ten formats
passed every applicable text check on the 4,560 external packets.

[Machine-readable results](summary.json) · [Core file measurements](core.csv) ·
[External breakdown](../external-v1.2/report.md) · [Reproduction](../../README.md#verify-the-external-audit)

## Core results

The same 16 English and Chinese documents go through ten converters. Each
file count measures an untranslated input. The two prompt columns include
instructions and the stripped file. Only the last prompt adds the common brief.
All counts use o200k_base, one pass, without model or transport overhead.

| Format | Stripped file | Native context file | Facts kept / 2,464 | MF1 / 20 | Edits passed | Bare prompt | Brief prompt |
|---|---:|---:|---:|---:|---:|---:|---:|
| cliff | 24,198 | 47,375 | 2,464 | 20 | 304 | 25,526 | 53,429 |
| po | 26,738 | 61,484 | 2,414 | 0 | 285 | 28,066 | 55,969 |
| json-plain | 20,423 | 61,923 | 2,023 | 0 | 285 | 21,671 | 49,574 |
| yaml-cliff | 23,676 | 63,276 | 2,464 | 20 | 304 | 24,972 | 52,875 |
| json-cliff | 26,764 | 73,785 | 2,464 | 20 | 304 | 28,124 | 56,027 |
| fluent | 39,659 | 74,556 | 2,414 | 0 | 259 | 40,907 | 68,810 |
| ios | 41,028 | 75,925 | 2,414 | 0 | 259 | 42,308 | 70,211 |
| android | 43,479 | 77,980 | 2,414 | 0 | 259 | 44,727 | 72,630 |
| xliff-2.1 | 29,624 | 105,932 | 2,464 | 0 | 304 | 30,968 | 58,871 |
| csv | 28,684 | 140,469 | 2,464 | 0 | 304 | 29,996 | 57,899 |

- The 2,464 nonempty facts cover header data, source and target text, and
  effective entry metadata after a bilingual round trip. The score uses
  [the common field comparison](../metrics/fidelity.py), including whitespace
  normalization. Strict source and reference controls check text separately.
- MF1 counts recovered effective declarations in the returned CLIFF model.
  A zero can coexist with exact message text. CLIFF, JSON-CLIFF and YAML-CLIFF
  retained both all shared facts and every declaration. The other exports
  made no such round trip through these adapters. This test does not execute
  messages or establish runtime compatibility.
- File sizes depend on these serializers and schemas. The JSON and YAML
  CLIFF exports include the SDK's operation maps. JSON-plain uses the
  benchmark's metadata convention for the context arm. The CSV schema has
  dedicated metadata columns. These are representative outputs of the tested
  tools, not minimum sizes for the underlying syntaxes.
- Each of 320 chains proposes 12 edits. Of 3,840 proposals, 2,867 applied
  to the tested dialect and arm. All applicable edits passed strict validity
  and intent checks. Other proposals are excluded from the pass count.
  A separate 100-step CLIFF sequence passed with 97 changes and three
  expected no-ops.

## Corpus and message formats

The [locked 1.2 inputs](../../configs/core-v2.lock.json) use canonical IDs for
references and scoring rules. [Twenty entries](../../configs/core-1.2-formats.json)
declare MF1 and the remaining 372 use plain text. MF2 conformance is covered
by [separate fixtures](../../tests/conformance/1.2/).

## External data and SDK agreement

Across ten datasets, each format passed 4,560 source checks, 4,560 edits and
2,721 reference checks. The 28,437 source records include 27,883 distinct
normalized texts. The 21,079 paired records include 18,637 translations and
2,442 terminology references. The references are reused records.

| Format | Stripped inputs | Bare prompts | Brief prompts | Paired outputs |
|---|---:|---:|---:|---:|
| json-plain | 1,061,973 | 1,417,653 | 1,841,672 | 820,038 |
| yaml-cliff | 1,363,632 | 1,732,992 | 2,157,011 | 1,642,758 |
| cliff | 1,399,276 | 1,777,756 | 2,201,775 | 1,658,389 |
| po | 1,568,237 | 1,946,717 | 2,370,736 | 1,725,675 |
| json-cliff | 1,694,347 | 2,081,947 | 2,505,966 | 1,888,221 |
| csv | 1,703,713 | 2,077,633 | 2,501,652 | 1,792,929 |
| xliff-2.1 | 1,997,460 | 2,380,500 | 2,804,519 | 2,116,297 |
| fluent | 2,118,502 | 2,474,182 | 2,898,201 | 1,513,971 |
| ios | 2,209,092 | 2,573,892 | 2,997,911 | 1,577,349 |
| android | 2,474,891 | 2,830,571 | 3,254,590 | 1,755,281 |

Python, JavaScript and .NET processed each document below. The last column
measures the canonical CLIFF files with native context used in this check.

| Input | Documents per SDK | Entries per SDK | File tokens |
|---|---:|---:|---:|
| core-reference | 16 | 392 | 63,399 |
| core-source | 16 | 392 | 47,375 |
| external-reference | 2,721 | 21,079 | 1,728,243 |
| external-source | 4,560 | 28,437 | 1,482,768 |
| Total | 7,313 | 50,300 | 3,321,785 |

**Zero differences.** The runners compared paths, local IDs, source, target,
status and five resolved fields, canonical output and output after appending
` [v2]` to the last source. They reopened edited files and checked stable
serialization. Python generated the common canonical inputs and checked them
against the in-memory data. Agreement on these inputs cannot rule out a
shared defect. Use the independent conformance vectors for invalid inputs.

## Interpretation

For compact files with translation context, CLIFF led this core comparison.
For sending stripped strings, JSON-plain used fewer tokens. Passing all
118,410 external checks establishes text preservation for the tested data and
adapters. It cannot rank translators or predict model output validity, cost or
latency. This run made **zero model calls**.
