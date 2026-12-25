"""Reconstruct artifacts from the exact schedule and CLI answers, without model access."""

from __future__ import annotations

import json
from pathlib import Path

from .analysis import analyze
from .gate import comparison
from .protocol import digest, encode
from .scoring import score
from .transport import evidence


def _value(number) -> str:
    return f"{number:,}" if number is not None else "unknown"


def markdown(result: dict, setup: dict, rows: list[dict]) -> str:
    summary = result["overall"]
    manifest = setup["manifest"]
    protocol = manifest["protocol"]
    usage = summary["usage"]
    lines = [
        f"# CLARION 2 | {manifest['profile']} translation results",
        "",
        f"Requested {protocol['model']} at {protocol['effort']} effort through "
        f"{setup['cli']} with ChatGPT login. The CLI does not attest a backend snapshot.",
        "",
        f"**{summary['usable']}/{summary['attempts']} usable deliveries** across "
        f"{len({r['document'] for r in rows})} documents. "
        f"Attempts with transport errors — {summary['transport_errors']}. "
        f"Failed resource checks — {summary['delivery_errors']}. These counts can overlap.",
        "",
        f"Local o200k_base prompts total {summary['local_prompt_tokens']:,} tokens. "
        f"CLI input {_value(usage['input_tokens'])} includes "
        f"{_value(usage['cached_input_tokens'])} cached tokens. "
        f"Output {_value(usage['output_tokens'])} includes "
        f"{_value(usage['reasoning_output_tokens'])} reasoning tokens. "
        "Session overhead and cache usage prevent conversion to a subscription charge.",
        "",
        "## Scope",
        "",
        "Each cell averages document scores over all scheduled attempts. Failures score zero. "
        "File-only chrF++ ignores transport errors when a complete resource survives. "
        "The rule column counts satisfied checks over all declared checks. "
        "A dash indicates no checks. Prompt tokens are local. Input and output are CLI totals. "
        "Median wall time includes process startup and contention.",
        "",
        f"SacreBLEU chrF++ signature \x60{rows[0]['metric']}\x60. "
        "Only the primary reference is scored. Overlap and automated rules do not measure "
        "human preference.",
        "",
    ]
    if manifest["profile"] == "pilot":
        lines.extend(
            [
                "**Descriptive pilot only.** One English UI document and one Chinese literary "
                "document, one repeat, no independent human verification of either reference. "
                "Language and domain vary together. No confidence interval, test or winner.",
                "",
            ]
        )
    lines += [
        "| Document | Domain | Direction | Items | Flagged verified |",
        "|---|---|---|---:|---:|",
    ]
    for name in sorted({r["document"] for r in rows}):
        r = next(row for row in rows if row["document"] == name)
        lines.append(
            f"| {name} | {r['stratum']} | {r['direction']} | {r['entries']} | {r['verified']} |"
        )
    section = None
    for cell in result["cells"]:
        title = f"{cell['direction']} / {cell['arm']}"
        if section != title:
            section = title
            lines.extend(
                [
                    "",
                    f"## {section}",
                    "",
                    "| Format | Usable | chrF++ | File only | Rules | Prompt | Input "
                    "| Output | Median s |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
        rules = f"{cell['rules_passed']}/{cell['rules_total']}" if cell["rules_total"] else "—"
        u = cell["usage"]
        lines.append(
            f"| {cell['format']} | {cell['usable']}/{cell['attempts']} "
            f"| {cell['mean_chrf_pp']:.2f} | {cell['mean_file_chrf_pp']:.2f} "
            f"| {rules} | {cell['local_prompt_tokens']} | {_value(u['input_tokens'])} "
            f"| {_value(u['output_tokens'])} | {cell['median_ms'] / 1000:.2f} |"
        )
    lines.extend(["", "## Failed attempts", ""])
    for row in rows:
        if not row["usable"]:
            why = [row["transport_error"], *row["delivery_errors"]]
            lines.append(f"- \x60{row['key']}\x60 — {', '.join(filter(None, why))}")
    if all(r["usable"] for r in rows):
        lines.append("All attempts returned usable resources.")
    lines.extend(
        [
            "",
            "## Paired differences",
            "",
            "CLIFF minus peer in chrF++ points. Repeats are averaged within document. "
            "Intervals are marginal paired document bootstrap intervals. "
            "Holm covers 36 planned contrasts. A dash means insufficient evidence.",
            "",
            "| Direction | Arm | Peer | Documents | Difference | 95% interval | Holm p |",
            "|---|---|---|---:|---:|---|---:|",
        ]
    )
    for c in result["contrasts"]:
        interval = "—" if c["ci95"] is None else f"[{c['ci95'][0]:.2f}, {c['ci95'][1]:.2f}]"
        p = "—" if c["p_holm"] is None else f"{c['p_holm']:.5f}"
        lines.append(
            f"| {c['direction']} | {c['arm']} | {c['format']} | {c['documents']} "
            f"| {c['delta']:+.2f} | {interval} | {p} |"
        )
    lines.extend(
        [
            "",
            "## Separate offline comparison",
            "",
            "All 16 documents, 392 items. Token counts use o200k_base on blank "
            "resources. Native context uses each exporter’s metadata channel. "
            "These representations retain different amounts of information. "
            "The translation experiment supplied a common brief instead. "
            "Edits count applicable deterministic operations on two documents.",
            "",
            "| Dialect | Bare tokens | Native context tokens | Facts kept | Edits passed |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for fmt, c in result["native"].items():
        lines.append(
            f"| {fmt} | {c['bare_tokens']:,} | {c['native_tokens']:,} "
            f"| {c['facts_kept']}/{c['facts_present']} | {c['applicable_edits']} |"
        )
    lines.extend(
        [
            "",
            "## Audit trail",
            "",
            f"Concurrency settings observed: {sorted({r['jobs'] for r in rows})}. "
            "Compare file contracts within these exporter dialects. Native platform "
            "compilers and application runtimes were not exercised.",
            "",
            "[Plan](plan.json) · [Raw attempts](cells/) · [Scored attempts](scores.jsonl) "
            "· [Summary](summary.json) · [Integrity manifest](checksums.json)",
            "",
        ]
    )
    return "\n".join(lines)


def artifacts(root: Path) -> dict[str, str]:
    setup, docs, records = evidence(root)
    manifest = setup["manifest"]
    verbatim = manifest["profile"] == "pilot"
    rows = [
        score(docs[task["document"]], task, record, verbatim_fluent=verbatim)
        for task, record in zip(manifest["tasks"], records, strict=True)
    ]
    result = analyze(rows, manifest)
    result["native"] = comparison(docs, verbatim_fluent=verbatim)
    result["plan_hash"] = digest(encode(setup))
    files = {
        "scores.jsonl": "".join(encode(row) + "\n" for row in rows),
        "summary.json": json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n",
        "report.md": markdown(result, setup, rows),
    }
    inputs = [root / "plan.json", *sorted((root / "cells").glob("*.json"))]
    hashes = {p.relative_to(root).as_posix(): digest(p.read_text(encoding="utf-8")) for p in inputs}
    hashes.update({name: digest(text) for name, text in files.items()})
    files["checksums.json"] = json.dumps(hashes, indent=2, sort_keys=True) + "\n"
    return files


def report(root: Path, *, verify: bool) -> int:
    files = artifacts(root)
    for name, value in files.items():
        path = root / name
        if verify or path.exists():
            if path.read_text(encoding="utf-8") != value:
                raise ValueError(f"{name} differs from replay")
    if not verify:
        for name, value in files.items():
            path = root / name
            if not path.exists():
                with path.open("x", encoding="utf-8", newline="\n") as stream:
                    stream.write(value)
    print("Verified" if verify else "Built", root / "report.md")
    print(files["report.md"].splitlines()[4])
    print("Integrity manifest SHA-256", digest(files["checksums.json"]))
    return 0
