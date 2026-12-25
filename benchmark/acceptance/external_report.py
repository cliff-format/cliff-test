"""Summarize offline audit results and estimate translation usage."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from importlib.metadata import version
from pathlib import Path
from statistics import median

from ..formats.registry import DEFAULT_FORMATS
from ..paths import BENCHMARK_ROOT, RESULTS_ROOT, pycliff_version
from .cache import token_tables
from .external import execute
from .external_data import CACHE, DOMAINS, LOCK, Row, assets
from .protocol import ARMS, EFFORT, MODEL, digest, documents, encode, model_label, read

PUBLISHED = BENCHMARK_ROOT / "external-v1.1"
PILOT = BENCHMARK_ROOT / "luna-low-2026-12-25"
STAGES = ("input", "edit", "control")
HAN = re.compile(r"[\u3400-\u9fff]")


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def verse_overlap(rows: list[Row]) -> list[tuple[str, str]]:
    """Flag complete verse extracts embedded in a poem despite punctuation differences."""
    poems = {r.key: "".join(HAN.findall(r.source)) for r in rows if r.domain == "poetry"}
    pairs: list[tuple[str, str]] = []
    for r in rows:
        if r.domain != "verse":
            continue
        line = "".join(HAN.findall(r.source))
        if len(line) >= 6:
            pairs.extend((r.key, key) for key, text in poems.items() if line in text)
    return pairs


def flags(r: Row, core: set[str]) -> list[str]:
    review = []
    if normalized(r.source) in core:
        review.append("matches_core")
    if r.source != r.source.strip():
        review.append("source_edge_space")
    if r.target:
        if r.source == r.target:
            review.append("identical_pair")
        if r.target != r.target.strip():
            review.append("target_edge_space")
        if (DOMAINS[r.domain][0] == "en-US") != bool(HAN.search(r.target)):
            review.append("check_target_script")
        if r.domain == "poetry" and "注释" in r.target:
            review.append("poetry_note_marker")
    return review


def quality(rows: list[Row], core: set[str]) -> dict:
    texts = [normalized(r.source) for r in rows]
    variants: dict[str, set[str]] = defaultdict(set)
    review: Counter = Counter()
    for r, text in zip(rows, texts, strict=True):
        review.update(flags(r, core))
        if r.target:
            variants[text].add(normalized(r.target))
    return {
        "rows": len(rows),
        "unique_sources": len(set(texts)),
        "clusters": len({(r.domain, r.cluster) for r in rows if r.cluster is not None}),
        "multiple_renderings": sum(len(v) > 1 for v in variants.values()),
        "paired": sum(bool(r.target) for r in rows),
        "review": dict(review),
    }


def outcomes(cells: list[dict]) -> dict:
    counts: dict = {}
    for stage in STAGES:
        tested = [c[stage] for c in cells if stage in c]
        reasons = Counter(s for s in tested if s)
        counts[stage] = {
            "tested": len(tested),
            "failed": sum(reasons.values()),
            "reasons": dict(reasons),
        }
    counts["failed_packets"] = sum(any(c.get(s) for s in STAGES) for c in cells)
    counts["prompt_tokens"] = {arm: sum(c[arm] for c in cells) for arm in ARMS}
    return counts


def calibration() -> dict:
    scores = (PILOT / "scores.jsonl").read_text(encoding="utf-8")
    if digest(scores) != read(PILOT / "checksums.json")["scores.jsonl"]:
        raise ValueError("unverified pilot calibration")
    trials = [json.loads(s) for s in scores.splitlines()]
    successful = [r for r in trials if not r["transport_error"]]
    overhead = [r["usage"]["input_tokens"] - r["prompt_tokens"] for r in successful]
    return {
        "pilot_scores_sha256": digest(scores),
        "n": len(successful),
        "overhead_median": median(overhead),
        "overhead_range": [min(overhead), max(overhead)],
        "output_median": median(r["usage"]["output_tokens"] for r in successful),
    }


def budget(results: list[dict], baseline: dict) -> dict:
    """Do not filter on success. Count both prompt arms for every scheduled format."""
    cells = [c for r in results for c in r["cells"].values()]
    calls = len(cells) * len(ARMS)
    local = sum(c[arm] for c in cells for arm in ARMS)
    paired = [c["reference_tokens"] for c in cells if "reference_tokens" in c]
    return {
        "packets": len(results),
        "entries": sum(r["entries"] for r in results),
        "calls": calls,
        "prompt_tokens": local,
        "projected_cli_input": local + calls * baseline["overhead_median"],
        "paired_calls": len(paired) * len(ARMS),
        "paired_rendered_tokens": sum(paired) * len(ARMS),
        "pilot_output_scenario": calls * baseline["output_median"],
        "packet_list_sha256": digest(encode([r["id"] for r in results])),
    }


def sample(results: list[dict], n: int) -> list[dict]:
    selected = []
    for domain in DOMAINS:
        subset = [r for r in results if r["domain"] == domain]
        if len(subset) < n:
            raise ValueError(f"insufficient packets for {domain}")
        selected.extend(sorted(subset, key=lambda r: digest("external/1/" + r["id"]))[:n])
    return selected


def summarize(rows: list[Row], excluded: dict, results: list[dict], out: Path) -> dict:
    core = {normalized(s) for f in documents().values() for s in f.sources().values()}
    with (out / "review.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for r in rows:
            if issues := flags(r, core):
                stream.write(encode({"domain": r.domain, "key": r.key, "flags": issues}) + "\n")
    totals = quality(rows, core)
    overlaps = verse_overlap(rows)
    with (out / "overlap.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for verse, poem in overlaps:
            stream.write(encode({"verse": verse, "poetry": poem}) + "\n")
    totals["embedded_verse_rows"] = len({verse for verse, _ in overlaps})
    totals["overlapping_poems"] = len({poem for _, poem in overlaps})
    totals["packets"] = len(results)
    totals["controls"] = sum("control" in r["cells"]["cliff"] for r in results)
    totals["sense_ids"] = len(
        {r.annotation["definition_id"] for r in rows if r.domain == "memes" and r.annotation}
    )
    totals["text_pairs"] = sum(bool(r.target) and r.domain != "terms" for r in rows)
    totals["complete_packets"] = sum(
        not r["native_cliff"] and all(not c.get(s) for c in r["cells"].values() for s in STAGES)
        for r in results
    )
    domains = {}
    for domain, (src, level, dataset) in DOMAINS.items():
        subset = [r for r in results if r["domain"] == domain]
        details = quality([row for row in rows if row.domain == domain], core)
        if details["rows"] != sum(r["entries"] for r in subset):
            raise ValueError(f"coverage mismatch in {domain}")
        details.update(
            {"source": src, "reference": level, "dataset": dataset, "packets": len(subset)}
        )
        details["failures"] = {
            fmt: {
                s: dict(Counter(r["cells"][fmt][s] for r in subset if r["cells"][fmt].get(s)))
                for s in STAGES
            }
            for fmt in DEFAULT_FORMATS
            if any(r["cells"][fmt].get(s) for r in subset for s in STAGES)
        }
        domains[domain] = details
    formats = {fmt: outcomes([r["cells"][fmt] for r in results]) for fmt in DEFAULT_FORMATS}
    baseline = calibration()
    budgets = {str(n): budget(sample(results, n), baseline) for n in (1, 5, 20)}
    budgets["all"] = budget(results, baseline)
    return {
        "version": "external/1",
        "audit_version": "1.1",
        "model_calls": 0,
        "totals": totals,
        "domains": domains,
        "exclusions": excluded,
        "formats": formats,
        "native_cliff_failures": dict(
            Counter(r["native_cliff"] for r in results if r["native_cliff"])
        ),
        "lock_sha256": digest(encode(read(LOCK))),
        "local_sha256": {
            n: hashlib.sha256((out / n).read_bytes()).hexdigest()
            for n in ("rows.jsonl", "audit.jsonl", "review.jsonl", "overlap.jsonl")
        },
        "libraries": {
            p: version(p)
            for p in (
                "tiktoken",
                "polib",
                "PyYAML",
                "sacrebleu",
                "fluent.syntax",
                "fluent.runtime",
                "lxml",
            )
        },
        "cliff_python": pycliff_version(),
        "estimate": {
            "model": MODEL,
            "effort": EFFORT,
            "encoding": "o200k_base",
            "pilot": baseline,
            "per_domain": budgets,
        },
    }


def markdown(data: dict) -> str:
    t = data["totals"]
    version = data.get("audit_version", "1.0")
    estimates = data["estimate"]
    lines = [
        f"# External corpus audit {version}",
        "",
        f"**{t['complete_packets']:,} of {t['packets']:,} packets passed** every applicable "
        f"check across ten formats. The audit covered {t['rows']:,} records and "
        f"{t['unique_sources']:,} distinct normalized source texts. "
        f"The offline audit made {data['model_calls']} model calls.",
        "",
        "[Data and reproduction](../../docs/external-data.md) · "
        "[Failure analysis](../../docs/external-failures.md) · [Detailed results](summary.json)",
        "",
        "## Coverage",
        "",
        "| Dataset | Source | Reference level | Records | Unique sources | Packets | Paired |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for domain in DOMAINS:
        d = data["domains"][domain]
        lines.append(
            f"| {d['dataset']} | {d['source']} | {d['reference']} | {d['rows']:,} | "
            f"{d['unique_sources']:,} | {d['packets']:,} | {d['paired']:,} |"
        )
    lines += [
        "",
        f"Of {t['paired']:,} paired records, {t['text_pairs']:,} have text translations "
        "and the rest have terminology references. The source category has no target. "
        "The sense category has suggested translations for a specific meaning only. "
        "Unique counts are per dataset. The overall count also removes cross-dataset duplicates.",
        "",
        f"{t['embedded_verse_rows']} verse extracts also appear in "
        f"{t['overlapping_poems']} complete poems. Keep related extracts and poems together. "
        f"{t['review'].get('poetry_note_marker', 0)} English poetry references contain "
        "Chinese annotation markers and need review.",
        "",
        "## Packets passed / tested",
        "",
        "Every packet goes through source recovery. Only successful inputs proceed to editing. "
        "The reference check independently tests files populated with existing translations. "
        "It measures how well each format preserves the text. "
        "The last column counts each failed packet once per format.",
    ]
    if version == "1.1":
        lines += [
            "",
            "Independent checks compare Fluent output with the official parser and runtime "
            "and Android XML text with libxml2.",
        ]
    lines += [
        "",
        "| Format | Source | Edit | Reference | Failed packets |",
        "|---|---:|---:|---:|---:|",
    ]
    for fmt in DEFAULT_FORMATS:
        f = data["formats"][fmt]
        cells = [f"{f[k]['tested'] - f[k]['failed']:,}/{f[k]['tested']:,}" for k in STAGES]
        lines.append(f"| {fmt} | " + " | ".join(cells) + f" | {f['failed_packets']:,} |")
    native = sum(data["native_cliff_failures"].values())
    lines += [
        "",
        f"The separate CLIFF round trip with native context and reserialization failed "
        f"on {native} packets. Use `--require-clean` to return a nonzero exit code on any loss.",
        "",
        f"## {model_label(estimates['model'], estimates['effort'])}",
        "",
        "These are usage estimates for one repeat of ten formats and two context conditions. "
        "Samples take equal numbers of packets from each domain regardless of outcome. "
        "The full scenario uses every packet.",
        "",
        "| Packets per domain | Records | Calls | Prompt tokens | Estimated input tokens "
        "| Estimated output tokens |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for n in ("1", "5", "20", "all"):
        b = estimates["per_domain"][n]
        lines.append(
            f"| {n} | {b['entries']:,} | {b['calls']:,} | {b['prompt_tokens']:,} | "
            f"{b['projected_cli_input']:,} | {b['pilot_output_scenario']:,} |"
        )
    p = estimates["pilot"]
    lines += [
        "",
        f"The {p['n']} pilot calls without transport errors had median input overhead "
        f"of {p['overhead_median']:,} tokens and median output of {p['output_median']:,} "
        "tokens per call. Text length, reasoning and caching affect actual usage. "
        "Three repeats triple the projected calls and token totals. "
        "These estimates do not establish a price or remaining quota.",
        "",
    ]
    return "\n".join(lines)


def publish_local(out: Path, summary: dict, *, verify: bool) -> None:
    files = {
        "summary.json": json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        "report.md": markdown(summary),
    }
    for name, text in files.items():
        with (out / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        if verify and (PUBLISHED / name).read_text(encoding="utf-8") != text:
            raise ValueError(f"external replay mismatch in {name}")


def command(args: argparse.Namespace) -> int:
    cache = args.cache or CACHE
    if args.operation == "fetch":
        assets(cache, fetch=True)
        token_tables("o200k_base", fetch=True)
        print("Verified 20 source files and o200k_base.")
        return 0
    out = args.out or RESULTS_ROOT / f"external-v1.1-{args.operation}"
    rows, excluded, results = execute(cache, out, args.jobs)
    result = summarize(rows, excluded, results, out)
    publish_local(out, result, verify=args.operation == "verify")
    t = result["totals"]
    failed = t["packets"] - t["complete_packets"]
    print(f"{out / 'report.md'} | {failed}/{t['packets']} packets with losses. No model calls.")
    return int(args.require_clean and failed > 0)
