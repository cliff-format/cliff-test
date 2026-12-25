"""Offline controls. The release gate never downloads third-party text."""

from __future__ import annotations

import hashlib
import re

import pytest

from clarion.acceptance import external_report as report
from clarion.acceptance.external import edit_issue, input_issue, measure, resource
from clarion.acceptance.external_data import DOMAINS, LOCK, Row, check_bytes, conversation, packets
from clarion.acceptance.protocol import ARMS, digest, encode, prompt, read
from clarion.cli import main
from clarion.formats.registry import DEFAULT_FORMATS


def test_public_snapshot_has_fixed_sources_and_exact_denominators():
    lock = read(LOCK)
    data = read(report.PUBLISHED / "summary.json")
    assert data["version"] == lock["version"] == "external/1"
    assert len(lock["assets"]) == 20
    assert data["lock_sha256"] == digest(encode(lock))
    for item in lock["assets"].values():
        assert re.search(r"/[0-9a-f]{40}/", item["url"])
        assert re.fullmatch("[0-9a-f]{64}", item["sha256"])
    assert data["model_calls"] == 0
    assert data["estimate"]["pilot"] == report.calibration()
    assert data["domains"].keys() == DOMAINS.keys()
    t = data["totals"]
    for k in ("rows", "packets", "paired"):
        assert t[k] == sum(d[k] for d in data["domains"].values())
    assert (t["rows"], t["paired"], t["text_pairs"], t["sense_ids"]) == (28437, 21079, 18637, 857)
    assert t["packets"] == 4560 > t["complete_packets"]
    assert set(data["formats"]) == set(DEFAULT_FORMATS)
    for fmt, f in data["formats"].items():
        assert f["input"]["tested"] == t["packets"]
        assert f["edit"]["tested"] + f["input"]["failed"] == t["packets"]
        assert f["control"]["tested"] == t["controls"]
        for stage in report.STAGES:
            causes = [d["failures"].get(fmt, {}).get(stage, {}) for d in data["domains"].values()]
            assert sum(sum(v.values()) for v in causes) == f[stage]["failed"]
    budget = data["estimate"]["per_domain"]["all"]
    assert budget["calls"] == t["packets"] * len(DEFAULT_FORMATS) * len(ARMS)
    assert budget["prompt_tokens"] == sum(
        sum(f["prompt_tokens"].values()) for f in data["formats"].values()
    )
    assert report.markdown(data) == (report.PUBLISHED / "report.md").read_text(encoding="utf-8")


def test_asset_tampering_is_fatal_even_at_identical_size():
    spec = {"bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
    check_bytes("example", spec, b"abc")
    with pytest.raises(ValueError, match="unverified"):
        check_bytes("example", spec, b"abd")


def test_dialogue_requires_bilingual_turns_and_the_same_annotations():
    en = "Hello __eou__Bye __eou__\t3\t1 1\t2 2"
    zh = "甲__eou__乙__eou__\t3\t1 1\t2 2"
    turns = list(conversation("x", en, zh))
    assert [(r.source, r.target) for r in turns] == [("Hello", "甲"), ("Bye", "乙")]
    for bad in (zh.replace("甲__eou__", ""), zh.replace("2 2", "2 0"), zh.replace("3", "1")):
        with pytest.raises(ValueError):
            list(conversation("x", en, bad))


def test_group_boundaries_and_batch_limits_are_distinct():
    rows = [
        Row(d, str(i), "a", "b", key)
        for d, key, n in (
            ("chat", "1", 23),
            ("game", "a", 21),
            ("game", "b", 3),
            ("classics", "book", 2),
        )
        for i in range(n)
    ]
    assert [len(group) for group in packets(rows)] == [23, 20, 1, 3, 1, 1]


def test_scoring_sidecars_are_unavailable_to_prompts():
    for row in (
        Row("memes", "1", "示例", annotation={"definition": "DO_NOT_SHOW"}),
        Row("poetry", "2", "古诗", "DO_NOT_SHOW", context="作者"),
    ):
        f = resource("case", [row])
        assert not f.references()
        for fmt in DEFAULT_FORMATS:
            bare, context = [prompt(f, fmt, arm) for arm in ARMS]
            assert bare[1] == context[1]
            assert "DO_NOT_SHOW" not in bare[0] + context[0]
    with pytest.raises(ValueError, match="missing answer"):
        resource("x", [Row("verse", "1", "诗")], answers=True)


def test_source_only_has_no_positive_control_or_proxy_reference():
    result = measure(("local", [Row("abstracts", "1", "抽样")]))
    assert set(result["cells"]) == set(DEFAULT_FORMATS)
    for c in result["cells"].values():
        assert c["input"] is c["edit"] is None
        assert "control" not in c and "reference_tokens" not in c
    budget = report.budget([result], {"overhead_median": 10, "output_median": 15})
    assert budget["calls"] == 20 and budget["paired_calls"] == 0
    assert budget["projected_cli_input"] == budget["prompt_tokens"] + 200


def test_input_loss_is_recorded_and_cannot_count_as_a_passed_edit():
    result = measure(("local", [Row("screen", "1", "oops}", "例子")]))
    cell = result["cells"]["cliff"]
    assert cell["input"] == cell["control"] == result["native_cliff"] == "invalid-icu"
    assert "edit" not in cell
    stats = report.outcomes([cell])
    assert stats["edit"]["tested"] == 0 and stats["failed_packets"] == 1
    assert report.budget([result], report.calibration())["calls"] == 20


def test_real_file_edit_must_preserve_neighbors_and_order():
    f = resource("case", [Row("chat", "1", "One", "一"), Row("chat", "2", "Two", "二")])
    for fmt in DEFAULT_FORMATS:
        _, file = prompt(f, fmt, "bare")
        assert edit_issue(f, fmt, file) is None
        assert input_issue(f, fmt, file, edited=True)
        assert input_issue(f, fmt, file.replace("One", "X"))


def test_normalization_is_only_for_duplicate_diagnostics():
    rows = [Row("terms", "1", "Ａ ", "甲"), Row("terms", "2", "a", "乙")]
    q = report.quality(rows, {"a"})
    assert q["unique_sources"] == q["multiple_renderings"] == 1
    assert q["review"] == {"source_edge_space": 1, "matches_core": 2}
    assert rows[0].source == "Ａ "
    assert "poetry_note_marker" in report.flags(Row("poetry", "1", "示例", "test注释"), set())


def test_embedded_verses_are_not_independent_of_whole_poems():
    rows = [
        Row("poetry", "poem", "云外，远山秋色晚。"),
        Row("verse", "long", "云外远山，秋色晚"),
        Row("verse", "short", "云外"),
        Row("verse", "other", "云外远山秋色早"),
    ]
    assert report.verse_overlap(rows) == [("long", "poem")]


def test_can_reproduce_failures_without_passing_the_clean_gate(monkeypatch):
    calls = []
    monkeypatch.setattr(report, "execute", lambda *args: ([], {}, []))
    monkeypatch.setattr(
        report, "summarize", lambda *args: {"totals": {"packets": 2, "complete_packets": 1}}
    )
    monkeypatch.setattr(report, "publish_local", lambda *args, verify: calls.append(verify))
    args = ["accept", "external", "verify"]
    assert main(args) == 0
    assert main([*args, "--require-clean"]) == 1
    assert calls == [True, True]


def test_replay_rejects_edited_public_results(tmp_path):
    original = read(report.PUBLISHED / "summary.json")
    tampered = {**original, "model_calls": 1}
    with pytest.raises(ValueError, match="replay mismatch"):
        report.publish_local(tmp_path, tampered, verify=True)


def test_budget_sampling_is_stable_even_when_failures_change():
    results = [{"domain": d, "id": f"{d}-{i}"} for d in DOMAINS for i in range(6)]
    chosen = report.sample(results, 5)
    assert len(chosen) == 50
    assert report.sample(list(reversed(results)), 5) == chosen
    with pytest.raises(ValueError):
        report.sample(results, 7)
