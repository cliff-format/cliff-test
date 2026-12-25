"""Pinned public inputs for the local external comparison. Keep all text local."""

from __future__ import annotations

import base64
import csv
import hashlib
import re
import tarfile
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from ..paths import CACHE_ROOT, CONFIG_ROOT, check_output_path
from .protocol import read, unique

LOCK = CONFIG_ROOT / "external-v1.json"
CACHE = CACHE_ROOT / "external-v1"
# A reference at one granularity must never be promoted to another.
DOMAINS = {
    "poetry": ("zh-CN", "poem", "PoetMT"),
    "verse": ("zh-CN", "source", "CCPM"),
    "classics": ("zh-CN", "chapter", "earth-online-guide"),
    "memes": ("zh-CN", "sense", "Meme-Translation-Bench"),
    "terms": ("en-US", "term", "AITD"),
    "medicine": ("en-US", "sentence", "ParaMed"),
    "abstracts": ("zh-CN", "source", "CSL"),
    "chat": ("en-US", "turn", "XDailyDialog"),
    "screen": ("en-US", "turn", "BMELD"),
    "game": ("en-US", "message", "Wesnoth"),
}


def check_bytes(name: str, spec: dict, data: bytes) -> None:
    if len(data) != spec["bytes"] or hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError(f"unverified external asset: {name}")


def download(spec: dict) -> bytes:
    import requests

    try:
        response = requests.get(spec["url"], timeout=90)
        response.raise_for_status()
        return response.content
    except requests.RequestException as exc:
        if "blob" not in spec:
            raise RuntimeError(f"cannot download {spec['url']}") from exc
    try:
        response = requests.get(spec["blob"], timeout=90)
        response.raise_for_status()
        return base64.b64decode(response.json()["content"])
    except requests.RequestException as exc:
        raise RuntimeError(f"cannot download {spec['blob']}") from exc


def assets(cache: Path, *, fetch: bool = False) -> None:
    lock = read(LOCK)
    if lock["version"] != "external/1" or len(lock["assets"]) != 20:
        raise ValueError("incomplete external source inventory")
    if fetch:
        check_output_path(cache)
        cache.mkdir(parents=True, exist_ok=True)
    for name, spec in lock["assets"].items():
        path = cache / name
        if path.parent != cache or path.is_symlink():
            raise ValueError("invalid cache path")
        if fetch and not path.exists():
            data = download(spec)
            check_bytes(name, spec, data)
            with path.open("xb") as out:
                out.write(data)
        else:
            check_bytes(name, spec, path.read_bytes())


@dataclass(frozen=True)
class Row:
    domain: str
    key: str
    source: str
    target: str | None = None
    cluster: str | None = None
    context: str | None = None
    annotation: dict | None = None


def lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig").splitlines()


def records(path: Path) -> Iterator[tuple[int, dict]]:
    import json

    for i, line in enumerate(lines(path), 1):
        yield i, json.loads(line, object_pairs_hook=unique)


def literature(cache: Path, exclusions: Counter) -> Iterator[Row]:
    for era in ("tang", "song", "yuan"):
        for i, r in records(cache / f"PoetMT-all_poems_{era}.jsonl"):
            if not (r.get("src") or "").strip():
                exclusions[f"poetry/{era}/missing-source"] += 1
                continue
            key = f"{era}-{i}"
            yield Row(
                "poetry", key, r["src"], r["ref"], key, f"{era} · {r['author']} · {r['title']}"
            )
    for i, r in records(cache / "CCPM-valid.jsonl"):
        answer = r["answer"]
        if type(answer) is not int or not 0 <= answer < len(r["choices"]):
            raise ValueError(f"invalid CCPM label at {i}")
        yield Row("verse", str(i), r["choices"][answer], annotation={"modern_zh": r["translation"]})
    for book in ("ddj", "zz", "sunzi"):
        for chapter in read(cache / f"earth-online-guide-data_{book}.json")["sections"]:
            key = f"{book}-{chapter['n']}"
            yield Row(
                "classics",
                key,
                "\n".join(chapter["zh"]),
                "\n".join(chapter["en"]),
                book,
                f"{book} · {chapter['title']}",
            )


def knowledge(cache: Path) -> Iterator[Row]:
    for _, r in records(cache / "meme-fixed.jsonl"):
        if not r["translation_references"]:
            raise ValueError("missing meme sense references")
        keys = (
            "term",
            "definition_id",
            "definition",
            "translation_references",
            "translation_references_0.5_score",
            "translation_references_0_score",
        )
        yield Row(
            "memes",
            str(r["sentence_id"]),
            r["original_text"],
            cluster=r["term_id"],
            context=r["text_type"],
            annotation={k: r[k] for k in keys},
        )
    terms = cache / "Artificial-Intelligence-Terminology-Database-data_All.md"
    for line in lines(terms)[4:]:
        key, en, zh, abbr, *_ = line.split("|")
        if not key.startswith("AITD-"):
            raise ValueError("invalid terminology record")
        yield Row("terms", key, en, zh, context=abbr or None)
    with tarfile.open(cache / "ParaMed-data_nejm-open-access.tar.gz", "r:gz") as tar:
        pair = []
        for lang in ("en", "zh"):
            member = tar.getmember(f"processed_data/open_access/open_access/nejm.test.{lang}")
            if not member.isfile() or (stream := tar.extractfile(member)) is None:
                raise ValueError("missing ParaMed test split")
            pair.append(stream.read().decode("utf-8-sig").splitlines())
        for i, (src, ref) in enumerate(zip(pair[0], pair[1], strict=True), 1):
            yield Row("medicine", str(i), src, ref)
    for i, line in enumerate(lines(cache / "CSL-benchmark_ts_test.tsv"), 1):
        task, abstract, _title = line.split("\t")
        if task != "to title":
            raise ValueError("unexpected CSL task")
        yield Row("abstracts", str(i), abstract)


def conversation(key: str, en: str, zh: str) -> Iterator[Row]:
    def unpack(line: str) -> tuple[list[str], list[str]]:
        text, topic, actions, emotions = line.split("\t")
        *turns, tail = text.split("__eou__")
        if (
            tail.strip()
            or len(turns) != len(actions.split())
            or len(turns) != len(emotions.split())
        ):
            raise ValueError(f"invalid turn boundary in {key}")
        return [s.strip() for s in turns], [topic, actions, emotions]

    src, tags = unpack(en)
    ref, other = unpack(zh)
    if tags != other:
        raise ValueError(f"misaligned dialogue {key}")
    for i, (s, t) in enumerate(zip(src, ref, strict=True), 1):
        yield Row("chat", f"{key}-{i}", s, t, key, f"Turn {i}")


def dialogues(cache: Path, exclusions: Counter) -> Iterator[Row]:
    import polib

    en, zh = (lines(cache / f"XDailyDialog-data_{k}_test_human.txt") for k in ("en", "zh"))
    for i, (a, b) in enumerate(zip(en, zh, strict=True), 1):
        yield from conversation(str(i), a, b)
    with (cache / "CPCC-BMELD_data_test_sent_emo.csv").open(encoding="gb18030", newline="") as f:
        for r in csv.DictReader(f):
            key = r["Dialogue_ID"]
            yield Row(
                "screen",
                f"{key}-{r['Utterance_ID']}",
                r["Utterance"],
                r["Target"],
                key,
                r["Speaker"],
                {"season": r["Season"], "episode": r["Episode"]},
            )
    for campaign in ("did", "ei", "httt", "low", "nr", "utbs"):
        path = cache / f"wesnoth-po_wesnoth-{campaign}_zh_CN.po"
        for i, entry in enumerate(polib.pofile(str(path), encoding="utf-8"), 1):
            if "[message]" not in entry.comment:
                exclusions["game/not-message"] += 1
            elif entry.msgid_plural or not entry.translated():
                exclusions["game/plural-or-not-translated"] += 1
            else:
                scene = entry.occurrences[0][0]
                match = re.search(r"\[message\]: (?:speaker|id)=([^\n]+)", entry.comment)
                yield Row(
                    "game",
                    f"{campaign}-{i}",
                    entry.msgid,
                    entry.msgstr,
                    f"{campaign}/{scene}",
                    match[1] if match else None,
                    {"locations": entry.occurrences},
                )


def load(cache: Path) -> tuple[list[Row], Counter]:
    assets(cache)
    exclusions: Counter = Counter()
    rows = [*literature(cache, exclusions), *knowledge(cache), *dialogues(cache, exclusions)]
    seen = set()
    for r in rows:
        key = (r.domain, r.key)
        paired = DOMAINS[r.domain][1] not in {"source", "sense"}
        if key in seen or not r.source.strip() or paired != bool((r.target or "").strip()):
            raise ValueError(f"duplicate, empty or mislabeled row: {key}")
        seen.add(key)
    if {r.domain for r in rows} != set(DOMAINS):
        raise ValueError("incomplete external corpus")
    return rows, exclusions


def packets(rows: list[Row]) -> Iterator[list[Row]]:
    """Keep works and conversations intact. Synthetic batches are not sampling units."""
    groups: dict[tuple[str, str | None], list[Row]] = defaultdict(list)
    for row in rows:
        group = row.key if row.domain in {"poetry", "abstracts", "classics"} else row.cluster
        groups[(row.domain, group)].append(row)
    for (domain, _), group_rows in groups.items():
        size = len(group_rows) if domain in {"chat", "screen"} else 20
        for start in range(0, len(group_rows), size):
            yield group_rows[start : start + size]
