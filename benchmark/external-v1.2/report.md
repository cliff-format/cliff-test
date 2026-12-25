# External corpus audit 1.2

**4,560 of 4,560 packets passed** every applicable check across ten formats. The audit covered 28,437 records and 27,883 distinct normalized source texts. The offline audit made 0 model calls.

[Data and reproduction](../../docs/external-data.md) · [Detailed results](summary.json)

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
| cliff | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| xliff-2.1 | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| po | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| fluent | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| json-cliff | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| json-plain | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| yaml-cliff | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| csv | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| android | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |
| ios | 4,560/4,560 | 4,560/4,560 | 2,721/2,721 | 0 |

## Token counts

Whole-file and prompt totals use o200k_base. Both prompt arms carry the same resource. The context arm adds a shared brief. Reference files cover paired packets only.

| Format | Input files | Bare prompts | Context prompts | Reference files |
|---|---:|---:|---:|---:|
| cliff | 1,399,276 | 1,777,756 | 2,201,775 | 1,658,389 |
| xliff-2.1 | 1,997,460 | 2,380,500 | 2,804,519 | 2,116,297 |
| po | 1,568,237 | 1,946,717 | 2,370,736 | 1,725,675 |
| fluent | 2,118,502 | 2,474,182 | 2,898,201 | 1,513,971 |
| json-cliff | 1,694,347 | 2,081,947 | 2,505,966 | 1,888,221 |
| json-plain | 1,061,973 | 1,417,653 | 1,841,672 | 820,038 |
| yaml-cliff | 1,363,632 | 1,732,992 | 2,157,011 | 1,642,758 |
| csv | 1,703,713 | 2,077,633 | 2,501,652 | 1,792,929 |
| android | 2,474,891 | 2,830,571 | 3,254,590 | 1,755,281 |
| ios | 2,209,092 | 2,573,892 | 2,997,911 | 1,577,349 |

The separate CLIFF round trip with native context and reserialization failed on 0 packets. Use `--require-clean` to return a nonzero exit code on any loss.

## GPT-5.6 Luna Low

These are usage estimates for one repeat of ten formats and two context conditions. Samples take equal numbers of packets from each domain regardless of outcome. The full scenario uses every packet.

| Packets per domain | Records | Calls | Prompt tokens |
|---|---:|---:|---:|
| 1 | 108 | 200 | 282,444 |
| 5 | 518 | 1,000 | 905,502 |
| 20 | 2,053 | 4,000 | 2,956,554 |
| all | 28,437 | 91,200 | 46,827,876 |

Counts exclude transport overhead, reasoning and model output.
