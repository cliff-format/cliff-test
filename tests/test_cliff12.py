"""Check the SDK against versioned, implementation-independent R3 expectations."""

import base64
import json
import os
import subprocess
from pathlib import Path

import pytest

from benchmark.paths import ensure_cliff_format

ensure_cliff_format()
import cliff_format as sdk  # noqa: E402

ROOT = Path(__file__).parent / "conformance" / "1.2"


def fixture(name):
    return json.loads((ROOT / f"{name}.json").read_bytes())


def errors(text):
    return [i for i in sdk.validate(text) if i.category not in sdk.ADVISORY_CATEGORIES]


@pytest.mark.parametrize("case", fixture("cases"), ids=lambda c: c["id"])
def test_document(case):
    text = case["document"]
    issues = errors(text)
    assert bool(issues) == (case["expected"] != "accept"), issues
    if case["expected"] == "reject":
        return
    doc = sdk.parse(text)
    actual = {f"[{g.path}]<{e.id}>": doc.resolve(g, e) for g, e in doc.entries()}
    assert actual == case.get("resolved", case.get("resolvedBeforeMessageCheck"))
    if issues:
        assert any(i.category == case["error"] for i in issues)
        with pytest.raises(sdk.CliffError):
            sdk.serialize(doc)
        return
    output = sdk.serialize(doc)
    assert output.encode() == case["canonical"].encode()
    assert sdk.serialize(sdk.parse(output)) == output


@pytest.mark.parametrize("case", fixture("identity"), ids=lambda c: c["id"])
def test_identity(case):
    text = case["document"]
    assert sdk.inspect_identity(text, complete=case["completeInput"]) == case["expected"]
    if case["completeInput"]:
        expected = case["expected"]["batches"][0]
        for tolerant in (False, True):
            issues = sdk.validate(text, tolerant=tolerant)
            assert [i.conflict for i in issues if i.conflict] == expected


@pytest.mark.parametrize("case", fixture("acceptance")["backend"], ids=lambda c: c["id"])
def test_message(case):
    text = (
        "CLIFF 1.2\nnamespace: app\nclan: ui\nsource-language: en\ntarget-language: fr\n"
        f"format: {case['format']}\n[g]\ntype: label\n<item>\n"
        f"source: {json.dumps(case['decoded'], ensure_ascii=False)}\nstatus: initial"
    )
    assert bool(errors(text)) == (case["static"] == "invalid")


def test_format_matrix():
    matrix = fixture("inheritance")
    for indices, effective, origin, operation in matrix["rows"]:
        parts = [
            "CLIFF 1.2\nnamespace: app\nclan: ui\nsource-language: en\ntarget-language: fr",
            "[ui]\ntype: label",
            "[ui.shop.dialog]",
            "<ask>\nsource: 'Hi'\nstatus: initial",
        ]
        for i, digit in enumerate(indices):
            if form := matrix["forms"][int(digit)]:
                parts[i] += "\nformat" + form
        doc = sdk.parse("\n".join(parts))
        assert doc.resolve(*doc.entries()[0])["format"] == effective, indices
        scopes = (doc.header, *doc.groups, doc.entries()[0][1])
        actual = ("default", "default")
        for level, scope in zip(matrix["levels"], scopes, strict=True):
            if "format" in scope.operations:
                actual = (level, scope.operations["format"])
        assert actual == (origin, operation), indices


def test_distinct_short_ids_survive_benchmark_readback():
    from benchmark.formats.parse import entry_index, extract_targets

    doc = sdk.parse(next(c for c in fixture("cases") if c["id"] == "T116")["document"])
    assert len(entry_index(doc)) == len(extract_targets(doc)) == len(doc.entries())


@pytest.mark.parametrize(
    "declaration", ['type: "label"', "emotion: calm", '"context": "A"', "emotion::\n[calm,]"]
)
def test_protected_declaration_in_tolerant_mode(declaration):
    text = (
        "CLIFF 1.2\nnamespace: a\nclan: b\nsource-language: en\ntarget-language: fr\n"
        f"[ui]\n{declaration}\n<ok>\ntype: label\nsource: 'Hi'\nstatus: initial"
    )
    with pytest.raises(sdk.CliffParseError):
        sdk.parse_tolerant(text)


def test_chunked_and_cancelled_reads():
    from codecs import getincrementaldecoder

    case = next(
        c for c in fixture("identity") if c["completeInput"] and c["expected"]["batches"][0]
    )
    data = case["document"].encode()
    decoder = getincrementaldecoder("utf8")()
    text = ""
    for start in range(0, len(data), 7):
        text += decoder.decode(data[start : start + 7])
        assert sdk.inspect_identity(text, complete=False)["batches"] == []
    text += decoder.decode(b"", final=True)
    assert sdk.inspect_identity(text) == case["expected"]


@pytest.mark.skipif(
    not os.getenv("ICU4J_JAR"), reason="set ICU4J_JAR for the external ICU 78.1 probe"
)
def test_reference_mf1_backend():
    cases = [c for c in fixture("acceptance")["backend"] if c["format"] == "mf1"]
    encoded = "".join(base64.b64encode(c["decoded"].encode()).decode() + "\n" for c in cases)
    probe = Path(__file__).parents[1] / "tools" / "MessageProbe.java"
    run = subprocess.run(
        ["java", "--class-path", os.environ["ICU4J_JAR"], str(probe)],
        input=encoded,
        text=True,
        capture_output=True,
        check=True,
        timeout=30,
    )
    assert run.stdout.splitlines() == [
        c["observedAdapter"] if c["static"] == "invalid" else "valid " + c["delivery_en_US"]
        for c in cases
    ]
