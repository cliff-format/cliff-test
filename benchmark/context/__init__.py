"""Versioned experiments on context placement and semantic retention."""

from __future__ import annotations

import argparse
from pathlib import Path

from ..acceptance.protocol import encode, write
from ..paths import check_output_path
from .dataset import CACHE, inventory, verify_assets
from .schedule import PROFILES, describe


def add_commands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    actions = {
        "plan": "show the frozen schedule without reading source files",
        "fetch": "download missing source files and verify their checksums",
        "check": "verify sources and replay input generation offline",
        "collect": "send translation prompts for one wave to Codex",
        "blind": "count or export masked review batches offline",
        "judge": "send the masked review batches for one wave to Codex",
        "report": "recompute scores in a new local directory",
        "verify": "compare a local report with an offline replay",
    }
    for name, description in actions.items():
        p = commands.add_parser(name, help=description, description=description)
        if name in ("plan", "fetch", "check", "collect"):
            p.add_argument("--profile", choices=PROFILES, required=True)
        if name != "plan":
            p.add_argument("--cache", type=Path, default=CACHE)
        if name == "check":
            p.add_argument(
                "--require-original-keys",
                action="store_true",
                help="also require exact project keys after a raw SDK round trip",
            )
        if name in ("collect", "blind", "judge", "report", "verify"):
            p.add_argument("--run", type=Path, required=True)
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
        if name in ("blind", "report", "verify"):
            p.add_argument("--out", type=Path, required=name != "blind")
        if name == "report":
            p.add_argument("--through", type=int, default=1, help="last complete wave to include")
            p.add_argument("--readings", type=Path, help="optional anonymous sense labels")
    parser.set_defaults(func=command)


def _dispatch(args: argparse.Namespace) -> int:
    if args.action == "plan":
        print(encode(describe(args.profile)))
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

    from .run import collect, reopen, translations

    if args.action in ("collect", "judge"):
        return collect(
            args.run, args.cache, getattr(args, "profile", None), args.wave, args.calls, args.limit
        )
    study = reopen(args.run, args.cache)
    if args.action == "blind":
        wave = translations(study, args.wave)
        if args.out:
            check_output_path(args.out)
            args.out.mkdir(parents=True, exist_ok=False)
            for i, packet in enumerate(wave.panels, 1):
                write(args.out / f"packet-{i:03}.json", packet.items)
        count = len(set(wave.candidates.values()))
        print(f"{count} distinct candidates, {len(wave.panels)} review calls.")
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
