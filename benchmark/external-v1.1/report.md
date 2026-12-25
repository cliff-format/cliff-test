# External corpus audit 1.1

**4,558 of 4,560 packets passed** every applicable check across ten formats. The audit covered 28,437 records and 27,883 distinct normalized source texts. The offline audit made 0 model calls.

[Data and reproduction](../../docs/external-data.md) · [Failure analysis](../../docs/external-failures.md) · [Detailed results](summary.json)

## Coverage

| Dataset | Source | Reference level | Records | Unique sources | Packets | Paired |
|---|---|---|---:|---:|---:|---:|
| PoetMT | zh-CN | poem | 772 | 772 | 772 | 772 |
| CCPM | zh-CN | source | 2,720 | 2,708 | 136 | 0 |
| earth-online-guide | zh-CN | chapter | 127 | 127 | 127 | 127 |
| Meme-Translation-Bench | zh-CN | sense | 3,638 | 3,634 | 703 | 0 |
| AITD | en-US | term | 2,442 | 2,442 | 123 | 2,442 |
| ParaMed | en-US | sentence | 2,102 | 2,101 | 106 | 2,102 |
| CSL | zh-CN | source | 1,000 | 1,000 | 1,000 | 0 |
| XDailyDialog | en-US | turn | 7,716 | 7,438 | 996 | 7,716 |
| BMELD | en-US | turn | 2,601 | 2,392 | 274 | 2,601 |
| Wesnoth | en-US | message | 5,319 | 5,306 | 323 | 5,319 |

Of 21,079 paired records, 18,637 have text translations and the rest have terminology references. The source category has no target. The sense category has suggested translations for a specific meaning only. Unique counts are per dataset. The overall count also removes cross-dataset duplicates.

144 verse extracts also appear in 94 complete poems. Keep related extracts and poems together. 67 English poetry references contain Chinese annotation markers and need review.

## Packets passed / tested

Every packet goes through source recovery. Only successful inputs proceed to editing. The reference check independently tests files populated with existing translations. It measures how well each format preserves the text. The last column counts each failed packet once per format.

Independent checks compare Fluent output with the official parser and runtime and Android XML text with libxml2.

| Format | Source | Edit | Reference | Failed packets |
|---|---:|---:|---:|---:|
| cliff | 4,558/4,560 | 4,558/4,558 | 2,719/2,721 | 2 |
| xliff-2.1 | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| po | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| fluent | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| json-cliff | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| json-plain | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| yaml-cliff | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| csv | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| android | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| ios | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |

The separate CLIFF round trip with native context and reserialization failed on 2 packets. Use `--require-clean` to return a nonzero exit code on any loss.

## GPT-5.6 Luna Low

These are usage estimates for one repeat of ten formats and two context conditions. Samples take equal numbers of packets from each domain regardless of outcome. The full scenario uses every packet.

| Packets per domain | Records | Calls | Prompt tokens | Estimated input tokens | Estimated output tokens |
|---|---:|---:|---:|---:|---:|
| 1 | 108 | 200 | 276,260 | 1,965,860 | 151,400 |
| 5 | 518 | 1,000 | 875,812 | 9,323,812 | 757,000 |
| 20 | 2,053 | 4,000 | 2,838,854 | 36,630,854 | 3,028,000 |
| all | 28,437 | 91,200 | 45,152,972 | 815,610,572 | 69,038,400 |

The 39 pilot calls without transport errors had median input overhead of 8,448 tokens and median output of 757 tokens per call. Text length, reasoning and caching affect actual usage. Three repeats triple the projected calls and token totals. These estimates do not establish a price or remaining quota.
