"""Mask and adjudicate unresolved first-hop UI meanings after the two bare readings."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass

from ..acceptance.protocol import digest, encode, unique
from .dataset import Case, score_settings, settings
from .review import plain


@dataclass(frozen=True)
class ScenePacket:
    key: str
    prompt: str
    items: list[dict]
    ids: dict[str, str]
    controls: dict[str, str]


@dataclass(frozen=True)
class Review:
    rows: list[dict]
    by_task: dict[str, str]
    packets: list[ScenePacket]


def _view(case: Case, language: str, translation: str) -> dict[str, str]:
    # Construct the allowed fields explicitly. Never forward a receipt or a score row.
    return dict(
        english=case.source, language=language, scene=case.scene, translation=translation.strip()
    )


def prepare(rows: list[dict], records: dict, cases: dict[str, Case]) -> Review:
    """Group by meaning as well as text. Identical labels can fit different scenes."""
    cfg = score_settings()["scene"]
    control = cfg["control"]
    language = control["language"]
    same_label = cases[control["positive"]].references[language]
    items: dict[str, dict] = {}
    controls = {}
    for name, expected in (("positive", "fit"), ("negative", "miss")):
        view = _view(cases[control[name]], language, same_label)
        key = digest(encode(view))
        items[key] = view
        controls[key] = expected
    if len(controls) != 2 or not plain(same_label, cases):
        raise ValueError("invalid scene controls")

    by_task = {}
    for row in rows:
        if row["quality"] != "?":
            continue
        task = row["task"]
        case = cases[row["case"]]
        text = records[task]["answer"].strip()
        if row["error"] or len(case.slices) != 1 or not plain(text, cases):
            raise ValueError(f"invalid scene candidate for {task}")
        view = _view(case, row["language"], text)
        key = digest(encode(view))
        if key in controls:
            # A control may never resolve an experimental observation.
            continue
        if items.setdefault(key, view) != view or task in by_task:
            raise ValueError("duplicate task or scene key collision")
        by_task[task] = key

    seed = cfg["seed"]
    instruction = "\n".join(cfg["instruction"]) + "\n"
    size = settings()["judge"]["batch_size"] - len(controls)
    order = sorted(set(by_task.values()), key=lambda k: digest(seed + "/order/" + k))
    packets: list[ScenePacket] = []
    used: set[str] = set()
    for start in range(0, len(order), size):
        batch = order[start : start + size] + list(controls)
        batch.sort(key=lambda k: digest(seed + "/order/" + k))
        for turn in range(2):
            serial = len(packets)
            keys = reversed(batch) if turn else iter(batch)
            ids = {digest(f"{seed}/id/{serial}/{key}")[:10]: key for key in keys}
            if len(ids) != len(batch) or used.intersection(ids):
                raise ValueError("scene ID collision")
            used.update(ids)
            sent = [dict(id=alias, **items[key]) for alias, key in ids.items()]
            packets.append(
                ScenePacket(
                    f"reading-{serial + 1}", instruction + encode(sent), sent, ids, controls
                )
            )
    return Review(rows, by_task, packets)


def parse(packet: ScenePacket, reply: str) -> dict[str, dict]:
    rows = json.loads(reply, object_pairs_hook=unique)
    if not isinstance(rows, list) or len(rows) != len(packet.ids):
        raise ValueError("incomplete scene review")
    results = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"id", "verdict", "reason"}:
            raise ValueError("unexpected scene review fields")
        alias = row["id"]
        if not isinstance(alias, str) or alias not in packet.ids or packet.ids[alias] in results:
            raise ValueError("unknown or duplicate scene ID")
        if (
            row["verdict"] not in ("fit", "miss", "unsure")
            or not isinstance(row["reason"], str)
            or len(row["reason"]) > 450
            or not 1 <= len(row["reason"].split()) <= 32
        ):
            raise ValueError("invalid scene verdict or reason")
        results[packet.ids[alias]] = row
    if any(results[k]["verdict"] != v for k, v in packet.controls.items()):
        raise ValueError("scene review failed a hidden control")
    return {k: v for k, v in results.items() if k not in packet.controls}


def apply(review: Review, receipts: dict[str, dict]) -> tuple[list[dict], dict[str, list]]:
    """Resolve only baseline unknowns and preserve the original blind gates."""
    if receipts.keys() != {p.key for p in review.packets}:
        raise ValueError("missing or unexpected scene receipts")
    decisions: dict[str, list] = defaultdict(list)
    for packet in review.packets:
        record = receipts[packet.key]
        if record["error"] or record["prompt"] != packet.prompt:
            raise ValueError("failed or mismatched scene review")
        for candidate, decision in parse(packet, record["answer"]).items():
            decisions[candidate].append(decision)
    if decisions.keys() != set(review.by_task.values()) or any(
        len(pair) != 2 for pair in decisions.values()
    ):
        raise ValueError("expected two readings per scene candidate")

    result = []
    for row in review.rows:
        new = row.copy()
        key = review.by_task.get(row["task"])
        if key is not None:
            if row["quality"] != "?":
                raise ValueError("cannot replace a determinate score")
            new.update(scene_key=key, before=row["quality"], prior_basis=row["basis"])
            a, b = (v["verdict"] for v in decisions[key])
            eligible = (row["raw"], row["form"], row["extra"]) == ("1", "1", "0")
            if a == b == "miss" or (a == b == "fit" and eligible):
                mark = "1" if a == "fit" else "0"
                new.update(quality=mark, usable=mark, kept=mark, fit=mark, basis="scene-consensus")
                if mark == "0":
                    new["specific"] = "0"
        result.append(new)
    return result, dict(decisions)
