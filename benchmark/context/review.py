"""Prepare two masked readings of each distinct candidate and validate both replies."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..acceptance.protocol import digest, encode, unique
from .dataset import Case
from .schedule import Task

_METADATA = re.compile(
    r"\bCLIFF\b|JSON-CLIFF|\bmsg(?:ctxt|id|str)\b|^\s*(?:#[.:]|[\[{}]|\x60{3}|<u>)|"
    r"(?:context|target-language|source-language|source|target|emotion|status|namespace|"
    r'clan|spec-version)["\s]*[:=]|^Translation\s*:|^Here is the translation|^Translated text:',
    re.I | re.M,
)


def plain(text: str, cases: dict[str, Case]) -> bool:
    """Reject a resource or copied scene before forwarding a translation."""
    # Bracketed key names occur as complete localized labels in the UI catalogs.
    if re.fullmatch(r"\[(?:Home|Del|Delete|Entf)\]", text.strip(), re.I):
        return True
    if not text.strip() or len(text) > 2800 or _METADATA.search(text):
        return False
    body = " ".join(text.casefold().split())
    return not any(
        " ".join(c.scene.casefold().split()) in body
        or any(path.casefold() in body for path in c.locations)
        for c in cases.values()
    )


@dataclass(frozen=True)
class Packet:
    key: str
    prompt: str
    ids: dict[str, str]
    lengths: dict[str, int]
    items: list[dict]


def packets(
    tasks: list[Task], records: dict, cases: dict[str, Case], config: dict
) -> tuple[list[Packet], dict[str, str]]:
    """Only the ID, English slices, target language and plain text leave the process."""
    items: dict[str, dict] = {}
    by_task = {}
    for task in tasks:
        record = records[task.key]
        if record["error"]:
            continue
        case = cases[task.cases[0]]
        text = record["answer"].strip()
        if not plain(text, cases):
            raise ValueError(f"unsafe translation in {task.key}")
        key = digest(encode([case.source, task.tgt, text]))[:24]
        item = dict(english=case.slices, language=task.tgt, translation=text)
        if items.setdefault(key, item) != item:
            raise ValueError("candidate ID collision")
        by_task[task.key] = key

    result = []
    used: set[str] = set()
    order = sorted(items, key=lambda k: digest("plan/v3/1226:blind" + k))
    size = config["judge"]["batch_size"]
    instruction = "\n".join(config["instructions"]["review"]) + "\n"
    for start in range(0, len(order), size):
        batch = order[start : start + size]
        for turn in range(config["judge"]["passes"]):
            pack = []
            ids = {}
            lengths = {}
            for key in batch if turn == 0 else reversed(batch):
                code = digest(f"independent/v3/1226:blind:{turn}:{key}")[:8]
                if code in used:
                    raise ValueError("review ID collision")
                used.add(code)
                ids[code] = key
                lengths[code] = len(items[key]["english"])
                pack.append(dict(id=code, **items[key]))
            name = f"blind-{start // size + 1:03}-{turn}"
            result.append(Packet(name, instruction + encode(pack), ids, lengths, pack))
    return result, by_task


def parse(packet: Packet, reply: str) -> dict[str, dict]:
    rows = json.loads(reply, object_pairs_hook=unique)
    if not isinstance(rows, list) or len(rows) != len(packet.ids):
        raise ValueError(f"incomplete review for {packet.key}")
    parsed: dict[str, dict] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "id",
            "gloss",
            "kept",
            "form",
            "extra",
            "note",
        }:
            raise ValueError("unexpected review fields")
        code = row["id"]
        if not isinstance(code, str) or code not in packet.ids or packet.ids[code] in parsed:
            raise ValueError("unknown or duplicate review ID")
        if (
            not isinstance(row["kept"], str)
            or len(row["kept"]) != packet.lengths[code]
            or set(row["kept"]) - set("01?")
            or row["form"] not in ("ok", "minor", "major", "?")
            or type(row["extra"]) not in (int, str)
            or str(row["extra"]) not in ("0", "1", "?")
            or not isinstance(row["gloss"], str)
            or not row["gloss"].strip()
            or not isinstance(row["note"], str)
        ):
            raise ValueError(f"invalid judgment for {code}")
        parsed[packet.ids[code]] = {**row, "extra": str(row["extra"])}
    return parsed
