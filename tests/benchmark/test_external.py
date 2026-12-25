"""Offline controls. The release gate never downloads third-party text."""

from __future__ import annotations

import csv
import hashlib
import re
from collections import Counter
from pathlib import Path

import pytest

from benchmark.acceptance import external_report as report
from benchmark.acceptance.external import (
    edit_issue,
    independent_issue,
    input_issue,
    measure,
    resource,
)
from benchmark.acceptance.external_data import (
    DOMAINS,
    LOCK,
    Row,
    check_bytes,
    conversation,
    packets,
)
from benchmark.acceptance.protocol import ARMS, digest, encode, prompt, read
from benchmark.cli import main
from benchmark.formats.registry import DEFAULT_FORMATS
from tools.diagnose_external import ORIGINAL, classify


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


@pytest.mark.parametrize("directory", [ORIGINAL, report.PUBLISHED])
def test_public_audits_use_english_and_describe_the_measured_revision(directory):
    summary = read(directory / "summary.json")
    text = report.markdown(summary)
    assert text == (directory / "report.md").read_text(encoding="utf-8")
    assert "## GPT-5.6 Luna Low" in text
    assert not any(word in text.lower() for word in ("chatgpt", "codex", "login", "subscription"))
    assert not re.search(r"[\u3400-\u9fff]", text)
    assert ("libxml2" in text) == (directory == report.PUBLISHED)


def test_asset_tampering_is_fatal_even_at_identical_size():
    spec = {"bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
    check_bytes("example", spec, b"abc")
    with pytest.raises(ValueError, match="unverified"):
        check_bytes("example", spec, b"abd")


@pytest.mark.parametrize("table", ["cl100k_base", "o200k_base"])
def test_offline_tables_reject_missing_and_corrupt_data_without_fetching(
    monkeypatch, tmp_path, table
):
    from benchmark.acceptance import cache

    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(cache, "TiktokenTokenizer", lambda _: pytest.fail("unexpected download"))
    with pytest.raises(ValueError, match=table):
        cache.token_tables(table)
    path = tmp_path / cache.TABLES[table][0]
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match=table):
        cache.token_tables(table)
    assert path.read_bytes() == b"corrupt"


def test_external_outputs_cannot_target_the_package():
    from benchmark.acceptance.external import execute
    from benchmark.acceptance.external_data import assets

    with pytest.raises(ValueError, match="read-only"):
        execute(Path("unused"), report.PUBLISHED, jobs=1)
    with pytest.raises(ValueError, match="read-only"):
        assets(report.PUBLISHED.parent / "acceptance", fetch=True)


def test_failure_ledger_accounts_for_each_packet_and_retains_the_negative_controls():
    first = read(ORIGINAL / "summary.json")
    after = read(report.PUBLISHED / "summary.json")
    for name in ("rows.jsonl", "review.jsonl", "overlap.jsonl"):
        assert first["local_sha256"][name] == after["local_sha256"][name]
    evidence = read(report.PUBLISHED / "diagnosis.json")
    with (report.PUBLISHED / "failures.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == len({(r["packet"], r["format"]) for r in rows}) == 720
    assert len({r["packet"] for r in rows}) == evidence["before"] == 706
    assert Counter(r["format"] + "/" + r["cause"] for r in rows) == evidence["by_format"]
    remaining = {r["packet"] for r in rows if r["new_failures"]}
    assert remaining == {"screen-04126", "screen-04202"}
    assert after["totals"]["complete_packets"] == first["totals"]["complete_packets"] + 704
    assert after["native_cliff_failures"] == {"invalid-icu": 2}
    assert after["formats"]["cliff"] == first["formats"]["cliff"]
    assert {p["packet"] for p in evidence["diagnostic_only"]} == remaining
    for fmt in ("android", "fluent"):
        stats = after["formats"][fmt]
        assert stats["failed_packets"] == 0
        assert stats["edit"]["tested"] == stats["input"]["tested"] == 4560
        assert stats["control"]["tested"] == 2721


def test_repaired_converters_preserve_comments_text_and_edits():
    src = "  left--right\n  # data = example\n  字\t\nline-"
    ref = ' } literal \\u000a\n"quote" '
    rows = [Row("game", "a", src, ref)]
    result = measure(("sample", rows))
    for fmt in ("android", "fluent"):
        assert all(result["cells"][fmt][s] is None for s in report.STAGES)
    assert result["cells"]["cliff"]["control"] == "invalid-icu"
    assert classify("fluent", [Row("game", "a", "a\nb")]) == "multiline"
    assert classify("android", [Row("game", "a", "a-")]) == "trailing-hyphen"
    with pytest.raises(ValueError):
        classify("android", [Row("game", "a", "safe")])


def test_independent_readers_reject_wrong_values_and_junk():
    assert independent_issue("fluent", "x = }\n", [("x", "}")])
    assert independent_issue("fluent", "x = { missing }\n", [("x", "missing")])
    assert independent_issue("fluent", "x = a \n", [("x", "a ")])
    assert not independent_issue("fluent", 'x = {"a\\u0020"}\n', [("x", "a ")])
    assert independent_issue("android", "<resources><!--a--b--></resources>", [])
    assert independent_issue(
        "android", '<resources><string name="x">a</string></resources>', [("x", "b")]
    )


@pytest.mark.parametrize("fmt", ["android", "fluent"])
def test_changed_monolingual_source_comment_fails_even_if_the_value_matches(fmt):
    f = resource("x", [Row("game", "a", "Original", "译文")])
    _, text = prompt(f, fmt, "bare")
    assert input_issue(f, fmt, text.replace("Original", "Modified", 1)) == "source-comment-drift"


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
