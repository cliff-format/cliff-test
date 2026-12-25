"""Prepare and verify the token tables used by the offline checks."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from ..metrics.tokens import TiktokenTokenizer
from ..paths import TOKENIZER_CACHE, check_output_path

# The tiktoken cache filename identifies the source URL. The digest pins the bytes.
TABLES = {
    "cl100k_base": (
        "9b5ad71b2ce5302211f9c61530b329a4922fc6a4",
        "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
    ),
    "o200k_base": (
        "fb374d419588a4632f3f557e76b4b70aebbca790",
        "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
    ),
}


def token_tables(*names: str, fetch: bool = False) -> None:
    """Allow downloads only during explicit cache preparation."""
    location = os.environ.setdefault("TIKTOKEN_CACHE_DIR", str(TOKENIZER_CACHE))
    if not location:
        raise ValueError("Set TIKTOKEN_CACHE_DIR to a directory or unset it.")
    folder = Path(location)
    if fetch:
        check_output_path(folder)
    for name in names:
        filename, expected = TABLES[name]
        path = folder / filename
        if fetch:
            TiktokenTokenizer(name)
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(
                f"Missing or invalid {name} table. Run 'python -m benchmark accept cache'."
            )
