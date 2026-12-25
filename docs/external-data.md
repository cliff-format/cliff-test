# External corpus data card

The CLIFF Test Suite checks how ten localization formats preserve real text.
The external audit uses 28,437 records from ten sources. It measures source
recovery, editing, reference recovery and prompt length. It runs offline and
does not generate translations. The separate [translation pilot](../benchmark/luna-low-2026-12-25/report.md)
uses two documents from the 392-item core corpus.

[Current report](../benchmark/external-v1.1/report.md) · [Failure analysis](external-failures.md) ·
[Detailed results](../benchmark/external-v1.1/summary.json) · [Source manifest](../configs/external-v1.json)

## Sources and reference quality

The counts below describe the files in the manifest. Language tags identify
the source and target columns. The audit does not establish regional origin or
independent expert verification of every translation.

| Domain and direction | Selection | Evidence and limitations |
|---|---|---|
| Poetry, Chinese to English | [PoetMT](https://aclanthology.org/2025.emnlp-main.1678/) [complete poems](https://github.com/andongBlue/PoetMT) from the Tang, Song and Yuan periods | The authors supply expert translations. Of 790 records, 15 Tang and 3 Yuan records lack Chinese text. The remaining 772 include 67 English references with Chinese annotation markers. Check translation rights separately from the project's MIT license. |
| Verse, Chinese to English | [CCPM](https://github.com/THUNLP-AIPoet/CCPM) validation set, 2,720 questions | Select only the correct classical verse. Keep the modern Chinese gloss out of the prompt. There is no English reference. |
| Classics, Chinese to English | [Bilingual editions](https://github.com/Lyrapower/earth-online-guide) of the Tao Te Ching, Zhuangzi and The Art of War, with 81, 33 and 13 chapters respectively | The project credits James Legge (1891) for the first two and Lionel Giles (1910) for the third. It labels the text collection CC0. Join paragraphs within each chapter independently for each language. Paragraph alignment is unknown. |
| Internet slang, Chinese to English | [Meme Translation Bench](https://huggingface.co/datasets/IndexTeam/Meme-Translation-Bench), 3,638 examples of 703 terms and 857 senses | [The authors](https://github.com/bilibili/Index-Translate/blob/main/benchmarks/meme/README.md) describe model assistance and expert review. The graded alternatives cover a particular sense of the term only. CC BY-NC 4.0. |
| AI terminology, English to Chinese | [AITD](https://github.com/jiqizhixin/Artificial-Intelligence-Terminology-Database), all 2,442 terms | Expert contributors compiled the glossary. Preserve abbreviations and multiple accepted translations. Use these references for term checks. CC BY-NC-SA 4.0. |
| Medical research, English to Chinese | [ParaMed](https://github.com/boxiangliu/ParaMed), 2,102 sentence pairs from the NEJM open-access test split | The bilingual journal articles underwent automatic sentence alignment. Keep upstream tokenization and require equal line counts. The split lacks article IDs. Check the journal's terms before reuse. |
| Research abstracts, Chinese to English | [CSL](https://aclanthology.org/2022.coling-1.344/) [title generation test split](https://github.com/ydli-ai/CSL), 1,000 abstracts | Use only the Chinese abstract for long-text checks. The Chinese titles supply no English reference. |
| Everyday dialogue, English to Chinese | [XDailyDialog](https://aclanthology.org/2023.acl-long.684/) [human test split](https://github.com/liuzeming01/XDailyDialog), 7,716 turns in 996 conversations | Check turn counts, topics, dialogue acts and emotion sequences in both languages. Remove padding around turn delimiters. CC BY-NC-SA 4.0. |
| Screen dialogue, English to Chinese | [CPCC's BMELD](https://github.com/XL2248/CPCC), 2,601 turns in 274 dialogues | Retain speakers, episode IDs, English lines and human Chinese translations. Scripted dialogue is a distinct domain. Check rights for the underlying scripts. Two [source anomalies](external-failures.md) remain unresolved. |
| Game dialogue, English to Chinese | [The Battle for Wesnoth](https://github.com/wesnoth/wesnoth) [Simplified Chinese localization](https://gettext.wesnoth.org/?lang=zh_CN&version=master&view=langs) | Use 5,319 translated singular `[message]` entries from did, ei, httt, low, nr and utbs. Exclude fuzzy, obsolete, untranslated and other ineligible records. The filter excludes 2,742 records. Preserve variables and markup. The project uses GPL-2.0-or-later. |

The repository contains aggregate results, code and a manifest. Keep raw files
and local records private. Review upstream conditions before commercial use,
redistribution or sending text to a third party. The suite's license covers
neither third-party texts nor their translations.

## Reproduce the audit

Use Python 3.11 or later with the [sibling repositories](../README.md#reproduce-the-checks).
Audit 1.1 used Python 3.13, cliff-python commit
`9f77111a067b9f1714c3e35376aa2d4cf14ab84f` and the [CLIFF specification](https://github.com/cliff-format/cliff/commit/d82afc0115f055e1d41d604a07f3889d87fa448d).
Run these commands in the repository root.

~~~sh
python -m pip install -e ".[external]"
python -m benchmark accept external fetch
python -m benchmark accept external run --jobs 4
python -m benchmark accept external verify --jobs 4
~~~

1. `fetch` obtains 20 data files totaling 21,280,659 bytes and the o200k_base
   token table. The default caches are `.clarion-cache/external-v1` and
   `.clarion-cache/tokenizers`. Each read checks the file length and SHA-256.
   A bad cached file stops the audit. If a GitHub download fails, the fetcher
   can request the same bytes by pinned blob ID.
2. `run` and `verify` work offline. They write to `results/external-v1.1-run`
   and `results/external-v1.1-verify` respectively. For another run, pass a new,
   unused path to `--out`. Set `--cache` for a different corpus directory and
   `TIKTOKEN_CACHE_DIR` for a different tokenizer directory.
3. `verify` recomputes the report, summary and hashes of all four local files.
   Reproducing known failures can pass verification. Add `--require-clean` to
   fail on any loss. The two outstanding failures produce exit code 1.
   Missing files, version drift and checksum mismatches block replay with code 2.
4. `python tools/check.py` exercises the import rules on synthetic examples and
   checks public totals without downloading the corpus. Run `verify` separately
   for the complete external audit.

The local `rows.jsonl` records source keys, text, references, annotations and
packet membership. `audit.jsonl` contains per-packet checks, prompt hashes and
token counts. `review.jsonl` lists items for review. `overlap.jsonl` links
verse extracts to complete poems.

## Sampling and checks

Each poem, chapter, abstract or conversation occupies its own packet.
Group slang by term and game messages by their first source file. Split these
groups into batches of up to 20. Batch terminology, verse and medical records
in source order in groups of up to 20. Keep conversations intact, including
repeated turns. Such batches do not constitute independent works.

Only duplicate detection uses Unicode NFKC normalization, case folding and
collapsed whitespace. There are 27,883 distinct normalized sources, including
80 with multiple translations. None matches a complete normalized entry from
the core corpus. After removing non-Han characters, 144 extracts of at least
six characters appear in 94 complete poems. This check cannot rule out
paraphrases, character variants or exposure during model training.

Both prompt conditions use identical untranslated resources. The context
condition adds selected metadata such as domain, author, speaker or text type.
Keep definitions, answers and references separate. The slang audit omits video
descriptions and does not reproduce the source benchmark's semantic scoring.

- Require strict parsing without wrapper removal or repairs. Compare identifiers,
  order and text exactly. Bilingual inputs must have empty targets.
- Reopen each successful input, append ` [v2]` to the last value, write it
  again and check every value. Failed inputs remain in the total. A skipped
  edit does not count as a success.
- For the 2,721 packets with paired references, independently populate targets
  and check the delivery contract, translations and order. Check CLIFF with
  native context for semantic equality and stable serialization.
- Audit 1.1 adds an independent Fluent runtime check and a libxml2 check for
  Android. Other platform compilers may enforce additional rules.

## GPT-5.6 Luna Low

For each budget scenario, sort the packets within each domain by the SHA-256
of `"external/1/" + packet_id` and take the first 1, 5 or 20. The full scenario
includes every packet. Each packet contributes ten formats and two context
conditions per repeat, including failed packets.

Count prompts with o200k_base. Add the median input overhead from the 39 pilot
attempts without transport errors. Use their median output as a rough scenario.
In audit 1.1 the 54,420 tasks with paired references would require 31,775,578
tokens just to render their existing translations. This excludes reasoning and
tasks without whole-text references. Length, caching and concurrency affect usage.

## Before a translation study

The collector cannot send this corpus to a model. Before a separate study,
review permissions, alignment and reference quality. Freeze sampling, the
minimum meaningful effect, statistical power and call limits. Retain failures
in overall delivery rates and report conditional quality separately.

Group excerpts with their works, slang with related senses, chat by conversation,
scripts by episode and games by campaign. Treat medical sentences descriptively
without article IDs. Reserve independently licensed, unseen texts for confirmation.

Report chrF++ by domain for suitable parallel texts. Check terms against accepted
aliases, review slang in context and ask bilingual reviewers to assess poetic
meaning, fluency and style. Disclose disagreements and uncertainty. Avoid
cross-domain rankings when coverage differs by language direction.
