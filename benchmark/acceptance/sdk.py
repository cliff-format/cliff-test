"""Run native readers, writers and edits against the same versioned corpus."""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from ..formats.arms import blank_targets
from ..paths import CLIFF_TEST_ROOT, check_output_path, ensure_cliff_format
from .external import EDIT, resource, tokenizer
from .external_data import CACHE, load, packets
from .protocol import digest, documents, encode, write

TOOLS = CLIFF_TEST_ROOT / "tools" / "sdk12"


def cases(cache: Path):
    rows, _ = load(cache)
    for i, group in enumerate(packets(rows), 1):
        name = f"{group[0].domain}-{i:05}"
        yield name, "external-source", resource(name, group).document
        if group[0].target:
            yield name, "external-reference", resource(name, group, answers=True).document
    for f in documents().values():
        yield f.id, "core-source", blank_targets(f.document)
        yield f.id, "core-reference", f.document


def bindings(doc):
    for group, entry in doc.entries():
        r = doc.resolve(group, entry)
        yield [
            group.path,
            entry.id,
            entry.source,
            entry.target,
            entry.status,
            r["format"],
            r["type"],
            r["context"],
            r["emotion"],
            r["max-width"],
        ]


def run(out: Path, cache: Path = CACHE) -> int:
    ensure_cliff_format()
    import cliff_format as cf

    check_output_path(out)
    out.mkdir(parents=True, exist_ok=False)
    runner = TOOLS / "bin" / "Release" / "net10.0" / "Runner.dll"
    commands = {"js": ["node", str(TOOLS / "runner.mjs")], "dotnet": ["dotnet", str(runner)]}
    counts: Counter[str] = Counter()
    totals: Counter[str] = Counter()
    errors = []
    tokens: Counter[str] = Counter()
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        inputs = folder / "input.jsonl"
        oracle = folder / "expected.jsonl"
        with (
            inputs.open("x", encoding="ascii") as data,
            oracle.open("x", encoding="ascii") as expected,
        ):
            for name, kind, doc in cases(cache):
                entries = list(bindings(doc))
                original = cf.serialize(doc)
                tokens[kind] += tokenizer().count(original)
                parsed = cf.parse(original)
                if cf.serialize(parsed) != original or list(bindings(parsed)) != entries:
                    raise ValueError(f"{name}/{kind}: Python changed original")
                last = parsed.entries()[-1][1]
                if last.source is None:
                    raise ValueError(f"{name}/{kind}: missing source")
                last.source += EDIT
                edited = cf.serialize(parsed)
                reread = cf.parse(edited)
                changed = list(bindings(reread))
                changed[-1][2] = changed[-1][2].removesuffix(EDIT)
                if changed != entries or cf.serialize(reread) != edited or edited == original:
                    raise ValueError(f"{name}/{kind}: Python changed edit")
                data.write(json.dumps(original) + "\n")
                expected.write(
                    json.dumps(
                        [name, kind, dict(entries=entries, original=original, edited=edited)]
                    )
                    + "\n"
                )
                counts[kind] += 1
                totals[kind] += len(entries)
        for sdk, cmd in commands.items():
            print(f"{sdk}: {sum(counts.values())} documents", flush=True)
            with inputs.open("rb") as data, (folder / sdk).open("xb") as result:
                subprocess.run(cmd, stdin=data, stdout=result, check=True)
        with (
            oracle.open(encoding="ascii") as expected,
            (folder / "js").open(encoding="utf8") as js,
            (folder / "dotnet").open(encoding="utf8") as dotnet,
            (out / "checks.jsonl").open("x", encoding="utf8", newline="\n") as log,
        ):
            for line, j, d in zip(expected, js, dotnet, strict=True):
                name, kind, values = json.loads(line)
                row = {"name": name, "kind": kind, "entries": len(values["entries"])}
                for sdk, actual in (
                    ("python", values),
                    ("js", json.loads(j)),
                    ("dotnet", json.loads(d)),
                ):
                    row[sdk] = {}
                    for k, v in values.items():
                        if actual[k] != v:
                            errors.append([name, kind, sdk, k])
                        row[sdk][k] = digest(encode(actual[k]) if k == "entries" else actual[k])
                log.write(encode(row) + "\n")
    summary = {
        "spec_version": "1.2",
        "documents": dict(counts),
        "entries": dict(totals),
        "native_tokens": dict(tokens),
        "sdk": ["python", "js", "dotnet"],
        "differences": errors,
        "checks_sha256": digest((out / "checks.jsonl").read_text(encoding="utf8")),
    }
    write(out / "summary.json", summary)
    print(encode(summary)[:900])
    return int(bool(errors))
