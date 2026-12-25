"""Verify that prompt material is derived from the active specification."""

import pytest

from benchmark.metrics.tokens import TiktokenTokenizer
from benchmark.paths import ABNF_FILE, SPEC_FILE
from benchmark.prompts import build_grammar_plus, build_translation_prompt


def test_grammar_and_vocabularies_are_current():
    prompt = build_grammar_plus()
    assert ABNF_FILE.read_text(encoding="utf8").strip() in prompt
    assert "CLIFF 1.2" in prompt
    assert "initial, translated, reviewed, final" in prompt


@pytest.mark.parametrize("style", ["digest", "spec", "examples"])
@pytest.mark.parametrize("location", ["user", "system", "split"])
def test_only_requested_prompt_components_are_included(style, location):
    prompt = build_translation_prompt(
        document_text="CLIFF 1.2\n",
        format_id="cliff",
        tokenizer=TiktokenTokenizer("o200k_base"),
        source_language="en-US",
        target_language="zh-CN",
        prompt_style=style,
        spec_location=location,
        spec_reference=True,
    )
    full = SPEC_FILE.read_text(encoding="utf8")
    assert (full in prompt.user) == (style == "digest")
    assert ("<greeting>" in prompt.user) == (
        style == "examples" or "<greeting>" in full and style == "digest"
    )
    assert "CLIFF 1.2" in prompt.system
    assert prompt.budget.tokens_of("spec.digest") > 0
