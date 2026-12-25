"""The compressed CLIFF specification: it must be the specification, and only it.

`benchmark/prompts/cliff_rules.py` assembles the prompt's `spec` style out of the
specification repository rather than out of prose somebody maintains. Three things
can go wrong with that, and each has a test here:

1. **Drift.** The key tables, the vocabularies and the grammar are read from the
   specification, so they cannot drift *from the document* - but they can drift
   from the implementation that validates the answers. Compared against
   ``cliff_format`` directly.
2. **Silent loss.** A compression pass that drops a normative section looks exactly
   like a compression pass that dropped a rationale section. Every section that
   states a rule must be represented or explicitly excluded with a reason.
3. **Growth.** The whole point is the token cost, so the ceiling is asserted: a
   change that doubles the digest fails here rather than in a paid run.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from benchmark.metrics.tokens import get_tokenizer
from benchmark.paths import SPEC_FILE
from benchmark.prompts import cliff_rules

#: The block is 2 925 tokens today, and the ceiling is a budget rather than a
#: description: it is the point at which this style stops being the cheap one. It is
#: deliberately loose - 16 % of slack - because it guards against a *doubling*, and
#: the numbers that are published are pinned exactly elsewhere: the part-by-part
#: decomposition by `tests/test_prompt_cost_tool.py` (which recomputes the table in
#: `docs/clarion-prompt-design.md`) and the whole block by
#: `test_the_digest_stays_under_its_token_ceiling`'s sibling below. A loose ceiling
#: is how the published decomposition drifted from 2 834 to 2 925 unnoticed, so no
#: published figure may rely on this constant.
TOKEN_CEILING = 3_400

#: The kinds a `SECTION_COVERAGE` reason may open with. A closed vocabulary, so a
#: section cannot be filed under a kind that does not exist - which is what let §13
#: be labelled a "table" while the block renders it as prose.
COVERAGE_KINDS = ("abnf", "table", "vocab", "prose", "example", "informative", "excluded")

RULE_WORDS = re.compile(r"\b(MUST|SHOULD|MAY|REQUIRED)\b")


def test_the_key_tables_are_the_parsers_key_sets() -> None:
    """A key the prompt omits is a key the model has to guess; an extra one is worse."""
    from cliff_format.parser import ENTRY_KEYS, HEADER_KEYS

    header = {key for key, _, _, _ in cliff_rules._table_rows("7")}
    entry = {key for key, _, _, _ in cliff_rules._table_rows("8")}
    assert header == set(HEADER_KEYS), (
        f"prompt header table {sorted(header)} vs parser {sorted(HEADER_KEYS)}"
    )
    assert entry == set(ENTRY_KEYS), (
        f"prompt entry table {sorted(entry)} vs parser {sorted(ENTRY_KEYS)}"
    )


def test_the_group_keys_are_stated_and_status_is_not_one_of_them() -> None:
    """The recorded run's failure: `status` written into a group section."""
    from cliff_format.parser import GROUP_KEYS

    rendered = cliff_rules.field_tables()
    for key in GROUP_KEYS:
        assert key in rendered, f"group key '{key}' is not stated"
    assert "status" not in GROUP_KEYS
    # `status` appears in the entry table, so its scope is stated by position; the
    # group line must not offer it.
    group_line = next(
        line for line in rendered.splitlines() if line.startswith("  context  type")
    )
    assert "status" not in group_line


def test_the_inherited_fields_are_the_ones_section_9_lists() -> None:
    """`type` only was extracted at first, because the flag was found by substring.

    Section 9 says context, type, emotion and max-width inherit; nothing else does.
    """
    inherited = {key for key, _, _, flag in cliff_rules._table_rows("8") if flag == "inherited"}
    assert inherited == {"context", "type", "emotion", "max-width"}
    rendered = cliff_rules.field_tables()
    assert "No other entry field is inherited." in rendered


def test_the_required_fields_match_the_implementation() -> None:
    required = {
        key for key, _, flag, _ in cliff_rules._table_rows("7") if flag == "required"
    }
    assert required == {"namespace", "clan", "source-language", "target-language"}
    entry_required = {
        key for key, _, flag, _ in cliff_rules._table_rows("8") if flag == "required"
    }
    assert entry_required == {"source", "status", "type"}
    # `target` is conditional, and the condition is in the semantic constraints.
    text = cliff_rules.build_normative_rules()
    assert "target is optional and required only for status translated" in text


@pytest.mark.parametrize("label", ["type", "emotion", "status", "variant"])
def test_the_vocabularies_are_the_implementations(label: str) -> None:
    from cliff_format.vocabulary import EMOTION_TAGS, STATUS_TAGS, TYPE_TAGS

    expected = {
        "type": set(TYPE_TAGS),
        "emotion": set(EMOTION_TAGS),
        "status": set(STATUS_TAGS),
        "variant": {"standard", "glossary"},
    }[label]
    text = cliff_rules.build_normative_rules()
    missing = sorted(value for value in expected if value not in text)
    assert missing == [], f"{label}: the digest omits {missing}"


def test_every_normative_section_is_represented_or_excluded_with_a_reason() -> None:
    """The compression pass cannot drop a rule silently.

    Sections that only motivate are marked informative; a section that states a
    rule has to say where the rule went. If the specification grows a section, this
    fails until somebody decides what happens to it.
    """
    text = SPEC_FILE.read_text(encoding="utf-8")
    sections: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines():
        heading = re.match(r"^## (\d+)\.", line)
        appendix = re.match(r"^## Appendix ([A-Z])\.", line)
        if heading:
            current = heading.group(1)
            sections[current] = []
        elif appendix:
            current = appendix.group(1)
            sections[current] = []
        elif current:
            sections[current].append(line)

    normative = {
        key for key, body in sections.items() if any(RULE_WORDS.search(line) for line in body)
    }
    uncovered = sorted(normative - set(cliff_rules.SECTION_COVERAGE))
    assert uncovered == [], (
        f"specification section(s) {uncovered} state rules and are not accounted for in "
        "SECTION_COVERAGE; decide whether the digest carries them or why it does not"
    )
    for key, reason in cliff_rules.SECTION_COVERAGE.items():
        assert reason.strip(), f"section {key} has no stated reason"
        kind = reason.split(" - ", 1)[0].strip()
        assert kind in COVERAGE_KINDS, (
            f"section {key} is filed as {kind!r}, which is not one of {COVERAGE_KINDS}; the "
            "kind is how a reader knows whether a rule is carried, extracted or dropped, so "
            "an unrecognised one reads as a decision when it is a typo"
        )


def test_every_hand_written_part_of_the_block_is_declared() -> None:
    """The module names the paragraphs it writes itself, and they are really there.

    `cliff_rules` used to claim that nothing in the block was written by hand. That
    was false - the marker rule, the intro, the group note, the framing line, the
    escape paragraph and the glossary section are all prose - and a false claim of
    extraction is the kind that stops a reader from reviewing the paragraphs that
    need it. The declaration is now the thing under test: each named part must be in
    the block, and the docstring must list the same names.
    """
    block = cliff_rules.build_normative_rules()
    docstring = cliff_rules.__doc__ or ""
    for name, carries in cliff_rules.WRITTEN_HERE.items():
        assert carries.strip(), f"{name} does not say which rule it carries"
        readable = name.replace("-", " ")
        assert readable in docstring, (
            f"{name} is declared in WRITTEN_HERE but the module docstring does not name it, "
            "so a reader of the claim cannot find the paragraph it is about"
        )
    parts = {
        "intro": cliff_rules.INTRO,
        "marker": cliff_rules.MARKER_RULE,
        "framing": cliff_rules.VOCAB_FRAMING,
        "group-note": cliff_rules.group_note(),
        "escaping": cliff_rules.ESCAPE_PARAGRAPH,
        "glossary": cliff_rules.GLOSSARY_SECTION,
    }
    assert set(parts) == set(cliff_rules.WRITTEN_HERE), (
        "WRITTEN_HERE and the block's own parts disagree: "
        f"{sorted(set(parts) ^ set(cliff_rules.WRITTEN_HERE))}"
    )
    for name, text in parts.items():
        assert text in block, f"the declared part {name} is not in the block"


def test_the_block_is_assembled_from_its_parts() -> None:
    """The decomposition is exact, so the published per-part table means something."""
    parts = cliff_rules.block_parts()
    assert "\n\n".join(text for _, text in parts) == cliff_rules.build_normative_rules()
    assert [label for label, _ in parts[:2]] == ["title", "marker-rule"]
    assert parts[-1][0] == "marker-rule-again", (
        "the marker rule is injected first and last on purpose (primacy and recency); a "
        "renamed or removed second injection must fail here"
    )
    assert parts[1][1] == parts[-1][1] == cliff_rules.MARKER_RULE


def test_a_represented_normative_section_really_is_in_the_digest() -> None:
    """The other half: "represented" must mean the text is there."""
    digest = cliff_rules.build_normative_rules()
    # The sections marked as coming from the grammar or the constraints are carried
    # wholesale by those two blocks, so checking the blocks is checking them.
    assert "CLIFF" in digest and "name-char" in digest
    assert "Every key appears at most once per scope" in digest  # section 6.1
    assert "balanced braces" in digest  # section 14
    assert "List-typed fields" in digest and "always written" in digest  # section 6
    assert "resource limits" in digest  # section 19
    assert "variant: glossary" in digest  # section 13
    assert "the specification's own quick example" in digest  # section 3


def test_the_escape_rule_is_stated_as_prose_and_not_only_as_a_production() -> None:
    """The rule the two long-line failures violated, and it was implicit.

    Two answers failed on a missing backslash in a very long value. The `spec` style
    stated the escape set only inside the grammar (`double-escape = "\\" ( DQUOTE /
    "\\" / "n" / "r" / "t" )`), which a model has to notice and apply; hongloumeng
    escaped two of three inner ASCII quotes and sanguo escaped none of two. The
    paragraph is the fix, and it has to name the trap as well: those values mix CJK
    curly quotes (which take no backslash) with ASCII ones (which do).
    """
    digest = " ".join(cliff_rules.build_normative_rules().split())
    assert "ESCAPING" in digest
    # The rule is named as a convention the model already has, not spelled out as a
    # list to memorise: that rewording took the three escape failures of the previous
    # cell to zero. Both halves are checked because either alone is not enough - the
    # name gives the prior, the copy sentence stops the model from "tidying up" the
    # backslashes that are already in the file it was given.
    assert "C-style string literal" in digest
    assert "backslashes exactly as written" in digest
    assert "curly quotes" in digest and "no backslash" in digest
    # The escape set is the grammar's, not a wider one a helpful edit might invent.
    for escape in ("\\n", "\\r", "\\t", "\\\\"):
        assert escape in digest


def test_the_two_document_boundary_is_stated_where_the_glossary_is() -> None:
    """The trigger alone produced a Markdown banner and destroyed ten answers.

    Cell A of the glossary ablation (see docs/clarion-prompt-design.md) sent the
    deliverable statement with no shape and no boundary: eleven answers emitted a
    glossary, ten of them introduced by a line like
    `===== OPTIONAL DELIVERABLE: CLIFF GLOSSARY =====`, which the parser reads as an
    invalid field name and which fails the whole answer. A second document is
    recognised by its own version line, so the statement has to say so.
    """
    digest = " ".join(cliff_rules.build_normative_rules().split())
    assert "recognised by its own version line" in digest
    assert "begins with its own CLIFF 1.1 line placed immediately" in digest
    # The shape, so the model does not have to invent the header.
    assert "-terms" in digest and "[terms]" in digest
    assert "13.2.1" in digest and "13.2.2" in digest
    # Stated affirmatively: a sentence that lists what must not be written is a
    # sentence that describes a banner, and a banner is what destroyed ten answers.
    # Scoped to this paragraph: the specification's own constraints carry factual
    # negations ("lists do not merge") that are not fences on how to write.
    boundary = " ".join(digest[digest.find("Two documents are then one answer"):].split())
    for prohibition in ("no heading", "no separator", "do not", "nothing else"):
        assert prohibition not in boundary.lower(), (
            f"the boundary is stated as a prohibition ('{prohibition}'); the failure "
            "mode it is meant to prevent is a separator line, and naming it suggests it"
        )


def test_the_single_line_marker_rule_is_injected_repeatedly_and_in_prime_position() -> None:
    """`grammar_only()` strips the ABNF comments, so the rule is stated in prose.

    The ABNF's own comment on `entry-line` is removed with the rest, and the prompt
    had never made the rule. One statement did not hold either: stray closing tags
    survived every prompt variant measured (2-5 of 48 answers each time). So the rule
    is injected three times, in the two positions that carry weight - first in the
    format block and last before the file - and the statement itself is now free of
    every markup cue the prompt had been leaking: the specification's phrase "no
    closing tag exists", an XLIFF attribution for the status tags, and the literal
    `</terms>` that the C.5 note used as its example, which put the exact string in
    the prompt that the model then emitted. This test pins all three: the repetition,
    the ordering, and the absence of the cues.
    """
    from benchmark.metrics.tokens import get_tokenizer
    from benchmark.prompts import templates
    from benchmark.prompts.assembly import build_translation_prompt

    digest = " ".join(cliff_rules.build_normative_rules().split())
    marker = "SECTIONS AND ENTRIES ARE SINGLE LINES"
    assert marker in digest
    assert cliff_rules.build_normative_rules().count(marker) == 2, (
        "the rule must appear at the top and at the end of the specification block"
    )
    assert cliff_rules.build_normative_rules().index(marker) < 200
    for cue in ("no closing tag exists", "closing tag", "XLIFF", "HTML", "markup", "stray"):
        assert cue.lower() not in digest.lower(), (
            f"the prompt carries a markup cue ('{cue}'); the model then writes the "
            "shape the cue names, and the literal example is the worst of them"
        )

    tokenizer = get_tokenizer("o200k_base")
    bundle = build_translation_prompt(
        document_text="CLIFF 1.1\n",
        format_id="cliff",
        tokenizer=tokenizer,
        source_language="en-US",
        target_language="zh-CN",
        arm="bare",
        prompt_style="spec",
    )
    assert bundle.user.index(templates.DOCUMENT_HEADER) > bundle.user.index(
        templates.CLIFF_ANSWER_REMINDER
    ), "the reminder must be the last thing read before the file"
    # The other nine formats need their closing tags; the reminder must not reach them.
    other = build_translation_prompt(
        document_text="<resources/>\n",
        format_id="android",
        tokenizer=tokenizer,
        source_language="en-US",
        target_language="zh-CN",
        arm="bare",
    )
    assert templates.CLIFF_ANSWER_REMINDER not in other.user


def test_the_digest_stays_under_its_token_ceiling() -> None:
    tokenizer = get_tokenizer("o200k_base")
    cost = cliff_rules.normative_rule_tokens(tokenizer)
    assert cost < TOKEN_CEILING, (
        f"the compressed specification is {cost} tokens (ceiling {TOKEN_CEILING}); the "
        "full text is 16 803 and the whole point is the difference"
    )


def test_the_specification_itself_is_not_in_the_digest() -> None:
    """The digest is a compression, not an inclusion: rationale must be gone.

    The ratio is a floor rather than a target. It is about 5.7x now (16 803 tokens of
    specification against a 2 925-token block), and it was lower when the block was
    smaller and the specification shorter. Five is the assertion because it is the
    point below which this stops being a compression at all.
    """
    digest = cliff_rules.build_normative_rules()
    full = SPEC_FILE.read_text(encoding="utf-8")
    assert len(digest) * 5 < len(full), "the digest is not compressed"
    for rationale in (
        "Goals and objectives",
        "Design rationale",
        "Comparison with",
    ):
        assert rationale not in digest, f"rationale survived the compression: {rationale}"


def test_the_extraction_reads_the_specification_not_a_copy() -> None:
    """Guard: a hard-coded table would pass every test above and still go stale."""
    source = (Path(cliff_rules.__file__)).read_text(encoding="utf-8")
    assert "namespace" not in source.replace("``", ""), (
        "the module names keys itself; the tables must be read from the specification"
    )
    assert "read_text(SPEC_FILE)" in source


def test_the_spec_style_carries_the_digest_and_never_the_full_text() -> None:
    """The assembly, not just the module: the full text is 5x the digest.

    The `spec` style exists because the digest is enough; appending the full
    specification as well would cost 16 838 tokens for a second copy of the rules
    the block already states, and the prompt would silently become the most
    expensive of the three.
    """
    from benchmark.metrics.tokens import get_tokenizer
    from benchmark.prompts.assembly import build_translation_prompt

    tokenizer = get_tokenizer("o200k_base")
    bundle = build_translation_prompt(
        document_text="CLIFF 1.1\n",
        format_id="cliff",
        tokenizer=tokenizer,
        source_language="en-US",
        target_language="zh-CN",
        arm="bare",
        prompt_style="spec",
    )
    ids = {component.id for component in bundle.budget.components}
    assert "spec.reference" not in ids, "the full specification text reached a spec prompt"
    assert "spec.digest" in ids, "the compressed specification is not in the prompt"
    assert "CLIFF 1.1 - THE SPECIFICATION, COMPRESSED TO ITS RULES" in bundle.system
    assert "--- GRAMMAR ---" in bundle.system
    assert "HEADER FIELDS" in bundle.system and "ENTRY FIELDS" in bundle.system
    assert "variant: glossary" in bundle.system
    assert bundle.total_tokens < 4_600, (
        f"the spec-style prompt is {bundle.total_tokens} tokens; the point of the style "
        "is that the specification costs a few thousand, not twenty"
    )


def test_the_three_styles_are_ordered_by_what_they_carry() -> None:
    """digest > spec > examples, and the two cheap ones differ in kind."""
    from benchmark.metrics.tokens import get_tokenizer
    from benchmark.prompts.assembly import build_translation_prompt

    tokenizer = get_tokenizer("o200k_base")

    def cost(style: str) -> int:
        return build_translation_prompt(
            document_text="CLIFF 1.1\n",
            format_id="cliff",
            tokenizer=tokenizer,
            source_language="en-US",
            target_language="zh-CN",
            arm="bare",
            prompt_style=style,
        ).total_tokens

    digest, spec, examples = cost("digest"), cost("spec"), cost("examples")
    assert digest > spec > examples, f"digest {digest}, spec {spec}, examples {examples}"
