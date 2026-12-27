# Context study dataset

## Official UI sample

[focused.json](focused.json) defines `focused-ui/1`, the only dataset for the
translation quality and value ranking. Each English label occurs in two
documented scenes in the same project. Six pinned PO catalogs supply
evidence in Simplified Chinese (`zh-CN`), Japanese (`ja-JP`) and German
(`de-DE`).

| ID | Label | Project | Scene a | Scene b |
| --- | --- | --- | --- | --- |
| U1 | Add | Blender | Create an item | Add color channels |
| U2 | Start | Godot | Start profiling | Start position in a music clip |
| U3 | Screen | Blender | Blend mode | Workspace layout |
| U4 | Home | Blender | Home folder | Home key |
| U5 | Delete | Blender | Delete text | Delete key |
| U6 | Left | Godot | Movement direction | Side of the keyboard |

The six labels are the independent sampling units. The balanced sample
has 756 translations across seven conditions. Each of the three native
layouts contributes 108 trials to the ranking. An additional 294 German
*Add* translations support a separate diagnostic. The
[scoring configuration](../../configs/context-score-v2.json) pins both
the UI selection and the original input protocol.

## Supplementary relay sample

The relay study uses all 24 English sources and 33 scenes, including the
six UI labels. It reports each route independently of the UI ranking.

| Domain | English texts | Scenes | Sources |
| --- | ---: | ---: | --- |
| Software UI | 6 | 12 | [Blender](https://github.com/blender/blender) and [Godot editor translations](https://github.com/godotengine/godot-editor-l10n) |
| Game dialogue | 6 | 9 | [The Battle for Wesnoth](https://github.com/wesnoth/wesnoth) and [SuperTuxKart](https://github.com/supertuxkart/stk-code) |
| Academic writing | 6 | 6 | [STROBE](https://doi.org/10.1371/journal.pmed.0040296), [CONSORT](https://doi.org/10.1371/journal.pmed.1000251), and the [Leiden Manifesto](https://doi.org/10.1038/520429a) |
| Literature | 6 | 6 | [African Storybook sources](https://github.com/global-asp/asp-source) and [Global ASP translations](https://github.com/global-asp/global-asp) |

## Reconstruct a case

1. Read the [protocol configuration](../../configs/context-v1.json). It pins
   the three manifests by the SHA-256 digest of canonical JSON.
2. Use [sources.json](sources.json) to locate the 68 files. The loader checks
   the byte length and SHA-256 digest of each file before parsing it. A UI
   study uses only the six UI catalogs.
3. Look up the case in [cases.json](cases.json). The first character denotes
   the domain, the digit denotes the wave, and the suffix distinguishes scenes
   that share the same source. For example, `U1a` and `U1b` use the same UI
   label in an editing command and a color blending mode.
4. Check the extracted source against `source_sha256`. The zero-based word
   offsets in `split_before` start new semantic units. Concatenating all units
   must reproduce the source exactly. The zero-based `focus` selects the unit
   that depends on the scene.
5. Use [senses.json](senses.json) for local evidence. A paired source has
   patterns for both senses, incompatible readings, and compatible readings.
   Other sources have support and contradiction patterns. The separate
   antecedent checks link selected story references to their preceding pages.

Each English scene description is a study annotation. The translator sees
the description only when the condition supplies context. The project keys,
reference translations, sense patterns, and expected answers stay local.

## Source selection and limitations

**Software and games.** The loader looks up the original `msgctxt` and a
digest of `msgid` in each pinned catalog. It checks the line number and
translation digest and rejects duplicate, obsolete, fuzzy, plural, and empty
matches. An absent context is distinct from an empty string. The game cases
also identify a message or a scene file. Project translations are evidence
of usage. Individual contributions may include machine assistance.

**Academic writing.** Four items come from the 2007 STROBE and 2010 CONSORT
reporting guidelines. The other two come from a scholarly comment. The
manifest records XML paragraph and sentence numbers or PDF page and section
numbers, starting at 1. Translated editions can combine sentences or adapt
material, particularly in the German CONSORT edition. These entries record
page locations for review. They provide no exact target strings for automatic
matching.

**Literature.** Each excerpt comes from one numbered story page. The source
and translations use the same page boundary. Each entry lists the credited
author and translators. A qualified antecedent check applies only to the
specified sentence and language.

These examples target context-sensitive choices. Shared wording can be
natural in both scenes. The sample does not represent the distribution of
all UI strings, game conversations, academic articles, or literary genres.

## Storage and attribution

The repository contains selection metadata, study annotations, and scoring
rules. Source catalogs, publications, and model outputs stay in the local
cache or run directory. Review each upstream project's terms before sharing
its material or submitting text to a service. The project license covers the
harness. The upstream terms continue to apply to the selected texts.

The English PLOS articles and selected Global ASP pages carry CC BY
attribution in their source files. See each case's `credit` field and the
pinned files for author, translator, and edition information. Do not assume
that a translated publication has the same terms as the original.

See the [context study protocol](../../docs/context-study.md) for commands,
the conversion check, judging, and statistics.
