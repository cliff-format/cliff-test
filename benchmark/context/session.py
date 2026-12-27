"""One paced Codex CLI session at a time across context runs in this checkout."""

from __future__ import annotations

import os
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, TextIO

from ..acceptance import transport
from ..paths import CACHE_ROOT


def commands(config: dict) -> dict[str, list[str]]:
    args = transport.ARGS
    if args[2:5] != [config["translation"]["model"], "--effort", config["translation"]["effort"]]:
        raise ValueError("the translation transport has changed")
    review = config["judge"]
    judge = args.copy()
    judge[2], judge[4] = review["model"], review["effort"]
    judge[-1:-1] = ["-c", f"model_context_window={review['context_window']}"]
    return {"translation": args.copy(), "judge": judge}


@contextmanager
def exclusive(path: Path = CACHE_ROOT / "context.session") -> Iterator[BinaryIO]:
    """Release the OS lock on close but retain the next allowed UTC start time."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=True)
    with path.open("r+b") as stream:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("another context collector is active") from exc
        yield stream


class Session:
    """Persist both the launch interval and post-exit delay across command restarts."""

    def __init__(self, stream: BinaryIO, executable: str, config: dict, limit: int | None):
        self.stream = stream
        self.executable = executable
        self.spacing = config["spacing"]
        self.commands = commands(config)
        self.remaining = limit
        self.paused = False
        self.ready = float(stream.read() or b"0")

    def _save(self, ready: float) -> None:
        self.ready = ready
        self.stream.seek(0)
        self.stream.write(str(ready).encode("ascii"))
        self.stream.truncate()
        self.stream.flush()
        os.fsync(self.stream.fileno())

    @contextmanager
    def attempt(self, path: Path, role: str, text: str) -> Iterator[tuple[TextIO, dict]]:
        """Wait before reservation. Never reuse a slot once dispatch is possible."""
        if self.paused or self.remaining == 0:
            raise RuntimeError("session paused")
        while (delay := self.ready - time.time()) > 0:
            time.sleep(delay)
        with path.open("x", encoding="utf-8", newline="\n") as receipt:
            if self.remaining is not None:
                self.remaining -= 1
            self._save(time.time() + self.spacing["start_seconds"])
            try:
                result = transport.invoke(
                    self.executable, text, command=self.commands[role], watch_limits=True
                )
                # Include local setup time before the CLI actually starts.
                start = time.time() - result["elapsed_ms"] / 1000
                self.ready = max(self.ready, start + self.spacing["start_seconds"])
            finally:
                self._save(max(self.ready, time.time() + self.spacing["rest_seconds"]))
            yield receipt, result
