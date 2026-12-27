"""Rank focused UI translations and inspect supplementary relay evidence."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..acceptance.protocol import encode, write
from ..paths import check_output_path
from .dataset import (
    CACHE,
    LANGUAGES,
    inventory,
    score_settings,
    selections,
    settings,
    verify_assets,
)
from .schedule import PROFILES, describe


def add_commands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    actions = {
        "plan": "show the frozen schedule without reading source files",
        "fetch": "download missing source files and verify their checksums",
        "check": "verify sources and replay input generation offline",
        "collect": "send translation prompts for one wave to Codex",
        "blind": "count or export bare or scene review packets offline",
        "judge": "send one masked review stage to Codex",
        "report": "recompute scores in a new local directory",
        "verify": "compare a local report with an offline replay",
        "replay": "check the published UI aggregates against the original split receipts",
    }
    for name, description in actions.items():
        p = commands.add_parser(name, help=description, description=description)
        if name in ("plan", "fetch", "check", "collect"):
            p.add_argument(
                "--profile",
                choices=PROFILES,
                default="focused",
                help="focused ranks UI translations. relay, add and balanced are supplementary",
            )
        if name != "plan":
            p.add_argument("--cache", type=Path, default=CACHE)
        if name == "check":
            p.add_argument(
                "--require-original-keys",
                action="store_true",
                help="also require exact project keys after a raw SDK round trip",
            )
        if name in ("collect", "blind", "judge", "report", "verify", "replay"):
            p.add_argument("--run", type=Path, required=True)
        if name == "collect":
            p.add_argument(
                "--retry-interrupted",
                action="store_true",
                help="replace a recorded transport interruption once, preserving the first attempt",
            )
        if name in ("blind", "judge"):
            p.add_argument(
                "--scene",
                action="store_true",
                help="adjudicate unresolved focused labels after both bare readings",
            )
        if name in ("collect", "blind", "judge"):
            p.add_argument("--wave", type=int, default=1)
        if name in ("collect", "judge"):
            p.add_argument(
                "--calls",
                type=int,
                required=True,
                help="exact number of planned slots in this phase and wave",
            )
            p.add_argument("--limit", type=int, help="maximum number of new calls")
        if name in ("blind", "report", "verify", "replay"):
            p.add_argument("--out", type=Path, required=name in ("report", "verify"))
        if name == "report":
            p.add_argument("--through", type=int, default=1, help="last complete wave to include")
            p.add_argument("--readings", type=Path, help="supplementary profiles only")
    parser.set_defaults(func=command)


def _dispatch(args: argparse.Namespace) -> int:
    if args.action == "plan":
        plan = describe(args.profile)
        if args.profile == "focused":
            policy = score_settings()
            config = settings()
            repeats = config["profiles"]["focused"]["repeats"]
            blocks = len(selections(True)) * len(LANGUAGES) * repeats
            plan.update(
                scoring=policy["version"],
                dataset=policy["dataset"],
                native=policy["native"],
                main_positions=blocks * len(config["conditions"]),
                review_stages=["bare", "scene"],
            )
        print(encode(plan))
        return 0
    if args.action == "fetch":
        position = args.profile != "relay"
        verify_assets(args.cache, position, fetch=True)
        print(f"Verified {len(inventory(position))} sources.")
        return 0
    if args.action == "check":
        from .inputs import prepare

        inputs = prepare(args.cache, args.profile, audit_sdk=True)
        print(encode(inputs.audit))
        changed = any(v["preserved"] != v["tested"] for v in inputs.audit["raw_sdk"].values())
        if changed and args.require_original_keys:
            raise ValueError("the SDK round trip changed original PO keys or their translations")
        return 0

    if args.action == "replay":
        from . import archive, focused
        from .report import save

        files = focused.artifacts(*archive.load(args.run, args.cache))
        for name in focused.PUBLIC_FILES:
            if (archive.PUBLIC / name).read_bytes() != files[name].encode("utf-8"):
                raise ValueError(f"published {name} does not match replay")
        if args.out:
            save(files, args.out, verify=False)
        print("Verified the published focused aggregates from local evidence.")
        return 0

    from .run import collect, completed, reopen, scene_plan, translations

    if args.action in ("collect", "judge"):
        return collect(
            args.run,
            args.cache,
            getattr(args, "profile", None),
            args.wave,
            args.calls,
            args.limit,
            with_scene=getattr(args, "scene", False),
            retry_interrupted=getattr(args, "retry_interrupted", False),
        )
    study = reopen(args.run, args.cache)
    if args.action == "blind":
        if args.scene:
            review = scene_plan(study, completed(study, args.wave))
            packets = [p.items for p in review.packets]
            count = len(set(review.by_task.values()))
        else:
            wave = translations(study, args.wave)
            packets = [p.items for p in wave.panels]
            count = len(set(wave.candidates.values()))
        if args.out:
            check_output_path(args.out)
            args.out.mkdir(parents=True, exist_ok=False)
            for i, items in enumerate(packets, 1):
                write(args.out / f"packet-{i:03}.json", items)
        print(f"{count} distinct candidates, {len(packets)} review calls.")
        return 0

    from .report import report

    report(
        study,
        args.out,
        getattr(args, "through", 1),
        getattr(args, "readings", None),
        verify=args.action == "verify",
    )
    print(f"{args.action} complete: {args.out}")
    return 0


def command(args: argparse.Namespace) -> int:
    try:
        return _dispatch(args)
    except (OSError, ValueError, KeyError, IndexError, RuntimeError, ImportError, TypeError) as exc:
        print(f"BLOCKED: {exc}")
        return 2
