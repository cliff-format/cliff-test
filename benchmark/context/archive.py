"""Read the split collection phases of the published focused run without executing scripts."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from ..acceptance.protocol import digest, encode, read
from ..acceptance.transport import validate_receipt
from ..paths import BENCHMARK_ROOT
from . import scene
from .review import Packet, packets
from .run import Run, Wave, _issue, reopen, scene_plan

PUBLIC = BENCHMARK_ROOT / "focused-v1.2"


def _receipts(root: Path, paths: list[Path], expected: str) -> dict[Path, dict]:
    receipts = {}
    for path in paths:
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("unexpected archive path")
        item = read(path)
        if digest(encode(item["record"])) != item["sha256"]:
            raise ValueError(f"changed receipt: {path.name}")
        receipts[path] = item
    hashes = {p.relative_to(root).as_posix(): r["sha256"] for p, r in receipts.items()}
    if digest(encode(hashes)) != expected:
        raise ValueError("receipt inventory differs from published evidence")
    return receipts


def _readings(
    run: Run, records: dict[Path, dict], panels: list[Packet] | list[scene.ScenePacket]
) -> dict:
    sources = {p.stem: p for p in records}
    if len(sources) != len(records) or set(sources) != {p.key for p in panels}:
        raise ValueError("review packet set changed")
    result = {}
    for panel in panels:
        path = sources[panel.key]
        item = records[path]
        r = validate_receipt(item, item["record"]["plan_hash"], panel.key, panel.prompt)
        if r["jobs"] != 1 or r["prompt_tokens"] != run.inputs.tokenizer.count(panel.prompt):
            raise ValueError("changed review metadata")
        if _issue(run.inputs, r, panel):
            raise ValueError(f"invalid archived review {panel.key}")
        result[panel.key] = r
    return result


def load(root: Path, cache: Path) -> tuple[Run, Wave, scene.Review, dict]:
    root = root.resolve()
    pin = read(PUBLIC / "evidence.json")
    run = reopen(root / "run", cache)
    if run.binding != pin["input_plan_sha256"] or run.setup["plan"]["profile"] != "focused":
        raise ValueError("wrong translation run")
    files = _receipts(root, list(root.glob("*/wave-1/translations/*")), pin["translations"])
    grouped = defaultdict(list)
    for path, item in files.items():
        grouped[path.stem].append(item)
    if grouped.keys() != {task.key for task in run.tasks}:
        raise ValueError("unexpected translation keys")

    chosen, replaced = {}, {}
    for task in run.tasks:
        prompt = run.inputs.request(task)
        records = []
        for item in grouped[task.key]:
            # One phase of the pinned ledger used five lanes. New runs remain serial.
            r = validate_receipt(item, item["record"]["plan_hash"], task.key, prompt, max_jobs=5)
            if r["prompt_tokens"] != run.inputs.tokenizer.count(prompt):
                raise ValueError(f"changed token count for {task.key}")
            records.append(r)
        records.sort(key=lambda r: datetime.fromisoformat(r["started"]))
        final = records[-1]
        if len(records) == 2:
            original = records[0]
            signals = set(original.get("signals", []))
            interrupted = original["error"] == "limit-or-reconnect" or (
                original["error"] == "cli-error" and signals.intersection({"http-429", "reconnect"})
            )
            if not (
                interrupted
                and final.get("attempt") == 2
                and final.get("supersedes") == digest(encode(original))
            ):
                raise ValueError(f"invalid replacement of {task.key}")
            replaced[task.key] = original
        elif len(records) != 1 or final.get("supersedes"):
            raise ValueError(f"unexpected attempt count for {task.key}")
        if _issue(run.inputs, final, None):
            raise ValueError(f"invalid archived translation {task.key}")
        chosen[task.key] = final

    panels, candidates = packets(run.tasks, chosen, run.inputs.cases, run.inputs.config)
    bare = _receipts(root, list((root / "blind/wave-1/reviews").glob("*")), pin["bare"])
    batch = Wave(run.tasks, chosen, panels, candidates, _readings(run, bare, panels), replaced)
    review = scene_plan(run, batch)
    folder = root / pin["scene_directory"] / "receipts"
    extra = _receipts(root, list(folder.glob("*")), pin["scene"])
    return run, batch, review, _readings(run, extra, review.packets)
