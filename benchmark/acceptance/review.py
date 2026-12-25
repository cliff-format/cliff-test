"""Export anonymized document packets for independent bilingual review."""

from __future__ import annotations

import json
import secrets
from pathlib import Path

from ..paths import check_output_path
from .protocol import brief, write
from .scoring import delivery
from .transport import evidence


def packets(root: Path) -> tuple[list[dict], dict]:
    setup, docs, records = evidence(root)
    assignments = {}
    cases = []
    for task, record in zip(setup["manifest"]["tasks"], records, strict=True):
        f = docs[task["document"]]
        targets, issues = delivery(
            f,
            task["format"],
            record["answer"],
            verbatim_fluent=setup["manifest"]["profile"] == "pilot",
        )
        if issues or record["error"]:
            continue
        case_id = secrets.token_hex(12)
        assignments[case_id] = task["key"]
        cases.append(
            {
                "case": case_id,
                "direction": task["direction"],
                "brief": json.loads(brief(f)),
                "segments": [
                    {
                        "id": key,
                        "source": source,
                        "candidate": targets[key],
                        "reviewed": False,
                        "errors": [],
                    }
                    for key, source in f.sources().items()
                ],
            }
        )
    if not cases:
        raise ValueError("no usable deliveries to review")
    secrets.SystemRandom().shuffle(cases)
    return cases, assignments


def export(root: Path, out: Path) -> int:
    check_output_path(out)
    cases, assignments = packets(root)
    out.mkdir(parents=True, exist_ok=False)
    write(out / "private-key.json", assignments)
    with (out / "review.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for case in cases:
            stream.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"{len(cases)} usable documents. Give reviewers only {out / 'review.jsonl'}.")
    return 0
