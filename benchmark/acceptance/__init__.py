"""Command surface for acceptance protocol 2."""

from __future__ import annotations

import argparse
from pathlib import Path


def add_commands(parser: argparse.ArgumentParser) -> None:
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("cache", help="download and verify the two token tables")
    commands.add_parser("check", help="offline conformance, editing and comparison checks")
    offline = commands.add_parser(
        "offline", help="combine a full external and SDK run with core checks"
    )
    for arg in ("external", "sdk", "out"):
        offline.add_argument("--" + arg, type=Path, required=True)
    offline.add_argument("--verify", action="store_true")
    sdk = commands.add_parser("sdk", help="cross-check the three built SDKs on all packets")
    sdk.add_argument("--out", type=Path, required=True)
    external = commands.add_parser("external", help="audit pinned public corpora locally")
    external.add_argument("operation", choices=("fetch", "run", "verify"))
    external.add_argument("--cache", type=Path)
    external.add_argument("--out", type=Path, help="new local directory for run or verify")
    external.add_argument("--jobs", type=int, choices=range(1, 9), default=4)
    external.add_argument("--require-clean", action="store_true", help="fail on any loss")
    plan = commands.add_parser("plan", help="inspect a historical document plan offline")
    plan.add_argument("--profile", choices=("pilot", "full"), default="pilot")
    for name, help_text in (
        ("report", "score recorded answers and write missing report files"),
        ("verify", "recompute a report offline and compare it with the saved files"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--run", type=Path, required=True)
    blind = commands.add_parser("blind", help="prepare an anonymous bilingual review packet")
    blind.add_argument("--run", type=Path, required=True)
    blind.add_argument("--out", type=Path, required=True)
    parser.set_defaults(func=run)


def run(args: argparse.Namespace) -> int:
    try:
        if args.action == "cache":
            from .cache import TABLES, token_tables

            token_tables(*TABLES, fetch=True)
            print("Verified " + " and ".join(TABLES) + ".")
            return 0
        if args.action == "offline":
            from .offline import run

            return run(args.external, args.sdk, args.out, args.verify)
        if args.action == "sdk":
            from .sdk import run as check_sdks

            return check_sdks(args.out)
        if args.action == "external":
            from .external_report import command

            return command(args)
        if args.action == "check":
            from .gate import check

            return check()
        if args.action == "plan":
            from .protocol import digest, encode, plan

            manifest, _, _ = plan(args.profile)
            tasks = manifest["tasks"]
            print(
                f"{args.profile}: {len(tasks)} calls, "
                f"{sum(t['prompt_tokens'] for t in tasks)} local prompt tokens "
                f"({manifest['tokenizer']}). No calls made.\nSHA-256 {digest(encode(manifest))}"
            )
            return 0
        if args.action == "blind":
            from .review import export

            return export(args.run, args.out)
        from .report import report

        return report(args.run, verify=args.action == "verify")
    except (OSError, ValueError, KeyError, RuntimeError, ImportError, TypeError) as exc:
        print(f"BLOCKED: {exc}")
        return 2
