"""Replay the tracked archive and isolate changes in the current CLIFF reader."""

from __future__ import annotations

import json
from pathlib import Path

from tests._tool_loader import load_module

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "compare_readings.py"
RECORDED = ROOT / "benchmark" / "clarion-2026-09-21" / "raw"
CURRENT = {
    "bare": {"strict": 87.5, "tolerant": 91.7, "repairs": 2},
    "context": {"strict": 85.4, "tolerant": 89.6, "repairs": 12},
}


def _load_tool():
    return load_module(TOOL, "compare_readings")


def _records(run: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in (run / "records.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_the_tool_exists_and_parses() -> None:
    """Guard the guard: a typo in the path would make every check below skip."""
    assert TOOL.is_file(), TOOL


def test_archive_and_current_parser_disagree_on_exactly_one_answer() -> None:
    from benchmark.formats.validity import check_validity

    changes = []
    for row in _records(RECORDED):
        if row.get("kind") != "translation" or row["format"] != "cliff":
            continue
        path = RECORDED / row["answer_file"]
        current = check_validity(path.read_text(encoding="utf-8"), "cliff", tolerant=True)
        before = row["structure"]["valid"], row["repairs"]
        if before != (current.ok, current.repairs):
            changes.append(path.name)
            assert before == (True, 1)
            assert not current.ok and current.repairs == 0
            assert any("target-language" in d.message for d in current.errors)
    assert changes == ["godot-l10n__cliff__context__1.answer.txt"]


def test_current_readings_of_archived_answers() -> None:
    """Recompute the table from the stored answers and compare with the document."""
    from benchmark.formats.validity import check_validity

    run = RECORDED
    answers = [
        row
        for row in _records(run)
        if row.get("kind") == "translation" and row["format"] == "cliff"
    ]
    assert answers, "the recorded run has no CLIFF translation rows"

    for arm, expected in CURRENT.items():
        cells = [row for row in answers if row.get("arm") == arm]
        strict_ok = tolerant_ok = repairs = reread = 0
        for row in cells:
            path = run / str(row["answer_file"])
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8")
            reread += 1
            strict_ok += 1 if check_validity(text, "cliff", tolerant=False).ok else 0
            tolerant = check_validity(text, "cliff", tolerant=True)
            tolerant_ok += 1 if tolerant.ok else 0
            repairs += tolerant.repairs
        assert reread == 48, f"{arm}: expected 48 stored answers, re-read {reread}"
        assert round(100.0 * strict_ok / reread, 1) == expected["strict"], arm
        assert round(100.0 * tolerant_ok / reread, 1) == expected["tolerant"], arm
        assert repairs == expected["repairs"], arm
        # The tolerant reading may only ever salvage: every strictly valid answer is
        # tolerantly valid too, and the repairs are the difference.
        assert tolerant_ok >= strict_ok, arm


def test_the_tool_reports_the_same_numbers_as_the_test(capsys) -> None:
    """And the tool itself prints them, so the citation is the tool's own output."""
    module = _load_tool()
    assert module.main([str(RECORDED)]) == 0
    out = capsys.readouterr().out
    assert "strict   valid: 42/48 = 87.5%" in out, out
    assert "tolerant valid: 44/48 = 91.7%" in out, out
    assert "repairs made  : 2 (0.04 per answer)" in out, out
    assert "strict   valid: 41/48 = 85.4%" in out, out
    assert "tolerant valid: 43/48 = 89.6%" in out, out
    assert "repairs made  : 12 (0.25 per answer)" in out, out
    # Every repair is a shape repair. A run whose repairs included invented content
    # would be a different claim about what the tolerant reading does, and the kinds
    # are printed per arm precisely so this can be read rather than assumed.
    assert "C.2.5 identifier containing a reserved character" in out, out
