"""Exercise the second review stage without credentials or downloaded catalogs."""

from __future__ import annotations

import csv
import json
from dataclasses import replace

import pytest

from benchmark.acceptance.protocol import digest, encode, read
from benchmark.cli import main
from benchmark.context import archive, dataset, focused, scene
from benchmark.context.analysis import comparison
from benchmark.context.dataset import Case
from benchmark.context.statistics import rank_ranges


def trial(key, cid="U1a", **fields):
    base = dict(
        task=key,
        case=cid,
        language="de-DE",
        condition="G0",
        error=None,
        raw="1",
        form="1",
        extra="0",
        quality="?",
        fit="?",
        kept="?",
        specific="?",
        basis="unresolved",
        usable="?",
        candidate="private",
    )
    return {**base, **fields}


def prepare(rows, texts):
    a = Case(
        "U1a",
        "Add",
        "Create an item.",
        "label",
        "ui",
        "ui",
        ("Add",),
        0,
        {"zh-CN": "shared-control", "de-DE": "private-ref"},
        ("app/file.cc",),
    )
    b = replace(a, id="U1b", scene="Combine two colors.")
    return scene.prepare(
        rows,
        {r["task"]: {"answer": t} for r, t in zip(rows, texts, strict=True)},
        {a.id: a, b.id: b},
    )


def answers(packet, verdict="fit"):
    return [
        {"id": alias, "verdict": packet.controls.get(k, verdict), "reason": "Local reading."}
        for alias, k in packet.ids.items()
    ]


def receipts(review, verdicts=("fit", "fit")):
    return {
        p.key: dict(error=None, prompt=p.prompt, answer=encode(answers(p, verdicts[i % 2])))
        for i, p in enumerate(review.packets)
    }


def test_deduplicate_on_the_scene_and_mask_both_passes():
    rows = [trial(str(i)) for i in range(14)]
    rows.extend([trial("duplicate", condition="P0"), trial("other", cid="U1b")])
    review = prepare(rows, [f"text{i}" for i in range(14)] + [" text0 ", "text0"])
    assert review.by_task["0"] == review.by_task["duplicate"] != review.by_task["other"]
    assert [len(p.items) for p in review.packets] == [16, 16, 3, 3]
    assert len({x["id"] for p in review.packets for x in p.items}) == 38
    for a, b in zip(review.packets[::2], review.packets[1::2], strict=True):
        assert list(a.ids.values()) == list(b.ids.values())[::-1]
        for p in (a, b):
            assert all(
                set(x) == {"id", "english", "language", "scene", "translation"} for x in p.items
            )
            assert all(s not in p.prompt for s in ("G0", "P0", "private", "U1a", "app/file.cc"))
            assert json.loads(p.prompt.splitlines()[-1]) == p.items
            assert len(p.controls) == 2
    resolved, decisions = scene.apply(review, receipts(review))
    assert len(decisions) == 15 and len(resolved) == 16
    assert all(r["quality"] == "1" for r in resolved)


@pytest.mark.parametrize(
    ("verdicts", "fields", "mark"),
    [
        (("fit", "fit"), {}, "1"),
        (("miss", "miss"), {}, "0"),
        (("fit", "miss"), {}, "?"),
        (("unsure", "unsure"), {}, "?"),
        (("fit", "fit"), {"raw": "?"}, "?"),
        (("fit", "fit"), {"raw": "0"}, "?"),
        (("fit", "fit"), {"form": "?"}, "?"),
        (("fit", "fit"), {"extra": "?"}, "?"),
        (("fit", "fit"), {"extra": "1"}, "?"),
    ],
)
def test_only_consensus_can_change_a_pending_grade(verdicts, fields, mark):
    fixed = [trial("ok", quality="1"), trial("failed", quality="0")]
    review = prepare([*fixed, trial("uncertain", **fields)], ["ok", "wrong", "open"])
    scored, votes = scene.apply(review, receipts(review, verdicts))
    assert len(votes) == 1
    assert scored[:2] == fixed and review.rows[-1]["quality"] == "?"
    assert scored[-1]["quality"] == scored[-1]["usable"] == mark
    assert all(scored[-1][k] == v for k, v in fields.items())


def test_empty_queue_has_no_calls_and_controls_cannot_override_votes():
    other = trial("fixed", quality="1")
    control = trial("a", language="zh-CN")
    review = prepare([other, control], ["done", "shared-control"])
    assert review.packets == []
    assert scene.apply(review, {}) == ([other, control], {})
    with pytest.raises(ValueError, match="unsafe|invalid"):
        prepare([trial("leak")], ["#. leaked source comment"])


def test_invalid_responses_and_failed_controls_block_reporting():
    review = prepare([trial("pending")], ["candidate"])
    packet = review.packets[0]
    valid = answers(packet)
    for invalid in (
        valid[:-1],
        [valid[0]] * len(valid),
        [{**valid[0], "verdict": "yes"}, *valid[1:]],
        [{**valid[0], "id": "unknown"}, *valid[1:]],
        [{**valid[0], "reason": " "}, *valid[1:]],
        [{**valid[0], "reason": "word " * 33}, *valid[1:]],
        [{**item, "verdict": "fit"} for item in valid],
        [{**valid[0], "format": "hidden"}, *valid[1:]],
    ):
        with pytest.raises(ValueError):
            scene.parse(packet, encode(invalid))
    bad = receipts(review)
    bad[packet.key]["prompt"] += "changed"
    with pytest.raises(ValueError, match="mismatched"):
        scene.apply(review, bad)
    del bad[packet.key]
    with pytest.raises(ValueError, match="missing"):
        scene.apply(review, bad)


def test_rank_assignments_share_uncertain_labels_only_within_the_scene():
    cols = ("G0", "E0", "P0")
    ratings = [trial("g"), trial("e", condition="E0"), trial("p", condition="P0", quality="0")]
    assert rank_ranges(ratings, cols) == {"G0": [1, 1], "E0": [1, 1], "P0": [1, 3]}
    ratings[1]["case"] = "U1b"
    assert rank_ranges(ratings, cols)["G0"] == [1, 2]


def test_default_profile_and_frozen_files(tmp_path, monkeypatch, capsys):
    assert main(["context", "plan"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["profile"] == "focused" and data["main_positions"] == 756
    assert data["translations"] == 1050 and data["scoring"] == "context-score/2"
    assert len(dataset.selections(True)) == 12
    config = tmp_path / "score.json"
    config.write_text("{}", encoding="utf8")
    monkeypatch.setattr(dataset, "SCORE_CONFIG", config)
    assert main(["context", "plan"]) == 2
    assert "configuration changed" in capsys.readouterr().out
    with pytest.raises(SystemExit) as blocked:
        main(["accept", "collect", "--calls", "40", "--run", str(tmp_path / "old")])
    assert blocked.value.code == 2


def test_missing_matched_costs_keep_quality_without_selecting_a_winner():
    arms = ("G0", "E0", "P0")
    rows = [
        trial(a, condition=a, first="de-DE", repeat=1, stage="d1", quality="1", credits=None)
        for a in arms
    ]
    rows[0].update(error="invalid-meter", quality="0")
    table = comparison(rows, arms, dataset.settings()["scoring"])
    published = focused._public_row(table)
    assert table["matched"] == 0 and published["quality"]["G0"] == (0, 0)
    assert published["recommended"] == [] and published["costs"] == {}
    summary = {"all": {"native": table}}
    data = list(csv.DictReader(focused._comparison_csv(summary, summary).splitlines()))
    assert len(data) == 6
    assert all(
        not r["credits_per_1000"] and not r["cost_rank"] and r["selected"] == "0" for r in data
    )


def test_archive_inventory_detects_missing_and_rewritten_receipts(tmp_path):
    root = tmp_path.resolve()
    path = root / "reading-1.json"
    record = {"answer": "initial"}
    proof = digest(encode(record))
    expected = digest(encode({path.name: proof}))
    path.write_text(encode({"record": record, "sha256": proof}), encoding="utf8")
    assert archive._receipts(root, [path], expected)[path]["record"] == record
    with pytest.raises(ValueError, match="inventory"):
        archive._receipts(root, [], expected)

    record["answer"] = "changed"
    path.write_text(encode({"record": record, "sha256": proof}), encoding="utf8")
    with pytest.raises(ValueError, match="changed receipt"):
        archive._receipts(root, [path], expected)
    path.write_text(encode({"record": record, "sha256": digest(encode(record))}), encoding="utf8")
    with pytest.raises(ValueError, match="inventory"):
        archive._receipts(root, [path], expected)


def test_published_tables_agree_with_the_official_slice():
    info = read(archive.PUBLIC / "aggregate.json")
    with (archive.PUBLIC / "comparison.csv").open(encoding="utf8", newline="") as f:
        table = list(csv.DictReader(f))
    official = [r for r in table if r["scope"] == "official"]
    assert len(table) == 120 and len(official) == 3
    assert {r["arm"] for r in official} == set(dataset.score_settings()["native"])
    assert info["score_sha256"] == dataset.SCORE_LOCK
    assert info["review"]["remaining"] == 6
    assert info["usage"]["translation"]["calls"] == info["positions"] + info["replacements"]
    assert info["usage"]["judge"]["calls"] == 8 and info["usage"]["scene"]["calls"] == 2
    for row in official:
        assert (row["sample"], row["pool"], row["stage"]) == ("all", "native", "scene")
        assert sum(int(row[k]) for k in ("passed", "failed", "pending")) == 108
        assert (row["selected"] == "1") == (row["arm"] in info["after"]["recommended"])
        assert float(row["credits_per_1000"]) == pytest.approx(info["after"]["costs"][row["arm"]])
        assert [float(row[k]) for k in ("low_pct", "high_pct")] == pytest.approx(
            info["after"]["quality"][row["arm"]]
        )
    assert info["before"]["recommended"] == []
    assert info["after"]["recommended"] == ["E0"]
    assert info["retained_english"]["all"]["defer"]["recommended"] == []
    assert info["retained_english"]["all"]["reject"]["recommended"] == ["P0"]
