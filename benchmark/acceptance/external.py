"""Offline round trips and prompt accounting. This module cannot launch a model."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import cache
from pathlib import Path

from ..corpus.model import CorpusFile
from ..formats.identity import key_map
from ..formats.parse import parse_back
from ..formats.registry import DEFAULT_FORMATS, get_format
from ..formats.render import render, render_document
from ..formats.validity import check_validity
from ..metrics.tokens import TiktokenTokenizer
from ..paths import check_output_path, ensure_cliff_format
from .cache import token_tables
from .external_data import DOMAINS, Row, load, packets
from .protocol import ARMS, digest, encode, prompt
from .scoring import delivery


@cache
def tokenizer() -> TiktokenTokenizer:
    token_tables("o200k_base")
    return TiktokenTokenizer("o200k_base")


def resource(name: str, rows: list[Row], *, answers: bool = False) -> CorpusFile:
    ensure_cliff_format()
    import cliff_format as cf

    domain = rows[0].domain
    src, _, dataset = DOMAINS[domain]
    dst = "zh-CN" if src == "en-US" else "en-US"
    header = cf.Header("external", "v1", src, dst, info=f"{dataset} · {domain}")
    group = cf.Group("content", type="sentence")
    for i, r in enumerate(rows, 1):
        if r.domain != domain or (answers and not r.target):
            raise ValueError("mixed packet or missing answer")
        group.entries.append(
            cf.Entry(
                f"u{i:03}",
                source=r.source,
                target=r.target if answers else None,
                context=r.context,
                status="translated" if answers else "initial",
            )
        )
    return CorpusFile(
        name,
        domain,
        Path(name + ".cliff"),
        src,
        dst,
        cf.CliffDocument(header, [group], spec_version="1.2"),
    )


EDIT = " [v2]"


def independent_issue(fmt: str, text: str, expected: list[tuple[str, str]]) -> str | None:
    """Read the actual text independently of the cliff-python importers."""
    if fmt == "fluent":
        from fluent.runtime import FluentBundle, FluentResource
        from fluent.syntax import ast

        tree = FluentResource(text)
        names = []
        for node in tree.body:
            if not isinstance(node, ast.Message) or node.attributes:
                return "fluent-syntax-or-extra"
            names.append(node.id.name)
        bundle = FluentBundle(["en"])
        bundle.add_resource(tree)
        values = []
        for name in names:
            pattern = bundle.get_message(name).value
            if pattern is None:
                return "fluent-no-value"
            value, errors = bundle.format_pattern(pattern)
            if errors:
                return "fluent-runtime"
            values.append((name, value))
    elif fmt == "android":
        from lxml import etree

        parser = etree.XMLParser(no_network=True, resolve_entities=False, recover=False)
        try:
            root = etree.fromstring(text.encode("utf-8"), parser)
        except etree.XMLSyntaxError:
            return "libxml-syntax"
        if root.getroottree().docinfo.doctype or any(
            node.tag != "string" or len(node) for node in root if isinstance(node.tag, str)
        ):
            return "unexpected-xml"
        values = [(node.get("name"), node.text) for node in root.findall("string")]
    else:
        return None
    return None if values == expected else "independent-value-or-order-drift"


def input_issue(f: CorpusFile, fmt: str, text: str, *, edited: bool = False) -> str | None:
    validity = check_validity(text, fmt, allow_unwrap=False, tolerant=False)
    if not validity.ok:
        return "invalid-" + validity.errors[0].category
    data = parse_back(text, fmt, read_mode="strict")
    if (
        not data.document
        or data.repairs
        or data.unwrapped
        or data.extra_documents
        or data.glossary is not None
    ):
        return "unreadable-or-repaired"
    bilingual = get_format(fmt).bilingual
    entries = [e for g in data.document.groups for e in g.entries]
    if bilingual and any(e.target for e in entries):
        return "unblanked"
    ids = key_map(f.document, data.document, fmt)
    observed = [(ids[id(e)], e.source if bilingual else e.target) for e in entries]
    expected = list(f.sources().items())
    if edited:
        key, value = expected[-1]
        expected[-1] = (key, value + EDIT)
    if observed != expected:
        return "source-or-order-drift"
    if fmt in {"android", "fluent"} and [e.source for e in entries] != list(f.sources().values()):
        return "source-comment-drift"
    return independent_issue(
        fmt, text, [(e.id, value) for e, (_, value) in zip(entries, expected, strict=True)]
    )


def edit_issue(f: CorpusFile, fmt: str, text: str) -> str | None:
    """Reopen the actual input, change one value, and check the entire file."""
    doc = parse_back(text, fmt, read_mode="strict").document
    if doc is None:
        return "unreadable"
    entry = [e for g in doc.groups for e in g.entries][-1]
    if get_format(fmt).bilingual:
        if entry.source is None:
            return "missing-source"
        entry.source += EDIT
    else:
        if entry.target is None:
            return "missing-value"
        entry.target += EDIT
    changed = render_document(doc, fmt, arm="bare")
    return input_issue(f, fmt, changed, edited=True)


def native_issue(f: CorpusFile) -> str | None:
    import cliff_format as cf

    rich = render(f.document, "cliff", arm="context", blank=False)
    validity = check_validity(rich, "cliff", allow_unwrap=False, tolerant=False)
    if not validity.ok:
        return "invalid-" + validity.errors[0].category
    parsed = cf.parse(rich)
    expected = cf.to_dict(f.document)
    actual = cf.to_dict(parsed)
    if f.document.spec_version == "1.2":
        # Programmatic construction may leave ordinary assignment implicit.
        for data in (actual, expected):
            for obj in [
                data["header"],
                *data["groups"],
                *(e for g in data["groups"] for e in g["entries"]),
            ]:
                if not any(op != "assign" for op in obj.get("operations", {}).values()):
                    obj.pop("operations", None)
    if expected != actual or cf.serialize(parsed) != rich:
        return "semantic-or-byte-drift"
    return None


def measure(packet: tuple[str, list[Row]]) -> dict:
    name, rows = packet
    f = resource(name, rows)
    control = resource(name, rows, answers=True) if rows[0].target else None
    cells: dict[str, dict] = {}
    count = tokenizer().count
    for fmt in DEFAULT_FORMATS:
        cell: dict = {}
        cells[fmt] = cell
        payloads = set()
        for arm in ARMS:
            text, payload = prompt(f, fmt, arm)
            payloads.add(payload)
            cell[arm] = count(text)
            cell[arm + "_sha256"] = digest(text)
        if len(payloads) != 1:
            raise ValueError(f"{name}/{fmt}: context changed the resource")
        payload = payloads.pop()
        cell["resource_tokens"] = count(payload)
        cell["input"] = input_issue(f, fmt, payload)
        if not cell["input"]:
            cell["edit"] = edit_issue(f, fmt, payload)
        if control is not None:
            answer = render(control.document, fmt, arm="bare", blank=False)
            cell["reference_tokens"] = count(answer)
            targets, issues = delivery(f, fmt, answer)
            issue = issues[0].partition(":")[0] if issues else None
            if not issue and list(targets.items()) != list(control.references().items()):
                issue = "target-or-order-drift"
            if not issue and fmt in {"android", "fluent"}:
                reread = parse_back(answer, fmt, read_mode="strict").document
                if reread is None or [e.source for g in reread.groups for e in g.entries] != list(
                    f.sources().values()
                ):
                    issue = "source-comment-drift"
                else:
                    issue = independent_issue(
                        fmt, answer, [(e.id, e.target) for _, e in control.document.entries()]
                    )
            cell["control"] = issue
    return {
        "id": name,
        "domain": f.stratum,
        "entries": len(rows),
        "cells": cells,
        "native_cliff": native_issue(control or f),
    }


def execute(cache_dir: Path, out: Path, jobs: int) -> tuple[list[Row], dict, list[dict]]:
    check_output_path(out)
    token_tables("o200k_base")
    rows, excluded = load(cache_dir)
    schedule = [(f"{p[0].domain}-{i:05}", p) for i, p in enumerate(packets(rows), 1)]
    out.mkdir(parents=True, exist_ok=False)
    with (out / "rows.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for name, group in schedule:
            for i, r in enumerate(group, 1):
                stream.write(encode({"packet": name, "id": f"u{i:03}", **asdict(r)}) + "\n")
    results = []
    with (out / "audit.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        with ProcessPoolExecutor(max_workers=jobs) as pool:
            for item in pool.map(measure, schedule, chunksize=8):
                results.append(item)
                stream.write(encode(item) + "\n")
                if len(results) % 500 == 0:
                    print(f"Measured {len(results)}/{len(schedule)} packets", flush=True)
    return rows, dict(excluded), results
