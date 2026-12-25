"""Strict, replayable delivery contract and one document-level metric."""

from __future__ import annotations

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from typing import Any

import yaml
from sacrebleu.metrics import CHRF

from ..corpus.model import CorpusFile
from ..formats.arms import project
from ..formats.identity import key_map
from ..formats.parse import parse_back
from ..formats.registry import get_format
from ..formats.render import render_document
from ..formats.validity import check_validity
from ..metrics.instruction import check_rules
from .protocol import unique


class _YamlReader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        return unique(self.construct_pairs(node, deep=deep))


def _xml(node: ET.Element) -> tuple:
    text = node.text or ""
    if len(node) and not text.strip():
        text = ""
    if (node.tail or "").strip():
        raise ValueError("unexpected XML text")
    return node.tag, node.attrib, text, [_xml(child) for child in node]


def _shape(text: str, fmt: str) -> Any:
    """Compare a candidate with a resource rendered using only its returned values."""
    if fmt == "cliff":
        import cliff_format

        try:
            return cliff_format.to_dict(cliff_format.parse(text))
        except cliff_format.CliffParseError as exc:
            raise ValueError("invalid CLIFF") from exc
    if fmt.startswith("json-"):
        return json.loads(text, object_pairs_hook=unique)
    if fmt == "yaml-cliff":
        if any(isinstance(t, yaml.tokens.AliasToken) for t in yaml.scan(text)):
            raise ValueError("aliases are outside the resource dialect")
        return yaml.load(text, Loader=_YamlReader)
    if fmt == "csv":
        return list(csv.reader(io.StringIO(text, newline=""), strict=True))
    if fmt in {"android", "xliff-2.1"}:
        if "<!DOCTYPE" in text:
            raise ValueError("unexpected DTD")
        parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
        return _xml(ET.fromstring(text, parser=parser))
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if fmt in {"fluent", "ios"}:
        return [
            re.sub(r"^([^=]+?)\s*=\s*", r"\1=", s, count=1) if not s.startswith(("#", "/*")) else s
            for s in lines
        ]
    if fmt == "po":
        return lines
    raise ValueError(f"unsupported format {fmt}")


def delivery(f: CorpusFile, fmt: str, answer: str) -> tuple[dict[str, str], list[str]]:
    """Extract exact targets. Reject lossy imports and unrequested structural edits."""
    if not answer.strip():
        return {}, ["empty"]
    if "```" in answer:
        return {}, ["markdown-fence"]
    try:
        shape = _shape(answer, fmt)
        if fmt == "csv" and shape and any(len(row) != len(shape[0]) for row in shape[1:]):
            return {}, ["csv-column-count"]
    except (ValueError, TypeError, csv.Error, yaml.YAMLError, ET.ParseError, RecursionError):
        return {}, ["invalid-dialect"]
    validity = check_validity(answer, fmt, allow_unwrap=False, tolerant=False)
    if not validity.ok:
        return {}, ["invalid-" + validity.errors[0].category]
    parsed = parse_back(answer, fmt, read_mode="strict")
    if (
        parsed.document is None
        or parsed.unwrapped
        or parsed.extra_documents
        or parsed.glossary is not None
        or parsed.repairs
    ):
        return {}, ["unreadable-or-extra-document"]
    expected = f.sources()
    try:
        ids = key_map(f.document, parsed.document, fmt)
    except ValueError:
        return {}, ["version-changed"]
    targets: dict[str, str] = {}
    seen: set[str] = set()
    issues = []
    for group in parsed.document.groups:
        for entry in group.entries:
            key = ids[id(entry)]
            if key in seen:
                issues.append(f"duplicate:{key}")
            seen.add(key)
            if key not in expected:
                issues.append(f"extra:{key}")
                continue
            if get_format(fmt).bilingual and entry.source != expected[key]:
                issues.append(f"source-drift:{key}")
            if not isinstance(entry.target, str) or not entry.target.strip():
                issues.append(f"missing-target:{key}")
            else:
                targets[key] = entry.target
    issues.extend(f"missing:{key}" for key in sorted(expected.keys() - seen))
    if not issues:
        comparison = project(f.document, "bare")
        for group in comparison.groups:
            for entry in group.entries:
                entry.target = targets[f.entry_key(group, entry)]
        rendered = render_document(comparison, fmt, arm="bare")
        if shape != _shape(rendered, fmt):
            issues.append("resource-structure-changed")
    return targets, issues


def score(f: CorpusFile, task: dict, record: dict) -> dict:
    """Score the returned resource and the entire attempt separately."""
    targets, issues = delivery(f, task["format"], record["answer"])
    usable = not issues and not record["error"]
    refs, sources = f.references(), f.sources()
    metric = CHRF(word_order=2)
    hypotheses = [targets.get(key, "") if not issues else "" for key in refs]
    similarity = metric.corpus_score(hypotheses, [list(refs.values())]).score
    rules = check_rules(
        f.rules(),
        sources,
        targets if usable else {},
        target_language=f.target_language,
        widths=f.widths(),
    )
    if len(rules) != len(f.rules()):
        raise ValueError(f"rule coverage mismatch in {f.id}")
    return {
        **task,
        "started": record["started"],
        "jobs": record.get("jobs", 1),
        "elapsed_ms": record["elapsed_ms"],
        "usage": record["usage"],
        "transport_error": record["error"],
        "delivery_errors": issues,
        "usable": usable,
        "covered": len(targets),
        "source_copies": [key for key, val in targets.items() if val == sources[key]],
        "chrf_pp": similarity if usable else 0.0,
        "file_chrf_pp": similarity,
        "metric": str(metric.get_signature()),
        "rules_passed": sum(r.passed for r in rules),
        "rules_total": len(rules),
        "rules": [r.as_dict() for r in rules],
    }
