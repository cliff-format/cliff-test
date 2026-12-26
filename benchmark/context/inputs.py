"""Render isolated translation inputs and require strict semantic round trips."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from pathlib import Path

from ..acceptance.cache import token_tables
from ..acceptance.protocol import digest, encode
from ..formats.parse import parse_back
from ..formats.render import render
from ..metrics.tokens import TiktokenTokenizer
from ..paths import ensure_cliff_format
from .dataset import EN, LANGUAGES, Case, load, settings
from .schedule import Task, schedule


def _validate(body: str, task: Task, expected: dict, locations: tuple[str, ...]) -> None:
    check = parse_back(body, task.fmt, read_mode="strict")
    if not check.ok or check.document is None or check.repairs or check.extra_documents:
        raise ValueError(f"cannot read {task.key}: {check.error}")
    doc = check.document
    ((group, entry),) = doc.entries()
    actual = doc.resolve(group, entry)
    if (
        (group.path, entry.id) != ("g", "u")
        or doc.header.target_language != task.tgt
        or (task.fmt != "po" and doc.header.source_language != task.src)
        or any(actual[k] != value for k, value in expected.items())
        or tuple(entry.reference or ()) != locations
    ):
        raise ValueError(f"changed fields in {task.key}")
    scene = expected["context"]
    if task.fmt == "po":
        import polib

        (item,) = polib.pofile(body)
        notes = [scene] if scene else []
        notes.extend(
            [
                f"cliff:type: {expected['type']}",
                f"cliff:emotion: {expected['emotion'][0]}",
                "cliff:status: initial",
            ]
        )
        if (
            item.msgctxt != "g.u"
            or item.msgid != expected["source"]
            or item.msgstr
            or item.comment.splitlines() != notes
            or item.occurrences != [(path, "") for path in locations]
        ):
            raise ValueError(f"changed PO annotations in {task.key}")
    else:
        scope = (None, scene) if task.layout.startswith("E") else (scene, None)
        if (group.context, entry.context) != scope:
            raise ValueError(f"changed context placement in {task.key}")


def resource(task: Task, case: Case, source: str) -> str:
    """Create both CLIFF layouts from one serialization, moving exactly one line."""
    ensure_cliff_format()
    import cliff_format as cf

    if not source.strip() or task.src == task.tgt:
        raise ValueError(f"invalid translation input for {task.key}")
    emotion = "neutral" if case.kind == "dialogue" else "objective"
    scene = case.scene if task.arm == "N" else None
    context = f"context: {encode(scene)}\n" if scene else ""
    doc = cf.parse(
        f"CLIFF 1.2\nnamespace: t\nclan: t\nsource-language: {task.src}\n"
        f"target-language: {task.tgt}\n\n[g]\ntype: {case.kind}\nemotion: [{emotion}]\n"
        f"{context}\n<u>\nsource: {encode(source)}\nstatus: initial\n",
        tolerant=False,
    )
    # Position controls retain all UI source locations. Relay uses its original
    # single-entry projection, which holds paths and original keys out of all arms.
    locations = case.locations if task.layout else ()
    ((_, entry),) = doc.entries()
    entry.reference = list(locations)
    if any(issue.conflict for issue in cf.validate_document(doc)):
        raise ValueError(f"invalid input document for {task.key}")
    body = render(doc, task.fmt, arm="context")
    if task.layout.startswith("E"):
        if not context or body.count(context) != 1 or body.count("<u>\n") != 1:
            raise ValueError("expected a single group context and entry")
        body = body.replace(context, "").replace("<u>\n", "<u>\n" + context)
    expected = dict(
        source=source,
        target=None,
        context=scene,
        status="initial",
        type=case.kind,
        emotion=[emotion],
    )
    _validate(body, task, expected, locations)
    return body


def prompt(config: dict, task: Task, case: Case, source: str) -> str:
    names = config["language_names"]
    instructions = config["instructions"]
    prefix = instructions["translate"].format(
        source=names[task.src], target=names[task.tgt], tag=task.tgt
    )
    if task.layout.endswith("M"):
        prefix += instructions["reminder"]
    elif task.layout.endswith("R"):
        prefix += instructions["scope"]
    if task.arm == "S":
        prefix += encode({"context": case.scene}) + "\n"
    text = prefix + resource(task, case, source)
    if text.count(case.scene) != int(task.arm != "B"):
        raise ValueError(f"unexpected scene exposure in {task.key}")
    return text


@dataclass
class Inputs:
    config: dict
    cases: dict[str, Case]
    tokenizer: TiktokenTokenizer
    direct: dict[str, str]
    audit: dict

    def request(self, task: Task, previous: str | None = None) -> str:
        if task.parent is None:
            if previous is not None:
                raise ValueError("first hop cannot use a previous translation")
            return self.direct[_key(task)]
        if previous is None:
            raise ValueError(f"missing answer for {task.parent}")
        return prompt(self.config, task, self.cases[task.cases[0]], previous.strip())


def _key(task: Task) -> str:
    if task.layout:
        return f"{task.cases[0]}/{task.first}/{task.layout}"
    return task.key.removeprefix("d1-")


def prepare(folder: Path, profile: str, *, audit_sdk: bool = False) -> Inputs:
    """Verify the complete input family before reserving an execution slot."""
    config = settings()
    token_tables(config["tokenizer"])
    tokenizer = TiktokenTokenizer(config["tokenizer"])
    position = profile != "relay"
    native: dict = {}
    cases = load(folder, position=position, raw=native if audit_sdk else None)
    direct = {}
    if position:
        for cid, lang, layout in product(cases, LANGUAGES, config["conditions"]):
            fmt = "po" if layout == "P0" else "cliff"
            task = Task(cid, (cid,), fmt, "N", EN, lang, lang, layout=layout)
            direct[_key(task)] = prompt(config, task, cases[cid], cases[cid].source)
        for cid, tag in product(cases, LANGUAGES):
            counts = [
                tokenizer.count(direct[f"{cid}/{tag}/{c}"])
                for c in ("G0", "E0", "GM", "EM", "GR", "ER")
            ]
            if counts != [counts[0]] * 2 + [counts[0] + 27] * 4:
                raise ValueError("unbalanced scope controls")
    tasks = schedule(profile)
    first = [task for task in tasks if task.parent is None]
    if not position:
        for task in first:
            case = cases[task.cases[0]]
            direct[_key(task)] = prompt(config, task, case, case.source)
    family = "position" if position else "relay"
    hashes = {key: digest(text) for key, text in direct.items()}
    if (
        len(set(hashes.values())) != len(hashes)
        or digest(encode(hashes)) != config["prompt_sha256"][family]
        or sum(tokenizer.count(direct[_key(t)]) for t in first)
        != config["profiles"][profile]["local_tokens"]
    ):
        raise ValueError(f"{family} prompt or token count drift")
    return Inputs(
        config,
        cases,
        tokenizer,
        direct,
        {
            "scenes": len(cases),
            "distinct_inputs": len(direct),
            "raw_sdk": native,
        },
    )
