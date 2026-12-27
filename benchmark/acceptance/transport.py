"""One non-interactive ChatGPT CLI invocation per scheduled translation."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from ..paths import check_output_path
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


def invoke(
    executable: str,
    prompt: str,
    *,
    command: list[str] | None = None,
    watch_limits: bool = False,
) -> dict:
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
                [executable, *(ARGS if command is None else command)],
                input=prompt.encode("utf-8"),
                capture_output=True,
                cwd=cwd,
                env=env,
                timeout=300,
            )
            code = proc.returncode
            for line in proc.stdout.decode("utf-8").splitlines():
                if line.strip():
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise ValueError("invalid CLI event")
                    events.append(event)
            text, usage, failure = decode(events, code)
            diagnostics = proc.stderr
            if watch_limits:
                diagnostics += b"\n".join(
                    encode(e).encode("utf-8")
                    for e in events
                    if e["type"] in {"error", "turn.failed"}
                )
            if watch_limits and re.search(
                rb"\b429\b|too many requests|rate[ _-]?limit|usage[ _-]?limit|retry[ _-]?after|"
                rb"out of credits|insufficient[ _-]?quota|at capacity|slow[ _-]?down|"
                rb"reconnect(?:ing|ed|\b)|retrying|waiting to retry|server_overloaded|"
                rb"credit_balance_exhausted|try again at",
                diagnostics,
                re.I,
            ):
                failure = "limit-or-reconnect"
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


def collect(root: Path, profile: str, calls: int, limit: int | None = None, jobs: int = 1) -> int:
    manifest, prompts, docs = plan(profile)
    tasks = manifest["tasks"]
    if calls != len(tasks) or (limit is not None and limit < 1):
        raise ValueError(f"expected --calls {len(tasks)} for this entire {profile} plan")
    if jobs not in range(1, 5):
        raise ValueError("use 1 to 4 concurrent sessions")
    check_output_path(root)
    from .gate import comparison, edits, fixtures

    fixtures()
    edits()
    comparison(docs)
    executable, cli = login()
    setup = {"manifest": manifest, "cli": cli, "args": ARGS}
    if not root.exists():
        root.mkdir(parents=True)
        (root / "cells").mkdir()
        write(root / "plan.json", setup)
    if read(root / "plan.json") != setup:
        raise ValueError("plan, CLI or dependency changed since collection began")
    binding = digest(encode(setup))
    pending = []
    failed = False
    for i, task in enumerate(tasks, 1):
        key = task["key"]
        path = root / "cells" / f"{key}.json"
        if path.exists():
            prior = checked(path, binding, key, prompts[key])
            failed |= bool(prior["error"])
            continue
        pending.append((i, key, path))

    def dispatch(slot: tuple[int, str, Path]) -> dict:
        i, key, path = slot
        # Reserve the slot before sending. A crash leaves a visible, unusable slot.
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            result = invoke(executable, prompts[key])
            record = {
                "plan_hash": binding,
                "key": key,
                "prompt": prompts[key],
                "jobs": jobs,
                **result,
            }
            stream.write(encode({"record": record, "sha256": digest(encode(record))}) + "\n")
        print(
            f"{i}/{len(tasks)} {key} {result['error'] or 'received'} "
            f"{result['elapsed_ms']} ms {result['usage']}",
            flush=True,
        )
        return result

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for offset in range(0, len(pending[:limit]), jobs):
            batch = pending[:limit][offset : offset + jobs]
            results = list(pool.map(dispatch, batch))
            failed |= any(result["error"] for result in results)
            if all(not result["usage"] for result in results):
                print("Paused after a batch without usage. No slot will be retried.")
                return 1
    return int(failed)


def checked(path: Path, binding: str, key: str, prompt: str) -> dict:
    return validate_receipt(read(path), binding, key, prompt)


def validate_receipt(row: dict, binding: str, key: str, prompt: str, *, max_jobs: int = 4) -> dict:
    """Check an in-memory receipt against its expected evidence and scheduling limits."""
    record = row["record"]
    if (
        record["key"] != key
        or record["prompt"] != prompt
        or record["plan_hash"] != binding
        or row["sha256"] != digest(encode(record))
    ):
        raise ValueError(f"evidence mismatch: {key}")
    elapsed = record["elapsed_ms"]
    if (
        type(elapsed) not in (float, int)
        or not math.isfinite(elapsed)
        or elapsed < 0
        or record.get("jobs", 1) not in range(1, max_jobs + 1)
        or not isinstance(record["answer"], str)
        or not isinstance(record["usage"], dict)
        or not isinstance(record["events"], list)
    ):
        raise ValueError(f"malformed event record: {key}")
    datetime.fromisoformat(record["started"])
    if record["error"] is None:
        event_types = record["events"]
        if (
            record["returncode"] != 0
            or not record["answer"].strip()
            or event_types.count("turn.completed") != 1
            or "agent_message" not in event_types
            or set(event_types)
            - {"thread.started", "turn.started", "agent_message", "reasoning", "turn.completed"}
            or any(
                type(record["usage"].get(k)) is not int or record["usage"][k] < 0
                for k in ("input_tokens", "output_tokens")
            )
        ):
            raise ValueError(f"inconsistent success record: {key}")
    elif not isinstance(record["error"], str) or not record["error"]:
        raise ValueError(f"malformed failure record: {key}")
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
