"""Load the context study from verified local sources. Keep references private."""

from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from ..acceptance.external_data import check_bytes, download
from ..acceptance.protocol import digest, encode, read
from ..paths import CACHE_ROOT, CONFIG_ROOT, DATASETS_ROOT, check_output_path, ensure_cliff_format

DATA = DATASETS_ROOT / "context-v1"
CACHE = CACHE_ROOT / "context-v1"
CONFIG = CONFIG_ROOT / "context-v1.json"
LOCK = "5d69ac36db4e91f07b70eca5d629b2b538a2a92d36c51c9c6f8173e1ef7310d8"
SCORE_CONFIG = CONFIG_ROOT / "context-score-v2.json"
SCORE_LOCK = "82a07993021491d353ab82fefd8b8845283ffb80e7f2239d84aac3ba347ca9b9"
LANGUAGES = ("zh-CN", "ja-JP", "de-DE")
EN = "en-US"


def settings() -> dict:
    config = read(CONFIG)
    if digest(encode(config)) != LOCK:
        raise ValueError("context/1 configuration changed")
    return config


def manifest(name: str) -> dict:
    expected = settings()["dataset"][name]
    data = read(DATA / f"{name}.json")
    if digest(encode(data)) != expected:
        raise ValueError(f"context/1 {name} manifest changed")
    return data


def score_settings() -> dict:
    """Version the scoring stage separately so existing input receipts still replay."""
    policy = read(SCORE_CONFIG)
    if digest(encode(policy)) != SCORE_LOCK or policy["input_sha256"] != LOCK:
        raise ValueError("context-score/2 configuration changed")
    return policy


def selections(position: bool) -> dict:
    cases = manifest("cases")
    if not position:
        return cases
    selection = read(DATA / "focused.json")
    policy = score_settings()
    if (
        digest(encode(selection)) != policy["dataset_sha256"]
        or selection["version"] != policy["dataset"]
        or tuple(selection["targets"]) != LANGUAGES
    ):
        raise ValueError("focused UI selection changed")
    result = {cid: cases[cid] for cid in selection["cases"]}
    for cid, row in result.items():
        source = selection["sources"][cid[:2]]
        if row["domain"] != "ui" or row["source_sha256"] != digest(source):
            raise ValueError(f"unexpected focused source for {cid}")
    return result


def inventory(position: bool) -> dict:
    names: set[str] = set()
    for row in selections(position).values():
        names.update(spec["file"] for spec in row["translations"].values())
        if "script" in row:
            names.add(row["script"]["file"])
        if "original" in row:
            names.add(row["original"])
    assets = manifest("sources")
    if not position and names != assets.keys():
        raise ValueError("unreferenced or missing source")
    return {key: assets[key] for key in sorted(names)}


def verify_assets(folder: Path, position: bool, *, fetch: bool = False) -> None:
    if fetch:
        check_output_path(folder)
        folder.mkdir(parents=True, exist_ok=True)
    for name, spec in inventory(position).items():
        path = folder / name
        if path.parent != folder or path.is_symlink():
            raise ValueError(f"invalid context asset path: {name}")
        if fetch and not path.exists():
            data = download(spec)
            check_bytes(name, spec, data)
            with path.open("xb") as stream:
                stream.write(data)
        else:
            check_bytes(name, spec, path.read_bytes())


@dataclass(frozen=True)
class Case:
    id: str
    source: str
    scene: str
    kind: str
    domain: str
    genre: str
    slices: tuple[str, ...]
    focus: int
    references: dict[str, str]
    locations: tuple[str, ...] = ()


def slices(source: str, cuts: list[int]) -> tuple[str, ...]:
    """Split on zero-based word offsets without dropping spaces or punctuation."""
    offsets = [match.start() for match in re.finditer(r"\S+", source)]
    if cuts != sorted(set(cuts)) or any(not 0 < i < len(offsets) for i in cuts):
        raise ValueError("invalid source segmentation")
    marks = [0, *(offsets[i] for i in cuts), len(source)]
    return tuple(source[i:j] for i, j in zip(marks[:-1], marks[1:], strict=True))


def article(folder: Path, row: dict) -> str:
    path = folder / row["original"]
    if path.suffix == ".xml":
        para = ET.parse(path).findall("./body//p")[row["paragraph"] - 1]
        text = " ".join("".join(para.itertext()).split())
        return re.split(r"(?<=\.)\s+", text)[row["sentence"] - 1]
    page = str(row["page"])
    try:
        content = subprocess.check_output(
            ["pdftotext", "-f", page, "-l", page, "-enc", "UTF-8", str(path), "-"]
        )
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"pdftotext is required to read {path.name}") from exc
    words = content.decode("utf-8").split()
    width = row["words"]
    matches = [" ".join(words[i : i + width]) for i in range(len(words) - width + 1)]
    (sentence,) = [s for s in matches if digest(s) == row["source_sha256"]]
    return sentence


def _story(folder: Path, name: str, page: int) -> str:
    return (folder / name).read_text("utf-8-sig").split("##")[page].strip()


def _catalog(folder: Path, name: str, wanted: set[tuple], raw: dict | None) -> dict:
    """Match by original context and source, even when the SDK renames IDs."""
    import polib

    path = folder / name
    selected = {}
    for entry in polib.pofile(str(path)):
        if entry.obsolete:
            continue
        key = (entry.msgctxt, digest(entry.msgid))
        if key not in wanted:
            continue
        if key in selected or entry.fuzzy or entry.msgid_plural or not entry.translated():
            raise ValueError(f"ambiguous or unusable entry in {name} at {entry.linenum}")
        selected[key] = entry
    if selected.keys() != wanted:
        raise ValueError(f"missing original PO key in {name}")
    if raw is not None:
        ensure_cliff_format()
        import cliff_format as cf

        exported = cf.to_po(cf.from_po(path.read_text("utf-8-sig")))
        keys = Counter((e.msgctxt, e.msgid, e.msgstr) for e in polib.pofile(exported))
        raw[name] = {
            "tested": len(selected),
            "preserved": sum(keys[e.msgctxt, e.msgid, e.msgstr] == 1 for e in selected.values()),
        }
    return selected


def _po_case(row: dict, catalogs: dict, folder: Path) -> tuple[str, dict, tuple[str, ...]]:
    key = row["msgctxt"], row["source_sha256"]
    refs = {}
    paths = set()
    words = set()
    for lang, target in row["translations"].items():
        entry = catalogs[target["file"]][key]
        words.add(entry.msgid)
        if entry.linenum != target["line"] or not entry.msgstr.strip():
            raise ValueError(f"changed entry in {target['file']}")
        if row.get("message", "") not in entry.comment:
            raise ValueError(f"changed game context in {target['file']}")
        if row["domain"] == "ui":
            if (
                entry.comment
                or entry.tcomment
                or entry.flags
                or entry.previous_msgctxt
                or entry.previous_msgid
                or any(n for _, n in entry.occurrences)
            ):
                raise ValueError("unmapped UI annotation")
            paths.add(tuple(f for f, _ in entry.occurrences))
        refs[lang] = entry.msgstr
    (word,) = words
    if "script" in row:
        script = row["script"]
        lines = (folder / script["file"]).read_text("utf-8-sig").splitlines()
        if f'"{word}"' not in lines[script["line"] - 1]:
            raise ValueError(f"wrong dialogue line in {script['file']}")
    if len(paths) > 1 or ("path" in row and row["path"] not in next(iter(paths), ())):
        raise ValueError("source locations differ across translations")
    return word, refs, next(iter(paths), ())


def load(folder: Path, *, position: bool, raw: dict | None = None) -> dict[str, Case]:
    """Read English and target texts only after checking all selected files."""
    verify_assets(folder, position)
    rows = selections(position)
    wanted: dict[str, set] = defaultdict(set)
    for spec in rows.values():
        if "msgctxt" in spec:
            for target in spec["translations"].values():
                wanted[target["file"]].add((spec["msgctxt"], spec["source_sha256"]))
    catalogs = {name: _catalog(folder, name, keys, raw) for name, keys in wanted.items()}
    cases = {}
    for cid, row in rows.items():
        targets = row["translations"]
        if set(targets) != set(LANGUAGES):
            raise ValueError(f"missing reference locator for {cid}")
        locations: tuple[str, ...] = ()
        if "msgctxt" in row:
            source, refs, locations = _po_case(row, catalogs, folder)
        elif row["domain"] == "literature":
            source = _story(folder, row["original"], row["page"])
            refs = {k: _story(folder, v["file"], row["page"]) for k, v in targets.items()}
        else:
            # Published translations may merge sentences. A page is not a sentence label.
            source, refs = article(folder, row), {}
        if digest(source) != row["source_sha256"] or len(source.split()) != row["words"]:
            raise ValueError(f"English source mismatch: {cid}")
        if any(digest(text) != targets[tag]["sha256"] for tag, text in refs.items()):
            raise ValueError(f"reference mismatch: {cid}")
        units = slices(source, row["split_before"])
        if not 0 <= row["focus"] < len(units):
            raise ValueError(f"invalid sense index: {cid}")
        cases[cid] = Case(
            cid,
            source,
            row["scene"],
            row["type"],
            row["domain"],
            row["genre"],
            units,
            row["focus"],
            refs,
            locations,
        )
    if any(c.source != cases[c.id[:2] + "a"].source for c in cases.values()):
        raise ValueError("source changed across scenes")
    if len({c.source for c in cases.values()}) != (6 if position else 24):
        raise ValueError("unexpected number of distinct English sources")
    for link in manifest("senses")["antecedents"]:
        cid, lang = link["case"], link["language"]
        if cid not in cases:
            continue
        spec = rows[cid]
        page = link["previous_page"]
        if (
            link["focus"] != cases[cid].focus
            or link["previous_english"] not in _story(folder, spec["original"], page)
            or link["previous_target"]
            not in _story(folder, spec["translations"][lang]["file"], page)
            or link["current_target"] not in cases[cid].references[lang]
        ):
            raise ValueError(f"missing antecedent evidence for {cid} in {lang}")
    return cases
