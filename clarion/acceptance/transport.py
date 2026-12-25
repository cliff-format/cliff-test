"""One non-interactive ChatGPT CLI invocation per scheduled translation."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from .protocol import EFFORT, MODEL, digest, encode, plan, read, write

ARGS = [
    "exec",
    "--model",
    MODEL,
    "--effort",
    EFFORT,
    "--json",
    "--ephemeral",
    "--ignore-user-config",
    "--no-read-memories",
    "--no-subagents",
    "--web-search",
    "disabled",
    "--disable",
    "shell_tool",
    "--disable",
    "plugins",
    "--sandbox",
    "read-only",
    "--skip-git-repo-check",
    "-",
]


def decode(events: list[dict], returncode: int) -> tuple[str, dict, str | None]:
    """Accept just one completed turn. Never execute or score tool output."""
    messages = []
    usages = []
    error = None
    for event in events:
        kind = event["type"]
        if kind == "turn.completed":
            usages.append(event.get("usage") or {})
        elif kind in {"turn.failed", "error"}:
            error = "cli-error"
        elif kind.startswith("item."):
            item = event["item"]
            if item["type"] == "agent_message":
                if kind == "item.completed":
                    messages.append(item["text"])
            elif item["type"] != "reasoning":
                error = "tool-or-unexpected-item"
        elif kind not in {"thread.started", "turn.started"}:
            error = "unknown-event"
    if returncode or len(usages) != 1:
        error = error or "incomplete-turn"
    if len(messages) != 1 or not messages[0].strip():
        error = error or "missing-or-multiple-messages"
    usage = usages[0] if len(usages) == 1 else {}
    for key in ("input_tokens", "output_tokens"):
        if type(usage.get(key)) is not int or usage[key] < 0:
            error = error or "missing-usage"
    return "\n".join(messages), usage, error


def invoke(executable: str, prompt: str) -> dict:
    """Keep the CLI outside the checkout. Persist no environment, stderr or reasoning."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL"}
    }
    started = datetime.now(UTC).isoformat()
    events: list[dict] = []
    code = -1
    failure = None
    with tempfile.TemporaryDirectory(prefix="clarion-") as cwd:
        before = time.perf_counter()
        try:
            proc = subprocess.run(
                [executable, *ARGS],
                input=prompt.encode("utf-8"),
                capture_output=True,
                cwd=cwd,
                env=env,
                timeout=300,
            )
            code = proc.returncode
            for line in proc.stdout.decode("utf-8").splitlines():
                if line.strip():
                    events.append(json.loads(line))
            text, usage, failure = decode(events, code)
        except (OSError, subprocess.TimeoutExpired, KeyError, ValueError, TypeError) as exc:
            text, usage, failure = "", {}, type(exc).__name__
        elapsed = round((time.perf_counter() - before) * 1000, 3)
    kinds = [e.get("item", {}).get("type", e.get("type")) for e in events]
    return {
        "started": started,
        "elapsed_ms": elapsed,
        "returncode": code,
        "events": kinds,
        "answer": text,
        "usage": usage,
        "error": failure,
    }


def login() -> tuple[str, str]:
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("install Codex CLI and sign in with ChatGPT")
    proc = subprocess.run([executable, "login", "status"], capture_output=True)
    if proc.returncode or b"Logged in using ChatGPT" not in proc.stdout + proc.stderr:
        raise RuntimeError("a ChatGPT subscription login is required")
    cli = subprocess.check_output([executable, "--version"], encoding="utf-8").strip()
    return executable, cli


def collect(root: Path, profile: str, calls: int, limit: int | None = None) -> int:
    manifest, prompts, _ = plan(profile)
    tasks = manifest["tasks"]
    if calls != len(tasks) or (limit is not None and limit < 1):
        raise ValueError(f"expected --calls {len(tasks)} for this entire {profile} plan")
    executable, cli = login()
    setup = {"manifest": manifest, "cli": cli, "args": ARGS}
    if not root.exists():
        root.mkdir(parents=True)
        (root / "cells").mkdir()
        write(root / "plan.json", setup)
    if read(root / "plan.json") != setup:
        raise ValueError("plan, CLI or dependency changed since collection began")
    binding = digest(encode(setup))
    count = 0
    for i, task in enumerate(tasks, 1):
        key = task["key"]
        path = root / "cells" / f"{key}.json"
        if path.exists():
            checked(path, binding, key, prompts[key])
            continue
        if count == limit:
            break
        # Reserve the slot before sending. A crash leaves a visible, unusable slot.
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            result = invoke(executable, prompts[key])
            record = {"plan_hash": binding, "key": key, "prompt": prompts[key], **result}
            stream.write(encode({"record": record, "sha256": digest(encode(record))}) + "\n")
        count += 1
        print(
            f"{i}/{len(tasks)} {key} {result['error'] or 'received'} "
            f"{result['elapsed_ms']} ms {result['usage']}",
            flush=True,
        )
        if result["error"]:
            print(f"CLI event types: {result['events']}. Paused. This slot cannot be retried.")
            return 1
    return 0


def checked(path: Path, binding: str, key: str, prompt: str) -> dict:
    row = read(path)
    record = row["record"]
    if (
        record["key"] != key
        or record["prompt"] != prompt
        or record["plan_hash"] != binding
        or row["sha256"] != digest(encode(record))
    ):
        raise ValueError(f"evidence mismatch: {key}")
    return record


def evidence(root: Path) -> tuple[dict, dict, list[dict]]:
    setup = read(root / "plan.json")
    manifest, prompts, docs = plan(setup["manifest"]["profile"])
    if setup["manifest"] != manifest or setup["args"] != ARGS:
        raise ValueError("plan does not match protocol or frozen inputs")
    files = {path.name for path in (root / "cells").iterdir()}
    if files != {f"{k}.json" for k in prompts}:
        raise ValueError("missing or unexpected evidence files")
    binding = digest(encode(setup))
    records = [checked(root / "cells" / f"{k}.json", binding, k, p) for k, p in prompts.items()]
    return setup, docs, records
