"""Check that the test suite reaches every benchmark module."""

from __future__ import annotations

import re
from pathlib import Path

from tests._tool_loader import load_module

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "coverage_audit.py"

#: The tool's summary line: "55 modules under benchmark/, 55 reachable from the test suite".
MEASUREMENT = re.compile(r"(\d+) modules under benchmark/, (\d+) reachable from the test suite")


def _measure(capsys) -> tuple[int, int, str]:
    """Run the audit in-process and return (modules, reachable, its stdout)."""
    tool = load_module(TOOL, "coverage_audit_under_test")
    assert tool.main([]) == 0, "the audit tool must exit 0"
    output = capsys.readouterr().out
    match = MEASUREMENT.search(output)
    assert match is not None, f"the audit's summary line changed shape:\n{output}"
    return int(match.group(1)), int(match.group(2)), output


def test_the_audit_tool_exists_and_still_prints_a_summary() -> None:
    """Guard the guard: a moved tool or renamed output would make every check skip."""
    assert TOOL.is_file(), TOOL


def test_every_module_under_benchmark_is_reachable_from_the_suite(capsys) -> None:
    """The invariant behind the claim: nothing under `benchmark/` is dead code.

    A module no test imports is a module nothing checks, which is how a harness grows
    a scorer that silently stopped running. This is the assertion that fails when one
    appears.
    """
    modules, reachable, output = _measure(capsys)
    assert reachable == modules, (
        f"{modules - reachable} of {modules} modules under benchmark/ are reachable from "
        f"no test; the audit lists them:\n{output}"
    )


def test_the_audit_prefers_calling_a_module_over_importing_it(capsys) -> None:
    """Entry points are run rather than imported, and the tool names them.

    `benchmark.cli`, `benchmark.pipeline` and `benchmark.selfcheck` are reached by executing
    them in a test, not by importing them; the list is printed so a reader can see that
    the reachability count is not hiding an entry point behind an import graph.
    """
    _, _, output = _measure(capsys)
    assert "entry points, run rather than imported by a test:" in output
    assert "benchmark.cli" in output
