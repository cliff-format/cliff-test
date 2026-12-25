"""Regression tests for the 1.2 corpus."""

from __future__ import annotations

import csv

import pytest

from benchmark.acceptance.external_report import CURRENT
from benchmark.acceptance.offline import PUBLISHED as OFFLINE
from benchmark.acceptance.protocol import digest, documents, encode, read
from benchmark.formats.registry import DEFAULT_FORMATS
from benchmark.formats.render import render
from benchmark.metrics.tokens import TiktokenTokenizer
from benchmark.prompts.assembly import PROMPT_STYLES, build_translation_prompt


def test_native_corpus_keeps_references_and_rule_bindings():
    current = documents()
    patterns = 0
    for f in current.values():
        assert f.document.spec_version == "1.2"
        assert all(rule.entry in f.gold for rule in f.rules())
        for g, e in f.document.entries():
            assert f.document.canonical_id(g, e) in f.gold
            patterns += f.document.resolve(g, e)["format"] == "mf1"
    assert patterns == 20


@pytest.mark.parametrize("style", PROMPT_STYLES)
def test_modern_prompt_uses_matching_rules_and_glossary(style):
    doc = documents()["ui-console"].document
    prompt = build_translation_prompt(
        document_text="# CLIFF 1.1 baseline\n" + render(doc, "cliff", arm="bare"),
        format_id="cliff",
        tokenizer=TiktokenTokenizer("o200k_base"),
        source_language="en-US",
        target_language="zh-CN",
        allow_glossary_output=True,
        prompt_style=style,
        spec_reference=False,
    )
    assert "CLIFF 1.2" in prompt.system
    assert "mf1" in prompt.system
    assert "CLIFF 1.1" not in prompt.system
    assert prompt.user.count("CLIFF 1.1") == 1
    assert "CLIFF 1.2\nnamespace: <same namespace>" in prompt.user


def test_published_coverage():
    audit = read(CURRENT / "summary.json")
    assert audit["totals"]["complete_packets"] == 4560
    data = read(OFFLINE / "summary.json")
    assert data["external_sha256"] == digest(encode(audit))
    assert data["external"] == audit["formats"]
    assert not data["sdk"]["differences"]
    assert sum(data["sdk"]["documents"].values()) == 7313
    assert sum(data["sdk"]["entries"].values()) == 50300
    with (OFFLINE / "core.csv").open(encoding="utf8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 160
    for fmt in DEFAULT_FORMATS:
        assert data["external"][fmt]["failed_packets"] == 0
        assert data["core"][fmt]["native_tokens"] == sum(
            int(r["context_tokens"]) for r in rows if r["format"] == fmt
        )
