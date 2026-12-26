"""Reconstruct versioned schedules without loading translations or contacting a model."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass

from ..acceptance.protocol import digest, encode
from .dataset import EN, LANGUAGES, selections, settings

PROFILES = ("add", "balanced", "focused", "relay")
FORMATS = ("cliff", "po", "json-cliff")
ARMS = ("B", "N", "S")
ROUTES = {
    "direct": ("d1",),
    "cross": ("d1", "x2", "x3", "x4"),
    "same": ("d1", "r2", "r3", "r4", "r5", "r6"),
}
STAGES = tuple(dict.fromkeys(stage for route in ROUTES.values() for stage in route))


@dataclass(frozen=True)
class Task:
    key: str
    cases: tuple[str, ...]
    fmt: str
    arm: str
    src: str
    tgt: str
    first: str
    wave: int = 1
    stage: str = "d1"
    parent: str | None = None
    repeat: int = 1
    layout: str = ""

    @property
    def condition(self) -> str:
        return self.layout or f"{self.fmt}/{self.arm}"


def _positions(profile: str, config: dict) -> list[Task]:
    spec = config["profiles"][profile]
    rng = random.Random(config["seed"] + "/" + profile)
    blocks: list[tuple[str, str, int]] = []
    for cid in sorted(selections(True)):
        if profile == "add" and not cid.startswith("U1"):
            continue
        for lang in sorted(LANGUAGES):
            n = spec["repeats"]
            if lang == "de-DE" and cid.startswith("U1"):
                n = spec.get("add_de_repeats", n)
            blocks.extend((cid, lang, i) for i in range(1, n + 1))
    rng.shuffle(blocks)
    tasks = []
    orders = []
    for i, (cid, tag, repeat) in enumerate(blocks):
        # Each set of seven blocks uses every cyclic shift of a fresh permutation.
        if i % 7 == 0:
            base = config["conditions"].copy()
            rng.shuffle(base)
            offsets = list(range(7))
            rng.shuffle(offsets)
        start = offsets[i % 7]
        sequence = base[start:] + base[:start]
        orders.append(dict(case=cid, lang=tag, repetition=repeat, order=sequence))
        for layout in sequence:
            fmt = "po" if layout == "P0" else "cliff"
            tasks.append(
                Task(
                    f"p{i + 1:03}-{layout}",
                    (cid,),
                    fmt,
                    "N",
                    EN,
                    tag,
                    tag,
                    repeat=repeat,
                    layout=layout,
                )
            )
    if digest(encode(orders)) != spec["order_sha256"]:
        raise ValueError(f"{profile} block order changed")
    return tasks


def _route(first: str) -> dict[str, tuple[str, str, str | None]]:
    i = LANGUAGES.index(first)
    cycle = LANGUAGES[i:] + LANGUAGES[:i]
    languages = dict(zip(STAGES, (*cycle, EN, EN, first, EN, first, EN), strict=True))
    return {
        stage: (languages[path[j - 1]] if j else EN, languages[stage], path[j - 1] if j else None)
        for path in ROUTES.values()
        for j, stage in enumerate(path)
    }


def _relay(config: dict) -> list[Task]:
    seed = config["relay_seed"]
    ids = sorted(selections(False))
    tasks = []
    for wave in range(1, 7):
        cells = {}
        for cid in ids:
            if int(cid[1]) != wave:
                continue
            for arm in ARMS:
                if arm == "B" and cid.endswith("b"):
                    continue
                # The two scenes share a single no-context request and its descendants.
                cases = tuple(k for k in ids if k[:2] == cid[:2]) if arm == "B" else (cid,)
                for fmt in FORMATS:
                    for language in LANGUAGES:
                        tid = digest(encode([seed, cases, arm, fmt, language]))[:16]
                        cells[tid] = cases, fmt, arm, language
        for stage in STAGES:
            for tid in sorted(cells, key=lambda t: digest(seed + stage + t)):
                group, fmt, arm, first = cells[tid]
                src, tgt, previous = _route(first)[stage]
                parent = f"{previous}-{tid}" if previous else None
                tasks.append(
                    Task(f"{stage}-{tid}", group, fmt, arm, src, tgt, first, wave, stage, parent)
                )
    order = [[t.key, t.parent, t.src, t.tgt] for t in tasks]
    if digest(encode(order)) != config["profiles"]["relay"]["order_sha256"]:
        raise ValueError("relay schedule changed")
    return tasks


def schedule(profile: str) -> list[Task]:
    if profile not in PROFILES:
        raise ValueError(f"unknown context profile {profile}")
    config = settings()
    tasks = _relay(config) if profile == "relay" else _positions(profile, config)
    if len(tasks) != config["profiles"][profile]["translations"] or len(
        {t.key for t in tasks}
    ) != len(tasks):
        raise ValueError("incomplete or duplicate translation schedule")
    return tasks


def describe(profile: str) -> dict:
    tasks = schedule(profile)
    return {
        "protocol": settings()["protocol"],
        "profile": profile,
        "translations": len(tasks),
        "direct": sum(t.parent is None for t in tasks),
        "scored_positions": sum(len(t.cases) for t in tasks),
        "direct_prompt_tokens": settings()["profiles"][profile]["local_tokens"],
        "per_wave": [sum(t.wave == i for t in tasks) for i in sorted({t.wave for t in tasks})],
        "schedule_sha256": digest(encode([asdict(t) for t in tasks])),
    }
