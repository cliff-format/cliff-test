"""Regression tests for anonymous review, uncertainty, costs and weighting."""

from __future__ import annotations

import itertools
from dataclasses import replace

import pytest

from benchmark.acceptance.protocol import encode
from benchmark.context.analysis import analyze
from benchmark.context.dataset import EN, Case, settings
from benchmark.context.report import separation, total
from benchmark.context.review import packets, parse, plain
from benchmark.context.schedule import Task
from benchmark.context.scoring import Evidence
from benchmark.context.statistics import choose, contrast, macro, paired, terms, usage


@pytest.fixture
def cases():
    a = Case(
        "U1a",
        "Add",
        "Insert a new object.",
        "label",
        "ui",
        "ui",
        ("Add",),
        0,
        {"de-DE": "Hinzufügen"},
    )
    b = replace(a, id="U1b", scene="Combine two color channels.", references={"de-DE": "Addieren"})
    return {x.id: x for x in (a, b)}


def test_only_four_fields_ever_reach_a_judge(cases):
    tasks = [Task(str(i), ("U1b",), "po", "N", EN, "de-DE", "de-DE") for i in range(18)]
    records = {task.key: dict(answer=str(i % 17), error=None) for i, task in enumerate(tasks)}
    plans, by_task = packets(tasks, records, cases, settings())
    assert by_task["0"] == by_task["17"] and len(set(by_task.values())) == 17
    assert [len(p.items) for p in plans] == [16, 16, 1, 1]
    assert len({x["id"] for p in plans for x in p.items}) == 34
    for a, b in zip(plans[::2], plans[1::2], strict=True):
        assert list(a.ids.values()) == list(reversed(b.ids.values()))
        for p in (a, b):
            assert all(set(x) == {"id", "english", "language", "translation"} for x in p.items)
            assert "U1b" not in p.prompt and "Addieren" not in p.prompt
            assert cases["U1b"].scene not in p.prompt


def test_reject_duplicate_or_incomplete_judgments(cases):
    task = Task("test", ("U1a",), "cliff", "N", EN, "de-DE", "de-DE")
    plans, _ = packets([task], {"test": {"answer": "Sample", "error": None}}, cases, settings())
    packet = plans[0]
    answer = dict(id=packet.items[0]["id"], kept="1", extra=0, form="ok", gloss="insert", note="")
    assert next(iter(parse(packet, encode([answer])).values()))["extra"] == "0"
    for invalid in (
        [],
        [answer, answer],
        [{**answer, "kept": "11"}],
        [{**answer, "extra": True}],
        [{**answer, "id": "unknown"}],
        [{**answer, "score": 2}],
    ):
        with pytest.raises(ValueError):
            parse(packet, encode(invalid))
    with pytest.raises(ValueError, match="duplicate"):
        parse(packet, '[{"id":"a","id":"a"}]')


@pytest.mark.parametrize(
    "text",
    ["#. scene", "\x60" * 3, "status: initial", "CLIFF 1.2", 'msgstr ""', "Insert a new object."],
)
def test_metadata_cannot_be_relayed(cases, text):
    assert not plain(text, cases)


def test_key_labels_are_plain_but_groups_and_arrays_are_not(cases):
    assert plain("[Home]", cases) and plain("[Del]", cases)
    assert not plain("[g]", cases) and not plain('["Home"]', cases)
    assert not plain("[Home]\ncontext: hidden", cases)


def test_known_sense_can_fix_only_the_focus(cases):
    evidence = Evidence(cases)
    good = dict(kept="1", extra="0", form="ok", note="")

    def grade(text, **overrides):
        mark = {**good, **overrides}
        return evidence.grade("U1b", "de-DE", text, (mark, mark))

    assert grade("Hinzufügen")["quality"] == "0"
    assert grade("Addieren", kept="0")["quality"] == "1"
    assert grade("Addieren", form="major")["quality"] == "0"
    assert grade("Addieren", extra="1")["quality"] == "0"
    assert grade("Additiv", kept="0")["quality"] == "?"
    assert grade("Unknown")["quality"] == "?"
    assert separation(evidence, "U1a", "de-DE") == "contrast"
    shared = {k: replace(v, references={"de-DE": "Same"}) for k, v in cases.items()}
    assert separation(Evidence(shared), "U1a", "de-DE") == "same"
    assert Evidence(shared).decide("U1a", "de-DE", "Same").specific == "?"


def test_extra_sense_does_not_rescue_a_dropped_clause(cases):
    case = replace(
        cases["U1b"],
        id="L2a",
        source="A B C",
        slices=("A ", "B ", "C"),
        focus=1,
        references={"de-DE": "local reference"},
    )
    record = dict(kept="001", extra="0", form="minor", note="")
    grade = Evidence({case.id: case}).grade(case.id, "de-DE", "local reference", (record, record))
    assert grade["quality"] == "011" and grade["usable"] == "0"


def test_unknowns_cancel_and_recovered_content_is_not_continuous():
    a, b = frozenset("a"), frozenset("b")
    assert paired([a, b], [b, a]) == (0, 0)
    assert paired([a | b], [a]) == (-1, 0)
    path = [dict(kept="0?", candidate="a"), dict(kept="1?", candidate="b")]
    assert terms(path, "kept") == (None, a | b)
    assert terms(path[1:], "kept") == (frozenset(), b)
    values = {"A": {("U1a", "de", 1): (a,)}, "B": {("U1a", "de", 1): (a,)}}
    assert contrast(values, ("A",), ("B",)) == {"U1": (0, 0)}


def test_bounds_match_all_assignments():
    letters = "abc"
    states = [frozenset(s) for n in range(4) for s in itertools.combinations(letters, n)]
    for combo in itertools.product([None, *states], repeat=4):
        left, right = combo[:2], combo[2:]
        actual = [
            sum(t is not None and t <= s for t in left)
            - sum(t is not None and t <= s for t in right)
            for s in states
        ]
        assert paired(left, right) == (min(actual), max(actual))


def test_weights_and_price_frontier():
    assert macro([("U1a", 0)] * 24 + [("U1b", 100), ("P1a", 100)]) == 75
    gap = {("a", "b"): (0.5, 1.7), ("b", "a"): (-1.7, -0.5)}
    policy = settings()["scoring"]
    result = choose({"a": 10, "b": 7}, gap, policy)
    assert result["by_tolerance"]["1"] == ["a"] and result["recommended"] == ["b"]
    assert choose({"a": 7, "b": 10}, gap, policy)["front"] == ["a"]
    unresolved = {("a", "b"): (-3, 4), ("b", "a"): (-4, 3)}
    assert choose({"a": 7, "b": 10}, unresolved, policy)["recommended"] == []


def test_bill_only_actual_input_and_output_once():
    fees = [5, 0.5, 30]
    r = dict(
        prompt_tokens=100,
        error=None,
        usage=dict(
            input_tokens=500, cached_input_tokens=200, output_tokens=42, reasoning_output_tokens=30
        ),
    )
    amount = usage(r, fees)
    assert amount["credits"] == (300 * 5 + 200 * 0.5 + 42 * 30) / 1e6
    costs = total([r, {**r, "error": "cli-error"}, dict(error="blocked-parent")], fees)
    assert costs["calls"] == 2 and costs["blocked"] == 1 and costs["errors"] == 1
    assert costs["measured_credits"] == 2 * amount["credits"]
    invalid = {**r, "usage": {"input_tokens": 10, "cached_input_tokens": 30, "output_tokens": 1}}
    assert total([invalid], fees)["unmetered"] == 1


def test_extra_repetitions_only_change_the_predefined_subgroup():
    config = settings()
    rows = []
    for cid, rep, arm in itertools.product(("U1a", "U1b"), range(1, 25), config["conditions"]):
        correct = "0" if arm == "G0" and rep > 3 else "1"
        rows.append(
            dict(
                stage="d1",
                case=cid,
                repeat=rep,
                first="de-DE",
                condition=arm,
                quality=correct,
                kept=correct,
                specific=correct,
                fit=correct,
                usable=correct,
                raw="1",
                candidate=correct,
                error=None,
                separation="contrast",
                credits=0.01,
                uncached_prompt_credits=0.02,
                prompt_tokens=10,
            )
        )
    result = analyze(rows, "focused", config)

    def effect(key):
        return result[key]["direct"]["paired"]["quality"]["placement"]["points"]

    assert effect("all") == effect("first/de-DE") == (0, 0)
    assert effect("add-de") == (87.5, 87.5)
