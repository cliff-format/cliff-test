# External audit failure analysis

The second audit resolved 704 of the 706 failed packets. The same two packets
still fail CLIFF 1.1 brace validation. There were no new failed packets.

Both audits used the same 28,437 records, 4,560 packets and ten formats. Two
complete runs after the fixes produced identical file hashes. Neither run
called a translation model. The strict zero-loss check still returns 1.

[Original report](../benchmark/external-v1/report.md) · [Retest](../benchmark/external-v1.1/report.md) ·
[Failure ledger](../benchmark/external-v1.1/failures.csv) · [Diagnostic results](../benchmark/external-v1.1/diagnosis.json)

## Counting failures

Count a packet once per format if it fails source recovery, editing or reference
recovery. Skipped edits never count as passes. The ledger has 720 rows for 706
distinct packets. Fluent alone failed on 663 packets and Android alone on 29.
Another 12 failed on both. Two failed on both CLIFF and Fluent.

| Cause | Original failures | Remaining | Change |
|---|---:|---:|---|
| Fluent leading or trailing whitespace | 359 | 0 | Quote sensitive values and decode the literal on import. |
| Fluent multiline text | 318 | 0 | Use one string literal with Unicode escapes and encode each metadata field separately. |
| Android double hyphen in a comment | 31 | 0 | Escape unsafe hyphens inside tagged JSON strings. |
| Android comment ending in a hyphen | 10 | 0 | Keep the final hyphen separate from the XML closing delimiter. |
| CLIFF unmatched closing brace | 2 | 2 | Report the correct source field line and retain the rejection. |

## The two CLIFF failures

The [CLIFF 1.1 string rules](https://github.com/cliff-format/cliff/blob/d82afc0115f055e1d41d604a07f3889d87fa448d/spec/cliff-1.1.0.md#L242-L270)
allow literal braces inside a string.
[Section 14](https://github.com/cliff-format/cliff/blob/d82afc0115f055e1d41d604a07f3889d87fa448d/spec/cliff-1.1.0.md#L1023-L1042)
also requires brace balance whenever a string contains a brace. That check
applies even without a complete ICU expression. No CLIFF 1.1 escape decodes
to a lone closing brace exempt from the check. Adding a backslash changes the
decoded source. Both failures illustrate a limit on representing arbitrary text.

The diagnostic checks the SHA-256 of the [pinned BMELD CSV](https://github.com/XL2248/CPCC/blob/34c9d87e877539e182e76e4d36f5a342dead2670/BMELD_data/test_sent_emo.csv),
reads the original line bytes and compares the record number and English
column with the parsed entry. Byte 0x7D already occurs in both source rows.
Parsing recovers the exact source and reserialization produces identical bytes.
Byte offsets start at zero. File line numbers start at one.

| Packet and entry | Dialogue and turn | CSV record / line / byte offset | CLIFF source line in input / reference / native context |
|---|---|---|---|
| `screen-04126 / u014` | `167-13` | 1638 / 1556 / 5 | 75 / 88 / 90 |
| `screen-04202 / u004` | `243-3` | 2412 / 2262 / 47 | 25 / 28 / 30 |

- The English source for `167-13` starts with `}`. Removing that one character
  makes both the English and Chinese text identical to the previous turn.
  [MELD records 1637 and 1638](https://github.com/declare-lab/MELD/blob/master/data/MELD/test_sent_emo.csv#L1562-L1565)
  have different speakers and content. Review the segmentation and translation
  before using this record as a reference.
- The English source for `243-3` contains `H3CF1F3&\blur3}`, which resembles a
  subtitle styling fragment. [The corresponding MELD turn](https://github.com/declare-lab/MELD/blob/master/data/MELD/test_sent_emo.csv#L2268-L2272)
  lacks the fragment and also differs in wording and segmentation. The evidence
  identifies the BMELD column containing the fragment. Its origin is uncertain.
- In a separate diagnostic, removing only the suspect spans from in-memory
  copies let both packets pass all ten formats. The copies do not contribute
  to the official scores. Passing the structural checks cannot verify the translations.
- The Python validator originally pointed to entry headers on lines 74 and 24.
  It now reports the first line of the affected field. Both validators agree
  on the line and error category in all three projections. The ICU rule is unchanged.

## Fluent and Android

The old Fluent exporter inserted content directly into physical lines and the
importer stripped whitespace on every line. During source recovery, 357 packets
lost outer whitespace and 239 contained line breaks. Of the multiline packets,
237 failed syntax checks. Two passed the old line check but lost indented text
on import. Reference recovery exposed 151 multiline failures and three cases
of whitespace drift. Some failures occurred at both stages.

The exporter now follows the [Fluent string literal rules](https://projectfluent.org/fluent/guide/special.html).
The audit tests literal text delivery without executing ICU interpolation.
The official Fluent parser checks message structure and the runtime evaluates
the text. The audit compares identifiers, order, complete values and source
comments with the originals.

Android previously embedded source text directly in XML comments.
[XML 1.0 section 2.5](https://www.w3.org/TR/xml/#sec-comments) forbids double
hyphens within a comment and a trailing hyphen against the closing delimiter.
All 41 packets failed source recovery. Eighteen also failed reference recovery.
The converter now uses tagged `cliff-json:` strings for unsafe metadata.
It decodes only tagged values and preserves element text. The independent
libxml2 reader disables recovery, network access and entity resolution.
This audit does not run Android AAPT2.

## Reproduce the comparison

The original audit used cliff-test `ef866c2aa5e7` and cliff-python `80719ec`.
The retest corresponds to cliff-test `b4724ea49ab3` and cliff-python `9f77111`.
Both library revisions report version 0.2.1, so use the commit identifiers.
The English reports use the same summary data as the original runs.

Prepare [the input cache and token table](external-data.md) for both versions.
Use separate checkouts for the original and current suites. Follow the original
checkout's README to run its external verifier with `--out results/failure-review-before`.
Keep that output and pass its actual path to `--before` in the current checkout.

~~~sh
python -m benchmark accept external verify --out results/failure-review-verified --jobs 6 --require-clean
python -m tools.diagnose_external --before results/failure-review-before --after results/failure-review-verified
~~~

The first command returns 1 for the two known failures even when the report
matches. The second returns 0 when the ledger and both diagnostics match.
The source rows, review flags and overlap records match byte for byte between
runs. Prompt hashes, usage and checks also match for all eight formats outside
Fluent and Android. The pilot replays the original Fluent pattern mode.
The public ledger contains no source or reference text.
