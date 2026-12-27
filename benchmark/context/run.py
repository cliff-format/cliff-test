"""Append-only evidence for context translations and masked reviews."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from importlib.metadata import version
from pathlib import Path

from ..acceptance import transport
from ..acceptance.protocol import digest, encode, read, write
from ..paths import check_output_path, pycliff_version
from . import scene
from .dataset import LOCK, SCORE_LOCK, score_settings
from .inputs import Inputs, prepare
from .review import Packet, packets, parse, plain
from .schedule import Task, describe, schedule
from .session import Session, commands, exclusive
from .statistics import valid_meter


@dataclass
class Wave:
    tasks: list[Task]
    translations: dict
    panels: list[Packet]
    candidates: dict[str, str]
    judges: dict = field(default_factory=dict)
    replaced: dict = field(default_factory=dict)


@dataclass
class Run:
    root: Path
    inputs: Inputs
    tasks: list[Task]
    setup: dict

    @property
    def binding(self) -> str:
        return digest(encode(self.setup))

    def batch(self, wave: int) -> list[Task]:
        batch = [task for task in self.tasks if task.wave == wave]
        if not batch:
            raise ValueError(f"invalid wave {wave}")
        return batch


def _setup(profile: str, inputs: Inputs, cli: str, audit: dict) -> dict:
    setup = {
        "plan": describe(profile),
        "lock": LOCK,
        "preflight_sha256": digest(encode(audit)),
        "cli": cli,
        "commands": commands(inputs.config),
        "sdk": pycliff_version(),
        "polib": version("polib"),
        "tiktoken": version("tiktoken"),
    }
    if profile == "focused":
        setup["score_sha256"] = SCORE_LOCK
    return setup


def reopen(root: Path, cache: Path) -> Run:
    setup = read(root / "plan.json")
    profile = setup["plan"]["profile"]
    inputs = prepare(cache, profile)
    audit = read(root / "preflight.json")
    expected = _setup(profile, inputs, setup["cli"], audit)
    if "score_sha256" not in setup:
        # Input-only archives predate the separate scoring manifest.
        expected.pop("score_sha256", None)
    if setup != expected:
        raise ValueError("run configuration, schedule or dependencies changed")
    return Run(root, inputs, schedule(profile), setup)


def _issue(inputs: Inputs, result: dict, panel: Packet | scene.ScenePacket | None) -> str | None:
    if result["error"]:
        return result["error"]
    if not valid_meter(result["usage"]):
        return "invalid-meter"
    if panel is None:
        return None if plain(result["answer"], inputs.cases) else "invalid-translation"
    try:
        if isinstance(panel, scene.ScenePacket):
            scene.parse(panel, result["answer"])
        else:
            parse(panel, result["answer"])
    except ValueError:
        return "invalid-review"
    return None


def _slot(
    run: Run,
    folder: Path,
    key: str,
    text: str,
    session: Session | None,
    panel: Packet | scene.ScenePacket | None = None,
) -> dict:
    path = folder / (key + ".json")
    role = "judge" if panel else "translation"
    tokens = run.inputs.tokenizer.count(text)
    if panel and tokens >= 12000:
        raise ValueError("oversized review packet")
    if path.is_symlink():
        raise ValueError(f"invalid slot path {key}")
    if not path.exists() and session is not None:
        folder.mkdir(parents=True, exist_ok=True)
        with session.attempt(path, role, text) as (stream, result):
            result["error"] = _issue(run.inputs, result, panel)
            row = dict(
                plan_hash=run.binding, key=key, prompt=text, prompt_tokens=tokens, jobs=1, **result
            )
            stream.write(encode({"record": row, "sha256": digest(encode(row))}) + "\n")
        print(key, result["error"] or "received", flush=True)
        if result["error"]:
            session.paused = True
            raise RuntimeError(f"paused on {key}: {result['error']}. The attempt is recorded.")
    record = transport.checked(path, run.binding, key, text)
    if (
        record["prompt_tokens"] != tokens
        or record["jobs"] != 1
        or (not record["error"] and record["events"].count("agent_message") != 1)
        or _issue(run.inputs, record, panel) != record["error"]
    ):
        raise ValueError(f"invalid receipt {key}")
    return record


def _prefix(folder: Path, keys: list[str]) -> set[str]:
    names = {f.name for f in folder.iterdir()} if folder.exists() else set()
    if names != {k + ".json" for k in keys[: len(names)]}:
        raise ValueError(f"missing or unexpected slots in {folder}")
    return names


def translations(
    run: Run, wave: int, session: Session | None = None, *, retry_interrupted: bool = False
) -> Wave:
    tasks = run.batch(wave)
    folder = run.root / f"wave-{wave}" / "translations"
    # A blocked descendant has no physical receipt. Skip it when checking the prefix.
    remaining = {p.name for p in folder.iterdir()} if folder.exists() else set()
    focused = run.setup.get("plan", {}).get("profile") == "focused"
    retries = folder.parent / "replacements"
    pending = {p.name for p in retries.iterdir()} if retries.exists() else set()
    if pending - remaining or (not focused and (pending or retry_interrupted)):
        raise ValueError("unexpected replacement or unsupported profile")
    replaced = {}
    records: dict[str, dict] = {}
    for task in tasks:
        parent = records[task.parent] if task.parent else None
        if parent and parent["error"]:
            records[task.key] = dict(error="blocked-parent", answer="", usage={})
            continue
        if task.key + ".json" not in remaining and remaining:
            raise ValueError(f"missing slot before later receipts: {task.key}")
        if session and session.remaining == 0:
            break
        text = run.inputs.request(task, parent["answer"] if parent else None)
        record = _slot(run, folder, task.key, text, session)
        if focused and record["error"] == "limit-or-reconnect":
            if task.key + ".json" not in pending and not retry_interrupted:
                raise ValueError(f"interrupted {task.key}: inspect before --retry-interrupted")
            replaced[task.key] = record
            setup = dict(run.setup, supersedes=digest(encode(record)))
            record = _slot(replace(run, setup=setup), retries, task.key, text, session)
            if record["error"]:
                raise ValueError(f"unsuccessful replacement of {task.key}")
            pending.discard(task.key + ".json")
        elif task.key + ".json" in pending:
            raise ValueError("cannot replace a completed or unqualified translation")
        records[task.key] = record
        remaining.discard(task.key + ".json")
    if remaining:
        raise ValueError("unexpected translation receipts")
    if len(records) != len(tasks):
        return Wave(tasks, records, [], {})
    panels, candidates = packets(tasks, records, run.inputs.cases, run.inputs.config)
    return Wave(tasks, records, panels, candidates, replaced=replaced)


def reviews(run: Run, wave: int, batch: Wave, session: Session | None = None) -> None:
    folder = run.root / f"wave-{wave}" / "reviews"
    _prefix(folder, [p.key for p in batch.panels])
    for packet in batch.panels:
        if session and session.remaining == 0:
            break
        batch.judges[packet.key] = _slot(run, folder, packet.key, packet.prompt, session, packet)
        if batch.judges[packet.key]["error"] and run.setup["plan"]["profile"] == "focused":
            raise ValueError(f"failed masked reading {packet.key}")


def completed(run: Run, wave: int) -> Wave:
    batch = translations(run, wave)
    reviews(run, wave, batch)
    return batch


def scene_plan(run: Run, batch: Wave) -> scene.Review:
    from .report import score
    from .scoring import Evidence

    if run.setup["plan"]["profile"] != "focused":
        raise ValueError("scene adjudication requires the focused profile")
    if any(record["error"] for record in batch.judges.values()):
        raise ValueError("failed initial review")
    fees = run.inputs.config["scoring"]["standard_credits_per_million"]
    rows = score(batch, Evidence(run.inputs.cases), fees["translation"], {}, {})
    return scene.prepare(rows, batch.translations, run.inputs.cases)


def scene_receipts(
    run: Run, batch: Wave, review: scene.Review, session: Session | None = None
) -> dict:
    """Bind scene readings to the original calls, both bare readings and scoring version."""
    folder = run.root / "wave-1" / "scenes"
    _prefix(folder, [p.key for p in review.packets])
    evidence = digest(encode([batch.translations, batch.replaced, batch.judges]))
    bound = replace(run, setup=dict(parent=run.binding, scoring=SCORE_LOCK, evidence=evidence))
    receipts = {}
    for p in review.packets:
        if session and session.remaining == 0:
            break
        receipts[p.key] = _slot(bound, folder, p.key, p.prompt, session, p)
        if receipts[p.key]["error"]:
            raise ValueError(f"failed scene reading {p.key}")
    return receipts


def collect(
    root: Path,
    cache: Path,
    profile: str | None,
    wave: int,
    calls: int,
    limit: int | None,
    *,
    with_scene: bool = False,
    retry_interrupted: bool = False,
) -> int:
    """Only this function can authenticate. Judge budgets depend on the recorded answers."""
    check_output_path(root)
    if calls < 1 or (limit is not None and limit < 1):
        raise ValueError("expected a positive call count and limit")
    if (with_scene and profile is not None) or (retry_interrupted and profile != "focused"):
        raise ValueError("invalid collection phase")
    review = None
    with exclusive() as stream:
        if profile is not None:
            tasks = schedule(profile)
            expected = sum(t.wave == wave for t in tasks)
            if calls != expected:
                raise ValueError(f"expected {expected} translation calls in wave {wave}")
            if (root / "plan.json").is_file():
                run = reopen(root, cache)
                if run.setup["plan"]["profile"] != profile:
                    raise ValueError("profile changed")
            else:
                if root.exists() or wave != 1:
                    raise ValueError("start at wave 1 with a new run directory")
                inputs = prepare(cache, profile, audit_sdk=True)
                run = Run(root, inputs, tasks, {})
            if wave > 1:
                completed(run, wave - 1)
        else:
            run = reopen(root, cache)
            batch = translations(run, wave)
            if with_scene:
                reviews(run, wave, batch)
                review = scene_plan(run, batch)
            expected = len(review.packets) if review else len(batch.panels)
            if calls != expected:
                raise ValueError(f"expected {expected} review calls in wave {wave}")
        executable, cli = transport.login()
        if not run.setup:
            run.setup = _setup(profile or "", run.inputs, cli, run.inputs.audit)
            root.mkdir(parents=True)
            write(root / "plan.json", run.setup)
            write(root / "preflight.json", run.inputs.audit)
        if run.setup["cli"] != cli:
            raise ValueError("Codex CLI changed since collection began")
        session = Session(stream, executable, run.inputs.config, limit)
        if run.setup["plan"]["profile"] == "focused":
            session.spacing = score_settings()["spacing"]
        if profile is not None:
            result = translations(run, wave, session, retry_interrupted=retry_interrupted)
            print(f"{len(result.translations)}/{len(result.tasks)} translation slots accounted for")
            if len(result.translations) == len(result.tasks):
                print(f"Review calls required: {len(result.panels)}")
        elif review is not None:
            records = scene_receipts(run, batch, review, session)
            print(f"{len(records)}/{len(review.packets)} scene readings accounted for")
        else:
            reviews(run, wave, batch, session)
            print(f"{len(batch.judges)}/{len(batch.panels)} review slots accounted for")
    return 0
