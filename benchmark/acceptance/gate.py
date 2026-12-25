"""Check every fixture, canonical document, edit transition and positive control."""

from __future__ import annotations

import copy
import runpy
from pathlib import Path

from ..experiments.robustness import default_tasks, run_robustness
from ..formats.arms import project
from ..formats.identity import key_map
from ..formats.parse import parse_back
from ..formats.registry import DEFAULT_FORMATS, get_format
from ..formats.render import render
from ..formats.validity import check_validity
from ..metrics.fidelity import roundtrip_fidelity
from ..metrics.instruction import check_rules
from ..metrics.tokens import TiktokenTokenizer
from ..paths import CLIFF_TEST_ROOT, CONFIG_ROOT, SPEC_EXAMPLES_DIR, ensure_cliff_format
from .protocol import ARMS, documents, read
from .scoring import delivery

TESTS = CLIFF_TEST_ROOT / "tests"
REFUSED = {"unrepairable", "quoted-unknown-key", "closing-tag"}


def require(condition: bool, message: str | Path) -> None:
    if not condition:
        raise ValueError(f"gate failed: {message}")


def fixtures() -> dict:
    from tools.cliff_validator import ADVISORY_CLASSES, validate_file

    ensure_cliff_format()
    invalid = read(CONFIG_ROOT / "invalid-v2.json")
    minimum = {"valid": 14, "invalid": 27, "layout": 4, "style": 2, "tolerant": 12}
    totals = {}
    refused = set()
    for suite, count in minimum.items():
        files = sorted((TESTS / "fixtures" / suite).rglob("*.cliff"))
        totals[suite] = len(files)
        require(len(files) >= count, f"{suite} coverage")
        for path in files:
            name = path.name.split(".")[0]
            doc, ok = validate_file(path, False, style=suite == "style")
            require(ok == (suite not in {"invalid", "tolerant"}), path)
            if suite == "invalid":
                hard = [[i.cls, i.line] for i in doc.issues if i.cls not in ADVISORY_CLASSES]
                require(invalid.pop(name) in hard, path)
            elif suite == "style":
                require(any(i.cls == "style" for i in doc.issues), path)
            elif suite == "layout":
                require(any(i.cls == "layout" for i in doc.issues), path)
                require(not validate_file(path, False, check_layout=True)[1], path)
            elif suite == "tolerant":
                repaired, accepted = validate_file(path, False, tolerant=True)
                require(accepted == (name not in REFUSED), path)
                if accepted:
                    require(any(i.cls == "correction" for i in repaired.issues), path)
                else:
                    refused.add(name)
    require(not invalid and refused == REFUSED, "missing negative cases")
    examples = []
    for version in ("1.0", "1.1", "1.2"):
        folder = SPEC_EXAMPLES_DIR.parent / f"cliff-{version}.0"
        paths = list(folder.rglob("*.cliff"))
        require(bool(paths), folder)
        examples.extend(paths)
    for path in examples:
        require(validate_file(path, False)[1], path)
    return {**totals, "examples": len(examples)}


def expected_edit(state: dict, task: dict) -> dict:
    """Apply the specified mutation to a semantic tree independently of the text editor."""
    result = copy.deepcopy(state)
    groups = {g["path"]: g for g in result["groups"]}
    op = task["op"]
    if op == "add-group":
        result["groups"].append({"path": task["group"], **task["fields"], "entries": []})
    elif op == "set-dependency":
        result["header"]["dependency"] = task["value"]
    elif op == "set-group-field":
        groups[task["group"]][task["field"]] = task["value"]
    elif op == "add-entry":
        added = {"id": task["entry"]}
        added.update({k: task[k] for k in ("source", "target", "type", "status") if k in task})
        groups[task["group"]]["entries"].append(added)
    elif op in {
        "insert-comment",
        "delete-comment",
        "insert-blank",
        "delete-blank-before",
        "swap-separator",
        "reindent-entry",
        "extra-space",
        "entry-spacing",
    }:
        return result
    else:
        ((group, entry),) = [
            (g, e) for g in groups.values() for e in g["entries"] if e["id"] == task["entry"]
        ]
        if op == "rename-entry":
            entry["id"] = task["new"]
        elif op in {"move-entry", "move-entry-to-group"}:
            group["entries"].remove(entry)
            dest = groups[task.get("group", group["path"])]["entries"]
            index = (
                [e["id"] for e in dest].index(task["before-entry"])
                if "before-entry" in task
                else len(dest)
            )
            dest.insert(index, entry)
        elif op == "remove-field":
            del entry[task["field"]]
        elif op == "add-reference":
            entry.setdefault("reference", []).extend(task["value"])
        elif op.startswith("set-") or op == "add-context":
            entry[op[4:]] = task["value"]
        else:
            raise ValueError(f"unknown edit {op}")
    return result


def semantic(data: dict) -> dict:
    """Treat implicit and explicit ordinary assignments alike."""
    for obj in [
        data["header"],
        *data["groups"],
        *(e for g in data["groups"] for e in g["entries"]),
    ]:
        ops = {k: v for k, v in obj.pop("operations", {}).items() if v != "assign"}
        if ops:
            obj["operations"] = ops
    return data


def edits() -> dict:
    ensure_cliff_format()
    import cliff_format

    driver = runpy.run_path(str(TESTS / "edit-robustness" / "apply_edits.py"))
    tasks = read(driver["TASKS"])
    require(tasks == driver["TASKS_DATA"], "two task inventories disagree")
    require([t["id"] for t in tasks] == list(range(1, 101)), "edit sequence")
    lines = driver["BASE"].read_text(encoding="utf-8").splitlines()
    require(lines[0] == "CLIFF 1.2", "edit fixture version")
    state = semantic(cliff_format.to_dict(cliff_format.parse("\n".join(lines))))
    unchanged = []
    for task in tasks:
        before = lines[:]
        driver["process_task"](lines, task)
        if lines == before:
            unchanged.append(task["id"])
        text = "\n".join(lines) + "\n"
        require(check_validity(text, "cliff", allow_unwrap=False).ok, f"edit {task['id']}")
        current = cliff_format.parse(text)
        canonical = cliff_format.serialize(current)
        expected = expected_edit(state, task)
        for doc in (current, cliff_format.parse(canonical)):
            require(
                semantic(cliff_format.to_dict(doc)) == expected,
                f"edit {task['id']} changed other data",
            )
        state = expected
    require(unchanged == [8, 49, 94], f"unexpected idempotent edits {unchanged}")
    return {"steps": len(tasks), "unchanged": unchanged}


def comparison(docs: dict, *, all_edits: bool = False) -> dict:
    import cliff_format

    for f in docs.values():
        rules = f.rules()
        checked = check_rules(
            rules, f.sources(), f.references(), target_language=f.target_language, widths=f.widths()
        )
        require(
            len(checked) == len(rules) and all(r.passed for r in checked),
            f"gold rule control {f.id}",
        )
    tokenizer = TiktokenTokenizer("o200k_base")
    results = {}
    for fmt in DEFAULT_FORMATS:
        kept = present = bare = native = steps = 0
        for name, f in docs.items():
            label = f"{fmt}/{name}"
            task = render(f.document, fmt, arm="bare")
            bare += tokenizer.count(task)
            native += tokenizer.count(render(f.document, fmt, arm="context"))
            require(check_validity(task, fmt, allow_unwrap=False).ok, label)
            projected = parse_back(task, fmt, read_mode="strict").document
            if projected is None:
                raise ValueError(f"gate failed: {label}")
            entries = [e for g in projected.groups for e in g.entries]
            bilingual = get_format(fmt).bilingual
            ids = key_map(f.document, projected, fmt)
            values = {ids[id(e)]: e.source if bilingual else e.target for e in entries}
            require(len(entries) == f.entry_count and values == f.sources(), label)
            require(not bilingual or not any(e.target for e in entries), f"unblanked {label}")
            answer = render(f.document, fmt, arm="bare", blank=False)
            delivered, issues = delivery(f, fmt, answer)
            require(
                not issues and delivered == f.references(), f"positive control {label}: {issues}"
            )
            rich = render(f.document, fmt, arm="context", blank=False)
            require(check_validity(rich, fmt, allow_unwrap=False).ok, label)
            returned = parse_back(rich, fmt, read_mode="strict").document
            if returned is None:
                raise ValueError(f"gate failed: {label}")
            targets = [e for g in returned.groups for e in g.entries]
            ids = key_map(f.document, returned, fmt)
            require(
                len(targets) == f.entry_count
                and {ids[id(e)]: e.target for e in targets} == f.references(),
                label,
            )
            fidelity = roundtrip_fidelity(f.document, fmt, read_mode="strict")
            require(fidelity.ok and not fidelity.repairs and fidelity.facts_present > 0, label)
            kept += fidelity.facts_kept
            present += fidelity.facts_present
            if fmt == "cliff":
                require(cliff_format.to_dict(returned) == cliff_format.to_dict(f.document), label)
                require(cliff_format.serialize(returned) == rich, label)
                require(fidelity.facts_kept == fidelity.facts_present, label)
            if all_edits or name in {"ui-console", "lit-classical"}:
                for arm in ARMS:
                    chain = run_robustness(
                        project(f.document, arm, blank=False),
                        format_id=fmt,
                        arm=arm,
                        provider=None,
                        tasks=default_tasks(f.document, 12),
                        read_mode="strict",
                    )
                    require(len(chain.outcomes) == 12 and chain.applicable > 0, label)
                    require(chain.validity_rate == chain.intent_rate == 100, f"edit {label}/{arm}")
                    steps += chain.applicable
        results[fmt] = {
            "bare_tokens": bare,
            "native_tokens": native,
            "facts_kept": kept,
            "facts_present": present,
            "applicable_edits": steps,
        }
    return results


def check() -> int:
    docs = documents()
    print("Conformance", fixtures())
    print("Deterministic CLIFF 1.2 replay", edits())
    print("Native encodings across 16 documents, 392 entries, o200k_base")
    for fmt, counts in comparison(docs).items():
        print(fmt, counts)
    print("PASS: offline acceptance. No model quality claim.")
    return 0
