"""Build a versioned report from the pinned external, SDK and core runs."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from ..formats.identity import NATIVE, key_map
from ..formats.parse import parse_back
from ..formats.registry import DEFAULT_FORMATS
from ..formats.render import render
from ..metrics.fidelity import roundtrip_fidelity
from ..paths import BENCHMARK_ROOT, check_output_path
from .external import tokenizer
from .external_report import CURRENT
from .gate import comparison, edits, fixtures, require
from .protocol import digest, encode, plan, read

PUBLISHED = BENCHMARK_ROOT / "offline-v1.2"


def checked_inputs(external: Path, sdk: Path) -> tuple[dict, dict]:
    audit = read(external / "summary.json")
    require(audit == read(CURRENT / "summary.json"), "external replay")
    for file, expected in audit["local_sha256"].items():
        with (external / file).open("rb") as data:
            require(hashlib.file_digest(data, "sha256").hexdigest() == expected, file)
    summary = read(sdk / "summary.json")
    require(summary["spec_version"] == "1.2" and not summary["differences"], "SDK differences")
    log = (sdk / "checks.jsonl").read_text(encoding="utf8")
    require(digest(log) == summary["checks_sha256"], "SDK digest")
    counts: Counter[str] = Counter()
    entries: Counter[str] = Counter()
    for line in log.splitlines():
        row = json.loads(line)
        require(row["python"] == row["js"] == row["dotnet"], row["name"])
        counts[row["kind"]] += 1
        entries[row["kind"]] += row["entries"]
    base = audit["formats"]["cliff"]
    require(
        counts
        == summary["documents"]
        == {
            "core-source": 16,
            "core-reference": 16,
            "external-source": base["input"]["tested"],
            "external-reference": base["control"]["tested"],
        },
        "SDK document coverage",
    )
    require(
        entries
        == summary["entries"]
        == {
            "core-source": 392,
            "core-reference": 392,
            "external-source": 28437,
            "external-reference": 21079,
        },
        "SDK entry coverage",
    )
    return audit, summary


def detail(docs: dict):
    for f in docs.values():
        for fmt in DEFAULT_FORMATS:
            result = roundtrip_fidelity(f.document, fmt, read_mode="strict")
            row = {"document": f.id, "format": fmt, "entries": f.entry_count}
            for arm in ("bare", "context"):
                text = render(f.document, fmt, arm=arm)
                row[arm + "_tokens"] = tokenizer().count(text)
                row[arm + "_bytes"] = len(text.encode("utf8"))
                row[arm + "_sha256"] = digest(text)
            rich = render(f.document, fmt, arm="context", blank=False)
            parsed = parse_back(rich, fmt, read_mode="strict").document
            if parsed is None:
                raise ValueError(f"unreadable reference in {fmt}")
            ids = key_map(f.document, parsed, fmt)
            expected = {
                f.entry_key(g, e)
                for g, e in f.document.entries()
                if f.document.resolve(g, e)["format"] == "mf1"
            }
            found = {
                ids[id(e)]
                for g, e in parsed.entries()
                if parsed.resolve(g, e).get("format") == "mf1"
            }
            if fmt in NATIVE:
                require(expected == found, f"{fmt}/{f.id} lost message declarations")
            yield dict(
                row,
                facts_kept=result.facts_kept,
                facts_present=result.facts_present,
                mf1=len(expected),
                mf1_recovered=len(expected & found),
            )


def run(external: Path, sdk: Path, out: Path, verify: bool) -> int:
    check_output_path(out)
    audit, summary = checked_inputs(external, sdk)
    manifest, _, docs = plan("full")
    core = comparison(docs, all_edits=True)
    rows = list(detail(docs))
    for fmt in DEFAULT_FORMATS:
        subset = [r for r in rows if r["format"] == fmt]
        cell = core[fmt]
        for name in ("bare_tokens", "native_tokens", "facts_kept", "facts_present"):
            key = "context_tokens" if name == "native_tokens" else name
            require(cell[name] == sum(r[key] for r in subset), f"{fmt}/{key}")
        for key in ("bare_bytes", "context_bytes", "mf1", "mf1_recovered"):
            cell[key] = sum(r[key] for r in subset)
        require(cell["mf1"] == 20, fmt)
        for arm in ("bare", "context"):
            cell[arm + "_prompt_tokens"] = sum(
                task["prompt_tokens"]
                for task in manifest["tasks"]
                if task["arm"] == arm and task["format"] == fmt and task["repeat"] == 0
            )
    require(core["cliff"]["native_tokens"] == summary["native_tokens"]["core-source"], "SDK sizes")
    result = {
        "version": "1.2",
        "tokenizer": "o200k_base",
        "model_calls": 0,
        "core": core,
        "sdk": summary,
        "fixtures": fixtures(),
        "edits": edits(),
        "corpus_sha256": manifest["corpus_sha256"],
        "formats_sha256": manifest["formats_sha256"],
        "full_plan_sha256": digest(encode(manifest)),
        "external_sha256": digest(encode(audit)),
        "external": audit["formats"],
    }
    out.mkdir(parents=True, exist_ok=False)
    with (out / "core.csv").open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (out / "summary.json").open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    if verify:
        for file in ("summary.json", "core.csv"):
            require(
                (out / file).read_text(encoding="utf8")
                == (PUBLISHED / file).read_text(encoding="utf8"),
                file,
            )
    print(f"PASS {out} | {len(rows)} core cells | {sum(summary['documents'].values())} SDK inputs")
    return 0
