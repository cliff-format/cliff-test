# CLARION 2 | pilot translation results

Requested gpt-5.6-luna at low effort through codex-cli 0.180.0-alpha.5.1 with ChatGPT login. The CLI does not attest a backend snapshot.

**35/40 usable deliveries** across 2 documents. Attempts with transport errors — 1. Failed resource checks — 5. These counts can overlap.

Local o200k_base prompts total 36,016 tokens. CLI input 373,908 includes 245,616 cached tokens. Output 30,501 includes 2,576 reasoning tokens. Session overhead and cache usage prevent conversion to a subscription charge.

## Scope

Each cell averages document scores over all scheduled attempts. Failures score zero. File-only chrF++ ignores transport errors when a complete resource survives. The rule column counts satisfied checks over all declared checks. A dash indicates no checks. Prompt tokens are local. Input and output are CLI totals. Median wall time includes process startup and contention.

SacreBLEU chrF++ signature `nrefs:1|case:mixed|eff:yes|nc:6|nw:2|space:no|version:2.5.1`. Only the primary reference is scored. Overlap and automated rules do not measure human preference.

**Descriptive pilot only.** One English UI document and one Chinese literary document, one repeat, no independent human verification of either reference. Language and domain vary together. No confidence interval, test or winner.

| Document | Domain | Direction | Items | Flagged verified |
|---|---|---|---:|---:|
| lit-classical | lit | zh-CN>en-US | 11 | 0 |
| ui-console | ui | en-US>zh-CN | 24 | 0 |

## en-US>zh-CN / bare

| Format | Usable | chrF++ | File only | Rules | Prompt | Input | Output | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cliff | 1/1 | 70.96 | 70.96 | 23/28 | 640 | 9,086 | 836 | 19.98 |
| xliff-2.1 | 1/1 | 72.82 | 72.82 | 23/28 | 990 | 9,436 | 1,255 | 27.37 |
| po | 1/1 | 73.48 | 73.48 | 23/28 | 607 | 9,055 | 747 | 18.87 |
| fluent | 1/1 | 68.62 | 68.62 | 23/28 | 564 | 9,010 | 564 | 15.12 |
| json-cliff | 1/1 | 72.46 | 72.46 | 23/28 | 786 | 9,232 | 1,030 | 23.58 |
| json-plain | 1/1 | 73.43 | 73.43 | 23/28 | 410 | 8,856 | 395 | 12.68 |
| yaml-cliff | 1/1 | 72.77 | 72.77 | 23/28 | 545 | 8,991 | 773 | 37.41 |
| csv | 0/1 | 0.00 | 0.00 | 0/28 | 855 | 9,303 | 1,000 | 50.95 |
| android | 1/1 | 72.82 | 72.82 | 23/28 | 803 | 9,251 | 785 | 21.58 |
| ios | 1/1 | 70.76 | 70.76 | 23/28 | 645 | 9,095 | 651 | 17.05 |

## en-US>zh-CN / context

| Format | Usable | chrF++ | File only | Rules | Prompt | Input | Output | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cliff | 1/1 | 66.68 | 66.68 | 23/28 | 1431 | 9,881 | 1,061 | 25.96 |
| xliff-2.1 | 1/1 | 70.55 | 70.55 | 22/28 | 1781 | 10,227 | 1,309 | 28.84 |
| po | 1/1 | 70.23 | 70.23 | 23/28 | 1398 | 9,848 | 870 | 21.68 |
| fluent | 1/1 | 71.53 | 71.53 | 23/28 | 1355 | 9,801 | 592 | 15.64 |
| json-cliff | 1/1 | 70.25 | 70.25 | 23/28 | 1577 | 10,027 | 1,082 | 24.54 |
| json-plain | 1/1 | 68.58 | 68.58 | 23/28 | 1201 | 9,649 | 757 | 19.07 |
| yaml-cliff | 1/1 | 66.14 | 66.14 | 22/28 | 1336 | 9,782 | 819 | 21.13 |
| csv | 0/1 | 0.00 | 0.00 | 0/28 | 1646 | 10,094 | 1,006 | 24.32 |
| android | 1/1 | 69.81 | 69.81 | 23/28 | 1594 | 10,040 | 800 | 21.17 |
| ios | 1/1 | 71.41 | 71.41 | 25/28 | 1436 | 9,882 | 633 | 18.01 |

## zh-CN>en-US / bare

| Format | Usable | chrF++ | File only | Rules | Prompt | Input | Output | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cliff | 1/1 | 36.55 | 36.55 | 6/12 | 475 | 8,923 | 656 | 16.77 |
| xliff-2.1 | 1/1 | 34.66 | 34.66 | 6/12 | 665 | 9,113 | 883 | 21.17 |
| po | 1/1 | 36.40 | 36.40 | 5/12 | 467 | 8,915 | 659 | 16.90 |
| fluent | 1/1 | 35.75 | 35.75 | 6/12 | 500 | 8,946 | 519 | 14.98 |
| json-cliff | 1/1 | 36.18 | 36.18 | 5/12 | 565 | 9,013 | 768 | 19.10 |
| json-plain | 1/1 | 39.01 | 39.01 | 5/12 | 347 | 8,791 | 361 | 11.76 |
| yaml-cliff | 1/1 | 36.69 | 36.69 | 6/12 | 428 | 8,876 | 637 | 16.94 |
| csv | 0/1 | 0.00 | 0.00 | 0/12 | 602 | 9,046 | 849 | 27.32 |
| android | 1/1 | 37.49 | 37.49 | 6/12 | 625 | 9,071 | 633 | 16.55 |
| ios | 1/1 | 35.66 | 35.66 | 6/12 | 549 | 8,993 | 562 | 16.04 |

## zh-CN>en-US / context

| Format | Usable | chrF++ | File only | Rules | Prompt | Input | Output | Median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| cliff | 1/1 | 37.72 | 37.72 | 6/12 | 872 | 9,320 | 888 | 21.60 |
| xliff-2.1 | 1/1 | 38.99 | 38.99 | 4/12 | 1062 | 9,510 | 891 | 26.99 |
| po | 1/1 | 37.79 | 37.79 | 4/12 | 864 | 9,312 | 632 | 17.06 |
| fluent | 0/1 | 0.00 | 0.00 | 0/12 | 897 | 9,345 | 621 | 19.03 |
| json-cliff | 1/1 | 37.56 | 37.56 | 5/12 | 962 | 9,412 | 771 | 18.98 |
| json-plain | 1/1 | 41.68 | 41.68 | 6/12 | 744 | 9,192 | 366 | 12.07 |
| yaml-cliff | 1/1 | 38.73 | 38.73 | 4/12 | 825 | 9,273 | 657 | 16.68 |
| csv | 0/1 | 0.00 | 0.00 | 0/12 | 999 | 9,447 | 952 | 22.39 |
| android | 1/1 | 36.17 | 36.17 | 6/12 | 1022 | 9,472 | 642 | 16.46 |
| ios | 1/1 | 35.33 | 35.33 | 6/12 | 946 | 9,392 | 589 | 16.37 |

## Failed attempts

- `ui-console__csv__bare__0` — cli-error, csv-column-count
- `ui-console__csv__context__0` — csv-column-count
- `lit-classical__csv__context__0` — csv-column-count
- `lit-classical__csv__bare__0` — csv-column-count
- `lit-classical__fluent__context__0` — resource-structure-changed

## Paired differences

CLIFF minus peer in chrF++ points. Repeats are averaged within document. Intervals are marginal paired document bootstrap intervals. Holm covers 36 planned contrasts. A dash means insufficient evidence.

| Direction | Arm | Peer | Documents | Difference | 95% interval | Holm p |
|---|---|---|---:|---:|---|---:|
| en-US>zh-CN | bare | xliff-2.1 | 1 | -1.86 | — | — |
| en-US>zh-CN | bare | po | 1 | -2.52 | — | — |
| en-US>zh-CN | bare | fluent | 1 | +2.34 | — | — |
| en-US>zh-CN | bare | json-cliff | 1 | -1.50 | — | — |
| en-US>zh-CN | bare | json-plain | 1 | -2.47 | — | — |
| en-US>zh-CN | bare | yaml-cliff | 1 | -1.81 | — | — |
| en-US>zh-CN | bare | csv | 1 | +70.96 | — | — |
| en-US>zh-CN | bare | android | 1 | -1.86 | — | — |
| en-US>zh-CN | bare | ios | 1 | +0.20 | — | — |
| en-US>zh-CN | context | xliff-2.1 | 1 | -3.87 | — | — |
| en-US>zh-CN | context | po | 1 | -3.55 | — | — |
| en-US>zh-CN | context | fluent | 1 | -4.85 | — | — |
| en-US>zh-CN | context | json-cliff | 1 | -3.57 | — | — |
| en-US>zh-CN | context | json-plain | 1 | -1.90 | — | — |
| en-US>zh-CN | context | yaml-cliff | 1 | +0.54 | — | — |
| en-US>zh-CN | context | csv | 1 | +66.68 | — | — |
| en-US>zh-CN | context | android | 1 | -3.13 | — | — |
| en-US>zh-CN | context | ios | 1 | -4.73 | — | — |
| zh-CN>en-US | bare | xliff-2.1 | 1 | +1.89 | — | — |
| zh-CN>en-US | bare | po | 1 | +0.15 | — | — |
| zh-CN>en-US | bare | fluent | 1 | +0.80 | — | — |
| zh-CN>en-US | bare | json-cliff | 1 | +0.37 | — | — |
| zh-CN>en-US | bare | json-plain | 1 | -2.46 | — | — |
| zh-CN>en-US | bare | yaml-cliff | 1 | -0.14 | — | — |
| zh-CN>en-US | bare | csv | 1 | +36.55 | — | — |
| zh-CN>en-US | bare | android | 1 | -0.94 | — | — |
| zh-CN>en-US | bare | ios | 1 | +0.89 | — | — |
| zh-CN>en-US | context | xliff-2.1 | 1 | -1.27 | — | — |
| zh-CN>en-US | context | po | 1 | -0.06 | — | — |
| zh-CN>en-US | context | fluent | 1 | +37.72 | — | — |
| zh-CN>en-US | context | json-cliff | 1 | +0.16 | — | — |
| zh-CN>en-US | context | json-plain | 1 | -3.96 | — | — |
| zh-CN>en-US | context | yaml-cliff | 1 | -1.00 | — | — |
| zh-CN>en-US | context | csv | 1 | +37.72 | — | — |
| zh-CN>en-US | context | android | 1 | +1.55 | — | — |
| zh-CN>en-US | context | ios | 1 | +2.40 | — | — |

## Separate offline comparison

All 16 documents, 392 items. Token counts use o200k_base on blank resources. Native context uses each exporter’s metadata channel. These representations retain different amounts of information. The translation experiment supplied a common brief instead. Edits count applicable deterministic operations on two documents.

| Dialect | Bare tokens | Native context tokens | Facts kept | Edits passed |
|---|---:|---:|---:|---:|
| cliff | 24,098 | 47,275 | 2464/2464 | 38 |
| xliff-2.1 | 29,624 | 105,932 | 2464/2464 | 38 |
| po | 23,994 | 61,085 | 2414/2464 | 36 |
| fluent | 36,875 | 74,117 | 2414/2464 | 32 |
| json-cliff | 26,164 | 57,472 | 2464/2464 | 38 |
| json-plain | 20,423 | 61,581 | 2023/2464 | 36 |
| yaml-cliff | 23,268 | 52,529 | 2464/2464 | 38 |
| csv | 28,684 | 140,469 | 2464/2464 | 38 |
| android | 41,004 | 77,581 | 2414/2464 | 32 |
| ios | 38,554 | 75,526 | 2414/2464 | 32 |

## Audit trail

Concurrency settings observed: [1, 4]. Compare file contracts within these exporter dialects. Native platform compilers and application runtimes were not exercised.

[Plan](plan.json) · [Raw attempts](cells/) · [Scored attempts](scores.jsonl) · [Summary](summary.json) · [Integrity manifest](checksums.json)
