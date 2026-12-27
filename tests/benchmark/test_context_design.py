"""Context protocol invariants that do not require downloaded sources."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from dataclasses import replace

import pytest

from benchmark.acceptance import transport
from benchmark.cli import main
from benchmark.context import dataset
from benchmark.context.dataset import EN, LANGUAGES, Case, inventory, manifest, settings, slices
from benchmark.context.inputs import _validate, prompt
from benchmark.context.schedule import Task, describe, schedule


@pytest.fixture
def label():
    return Case(
        "U1b",
        "Add",
        "Mix two colors.",
        "label",
        "ui",
        "ui",
        ("Add",),
        0,
        {"de-DE": "hidden reference"},
        ("video/mix.cpp",),
    )


@pytest.mark.parametrize(
    ("profile", "count", "tokens"),
    [
        ("add", 252, 33444),
        ("balanced", 756, 104796),
        ("focused", 1050, 143226),
        ("relay", 7290, 140553),
    ],
)
def test_offline_plans_are_bound_to_the_protocol(profile, count, tokens, monkeypatch, capsys):
    monkeypatch.setattr(transport, "login", lambda: pytest.fail("unexpected login"))
    assert main(["context", "plan", "--profile", profile]) == 0
    expected = describe(profile)
    if profile == "focused":
        expected.update(
            scoring="context-score/2",
            dataset="focused-ui/1",
            native=["G0", "E0", "P0"],
            main_positions=756,
            review_stages=["bare", "scene"],
        )
    assert expected == json.loads(capsys.readouterr().out)
    assert expected["direct_prompt_tokens"] == tokens
    assert expected["translations"] == sum(expected["per_wave"]) == count


def test_seven_arm_balance_and_targeted_repetitions():
    blocks = defaultdict(list)
    for task in schedule("focused"):
        blocks[task.cases[0], task.first, task.repeat].append(task.layout)
    conditions = settings()["conditions"]
    assert len(blocks) == 150
    assert all(set(seq) == set(conditions) for seq in blocks.values())
    for slot in zip(*blocks.values(), strict=True):
        assert sorted(Counter(slot).values()) == [21] * 4 + [22] * 3
    sizes = Counter((cid, lang) for cid, lang, _ in blocks)
    for (cid, lang), n in sizes.items():
        assert n == (24 if cid.startswith("U1") and lang == "de-DE" else 3)


def test_relay_shares_a_single_parent_and_no_context_input():
    tasks = schedule("relay")
    seen = {}
    direct = Counter()
    for job in tasks:
        assert job.key not in seen
        if job.parent is None:
            direct[job.arm] += 1
            assert job.src == EN and job.stage == "d1"
        else:
            parent = seen[job.parent]
            assert job.src == parent.tgt
            assert (parent.cases, parent.condition, parent.first) == (
                job.cases,
                job.condition,
                job.first,
            )
            if job.stage in ("x2", "r2"):
                assert parent.stage == "d1"
            if job.stage in ("x4", "r2", "r4", "r6"):
                assert job.tgt == EN
            if job.stage in ("r3", "r5"):
                assert job.tgt == job.first
        if len(job.cases) == 2:
            assert job.arm == "B"
        seen[job.key] = job
    assert direct == dict(B=216, N=297, S=297)
    assert sum(len(j.cases) for j in tasks) == 8019


def test_frozen_data_inventory_and_drift(tmp_path, monkeypatch):
    assert len(inventory(False)) == 68 and len(inventory(True)) == 6
    cases = manifest("cases")
    assert len(cases) == 33 and len({v["source_sha256"] for v in cases.values()}) == 24
    assert all(set(v["translations"]) == set(LANGUAGES) for v in cases.values())
    assert {v["genre"] for v in cases.values()} == {
        "ui",
        "game",
        "literature",
        "comment",
        "guideline",
    }
    (tmp_path / "cases.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(dataset, "DATA", tmp_path)
    with pytest.raises(ValueError, match="manifest changed"):
        manifest("cases")


def test_existing_corrupt_sources_are_never_refetched(tmp_path, monkeypatch):
    name = next(iter(inventory(True)))
    (tmp_path / name).write_bytes(b"bad")
    monkeypatch.setattr(dataset, "download", lambda _: pytest.fail("unexpected download"))
    with pytest.raises(ValueError, match="unverified"):
        dataset.verify_assets(tmp_path, True, fetch=True)
    assert (tmp_path / name).read_bytes() == b"bad"


def test_word_slices_preserve_spacing_and_reject_out_of_range():
    assert slices("A  word\nagain.", [1, 2]) == ("A  ", "word\n", "again.")
    with pytest.raises(ValueError):
        slices("Example", [1])


def test_only_the_scope_line_moves_and_po_annotations_survive(label):
    config = settings()
    base = Task("test", ("U1b",), "cliff", "N", EN, "de-DE", "de-DE", layout="G0")

    def make(name):
        task = replace(base, layout=name, fmt="po" if name == "P0" else "cliff")
        return prompt(config, task, label, label.source)

    variants = {key: make(key) for key in config["conditions"]}
    assert len(set(variants.values())) == 7
    line = 'context: "Mix two colors."\n'
    assert "[g]\n" + line in variants["G0"] and "<u>\n" + line in variants["E0"]
    for suffix in ("0", "M", "R"):
        assert variants["G" + suffix].replace(line, "") == variants["E" + suffix].replace(line, "")
    assert "#. Mix two colors." in variants["P0"] and "#: video/mix.cpp" in variants["P0"]
    assert all(s.count(label.scene) == 1 and "hidden reference" not in s for s in variants.values())
    stripped = variants["P0"].split("\n", 1)[1].replace("#. Mix two colors.\n", "")
    with pytest.raises(ValueError):
        _validate(
            stripped,
            replace(base, fmt="po", layout="P0"),
            {"context": label.scene},
            label.locations,
        )


@pytest.mark.parametrize("fmt", ["cliff", "po", "json-cliff"])
def test_relay_replaces_source_but_never_reinserts_original(label, fmt):
    config = settings()
    for arm in ("B", "N", "S"):
        job = Task("test", ("U1b",), fmt, arm, "de-DE", "zh-CN", "de-DE", stage="x2", parent="d1")
        text = prompt(config, job, label, 'Parent "reply"')
        assert label.source not in text and "Parent" in text
        assert text.count(label.scene) == int(arm != "B")
        assert ("video/mix.cpp" not in text) and ("hidden reference" not in text)
        if arm == "S":
            assert json.loads(text.splitlines()[1]) == {"context": label.scene}
