"""Compare the two pinned offline audits. Never replace primary input with controls."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from dataclasses import replace
from pathlib import Path

from benchmark.acceptance.external import measure, resource
from benchmark.acceptance.external_data import CACHE, Row, load, packets
from benchmark.acceptance.external_report import PUBLISHED, STAGES
from benchmark.acceptance.protocol import read
from benchmark.formats.registry import DEFAULT_FORMATS
from benchmark.formats.render import render
from benchmark.paths import ensure_cliff_format
from tools.cliff_validator import Document

ORIGINAL = PUBLISHED.parent / "external-v1"
# BMELD source ID, physical CSV line, exact token for the in-memory sensitivity check.
PROBES = {"167-13": (1638, 1556, "}"), "243-3": (2412, 2262, r"H3CF1F3&\blur3}")}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def verified(directory: Path, published: Path) -> list[dict]:
    summary = read(published / "summary.json")
    require(read(directory / "summary.json") == summary, "report drift")
    for name, expected in summary["local_sha256"].items():
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        require(actual == expected, f"local file drift: {name}")
    with (directory / "audit.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def failures(record: dict) -> dict[str, list[str]]:
    return {
        fmt: [s for s in STAGES if cell.get(s)]
        for fmt, cell in record["cells"].items()
        if any(cell.get(s) for s in STAGES)
    }


def classify(fmt: str, group: list[Row]) -> str:
    reasons = set()
    for r in group:
        if fmt == "fluent":
            for text in (r.source, r.target or ""):
                if "\n" in text:
                    reasons.add("multiline")
                if text != text.strip():
                    reasons.add("edge-space")
        elif fmt == "android":
            if "--" in r.source:
                reasons.add("double-hyphen")
            if r.source.endswith("-"):
                reasons.add("trailing-hyphen")
        elif fmt == "cliff" and "}" in r.source and "{" not in r.source:
            reasons.add("unmatched-close")
    require(len(reasons) == 1, f"ambiguous or missing cause: {fmt}/{group[0].key}")
    return next(iter(reasons))


def probe(name: str, group: list[Row], cache: Path) -> dict:
    """Verify provenance and run an isolated counterfactual across all ten formats."""
    ensure_cliff_format()
    import cliff_format as cf

    (index,) = [i for i, r in enumerate(group) if r.key in PROBES]
    row = group[index]
    serial, csv_line, span = PROBES[row.key]
    source_file = cache / "CPCC-BMELD_data_test_sent_emo.csv"
    raw = source_file.read_bytes().splitlines()[csv_line - 1]
    original = next(csv.reader([raw.decode("gb18030")]))
    require(int(original[0]) == serial and original[1] == row.source, "BMELD source mismatch")
    require(row.source.count(span) == 1 and span.encode("ascii") in raw, "unexpected source bytes")
    lines = {}
    for stage, arm, paired in (
        ("input", "bare", False),
        ("control", "bare", True),
        ("context", "context", True),
    ):
        f = resource(name, group, answers=paired)
        text = render(f.document, "cliff", arm=arm, blank=not paired)
        parsed = cf.parse(text)
        require(parsed.groups[0].entries[index].source == row.source, "CLIFF source drift")
        require(cf.serialize(parsed) == text, "noncanonical CLIFF")
        tool = Document(None)
        tool.load(text)
        tool.validate()
        lib = [(i.line, i.category) for i in cf.validate(text)]
        reference = [(i.line, i.cls) for i in tool.issues]
        require(len(lib) == 1 and lib == reference and lib[0][1] == "icu", "validator disagreement")
        line = lib[0][0]
        require(text.splitlines()[line - 1].strip().startswith("source:"), "incorrect location")
        lines[stage] = line
    candidate = group.copy()
    candidate[index] = replace(row, source=row.source.replace(span, "", 1))
    result = measure((name, candidate))
    require(not failures(result) and not result["native_cliff"], "unexpected diagnostic failure")
    duplicate = any(
        r.source == candidate[index].source and r.target == row.target
        for i, r in enumerate(group)
        if i != index
    )
    return {
        "packet": name,
        "key": row.key,
        "serial": serial,
        "csv_line": csv_line,
        "raw_line_sha256": hashlib.sha256(raw).hexdigest(),
        "brace_byte_offset": raw.index(b"}"),
        "field_lines": lines,
        "hypothesis_span": span,
        "probe_formats": len(result["cells"]),
        "probe_failures": 0,
        "duplicates_pair_after_probe": duplicate,
    }


def compare(before: Path, after: Path, cache: Path) -> tuple[str, dict]:
    old = verified(before, ORIGINAL)
    new = verified(after, PUBLISHED)
    rows, _ = load(cache)
    for filename in ("rows.jsonl", "review.jsonl", "overlap.jsonl"):
        require((before / filename).read_bytes() == (after / filename).read_bytes(), filename)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["packet", "format", "cause", "old_input", "old_control", "new_failures"])
    counts: Counter = Counter()
    sets: Counter = Counter()
    probes = []
    fixed = 0
    for i, (first, second, group) in enumerate(zip(old, new, packets(rows), strict=True), 1):
        name = f"{group[0].domain}-{i:05}"
        for item in (first, second):
            require(item["id"] == name and item["entries"] == len(group), "packet drift")
            require(set(item["cells"]) == set(DEFAULT_FORMATS), "missing format")
        a, b = failures(first), failures(second)
        for fmt in DEFAULT_FORMATS:
            if fmt not in {"fluent", "android"}:
                require(first["cells"][fmt] == second["cells"][fmt], f"unexpected drift: {name}")
        require(first["native_cliff"] == second["native_cliff"], "native CLIFF changed")
        require(set(b) <= set(a), "new failed format")
        if not a:
            continue
        sets["+".join(sorted(a))] += 1
        fixed += int(not b and not second["native_cliff"])
        for fmt in sorted(a):
            cause = classify(fmt, group)
            counts[fmt + "/" + cause] += 1
            c = first["cells"][fmt]
            writer.writerow(
                [name, fmt, cause, c["input"], c.get("control"), "+".join(b.get(fmt, []))]
            )
            if fmt == "cliff":
                probes.append(probe(name, group, cache))
    require(len(probes) == 2 and sum(sets.values()) == 706, "incomplete failure review")
    return stream.getvalue(), {
        "before": sum(sets.values()),
        "resolved": fixed,
        "combinations": dict(sets),
        "by_format": dict(counts),
        "diagnostic_only": probes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--out", type=Path, help="write new files instead of verifying")
    args = parser.parse_args()
    ledger, report = compare(args.before, args.after, args.cache)
    files = {
        "failures.csv": ledger,
        "diagnosis.json": json.dumps(report, indent=2, sort_keys=True) + "\n",
    }
    for name, text in files.items():
        if args.out:
            with (args.out / name).open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(text)
        else:
            require(
                (PUBLISHED / name).read_text(encoding="utf-8") == text, f"diagnosis drift: {name}"
            )
    print(f"{report['resolved']}/{report['before']} previously failed packets resolved.")


if __name__ == "__main__":
    main()
