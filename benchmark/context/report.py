"""Replay checked evidence into a new, versioned local analysis directory."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from ..acceptance.protocol import digest, encode, read
from ..paths import check_output_path
from .analysis import analyze
from .review import parse
from .run import Run, Wave, completed
from .scoring import Evidence, failed
from .statistics import usage


def _ratings(batch: Wave) -> dict[str, list[dict]]:
    results: dict[str, list[dict]] = defaultdict(list)
    for packet in batch.panels:
        record = batch.judges[packet.key]
        if not record["error"]:
            readings = parse(packet, record["answer"])
        else:
            readings = {
                code: dict(kept="?" * packet.lengths[key], extra="?", form="?", note="", gloss="")
                for key, code in packet.ids.items()
            }
        for code, rating in readings.items():
            results[code].append(rating)
    return results


def separation(evidence: Evidence, cid: str, lang: str) -> str:
    """Classify project controls before examining the model's choice of wording."""
    a, b = cid[:2] + "a", cid[:2] + "b"
    left, right = (evidence.cases[k].references[lang] for k in (a, b))
    if left == right:
        return "same"
    if evidence.decide(a, lang, right).fit == evidence.decide(b, lang, left).fit == "0":
        return "contrast"
    return "ambiguous"


def score(batch: Wave, evidence: Evidence, fees: list, supplemental: dict, queue: dict) -> list:
    ratings = _ratings(batch)
    rows = []
    for task in batch.tasks:
        record = batch.translations[task.key]
        text = record["answer"].strip()
        code = batch.candidates.get(task.key, "")
        for cid in task.cases:
            case = evidence.cases[cid]
            if record["error"]:
                grade = failed(case)
            else:
                a, b = ratings[code]
                label = None
                if evidence.decide(cid, task.tgt, text).basis == "unresolved":
                    # Only the anonymous reading and blind glosses go to a human reviewer.
                    queue[code] = dict(
                        english=case.source,
                        language=task.tgt,
                        translation=text,
                        gloss=[a["gloss"], b["gloss"]],
                        notes=[a["note"], b["note"]],
                    )
                    if code in supplemental:
                        mark = supplemental[code]
                        if (
                            not isinstance(mark, dict)
                            or set(mark) != {"label", "reason"}
                            or not isinstance(mark["reason"], str)
                            or not mark["reason"].strip()
                        ):
                            raise ValueError(f"invalid supplemental reading {code}")
                        label = mark["label"]
                grade = evidence.grade(cid, task.tgt, text, (a, b), label)
            rows.append(
                dict(
                    task=task.key,
                    parent=task.parent,
                    case=cid,
                    domain=case.domain,
                    genre=case.genre,
                    first=task.first,
                    stage=task.stage,
                    language=task.tgt,
                    wave=task.wave,
                    repeat=task.repeat,
                    condition=task.condition,
                    candidate=code,
                    error=record["error"],
                    separation=separation(evidence, cid, task.first) if task.layout else None,
                    **grade,
                    **usage(record, fees),
                )
            )
    return rows


def total(records: list[dict], fees: list) -> dict:
    """Count actual calls once, even when the same answer is scored in two scenes."""
    calls = [r for r in records if r["error"] != "blocked-parent"]
    counts = [usage(r, fees) for r in calls]
    keys = (
        "input_tokens",
        "uncached_input_tokens",
        "cached_input_tokens",
        "output_tokens",
        "reasoning_tokens",
        "prompt_tokens",
    )
    return {
        "calls": len(calls),
        "blocked": len(records) - len(calls),
        "errors": sum(bool(r["error"]) for r in calls),
        "unmetered": sum(r["credits"] is None for r in counts),
        "measured_credits": sum(r["credits"] for r in counts if r["credits"] is not None),
        **{k: sum(r[k] for r in counts) for k in keys},
    }


def artifacts(run: Run, through: int, supplemental: dict) -> dict[str, str]:
    run.batch(through)
    if not isinstance(supplemental, dict):
        raise ValueError("expected readings keyed by candidate ID")
    config = run.inputs.config
    policy = config["scoring"]
    fees = policy["standard_credits_per_million"]
    evidence = Evidence(run.inputs.cases)
    queue: dict = {}
    rows = []
    ledger: dict[str, list] = {"translation": [], "judge": []}
    conditions: dict[str, list] = defaultdict(list)
    for wave in range(1, through + 1):
        batch = completed(run, wave)
        for task in batch.tasks:
            conditions[task.condition].append(batch.translations[task.key])
        ledger["translation"].extend(batch.translations.values())
        ledger["judge"].extend(batch.judges.values())
        rows.extend(score(batch, evidence, fees["translation"], supplemental, queue))
    if supplemental.keys() - queue.keys():
        raise ValueError("supplement includes ineligible or unknown candidates")
    profile = run.setup["plan"]["profile"]
    summary = dict(
        profile=profile,
        through=through,
        plan_sha256=run.binding,
        scoring=policy["version"],
        evidence_sha256=digest(encode(ledger)),
        readings_sha256=digest(encode(supplemental)),
        positions=len(rows),
        usage={role: total(records, fees[role]) for role, records in ledger.items()},
        translation_usage={
            k: total(records, fees["translation"]) for k, records in conditions.items()
        },
        groups=analyze(rows, profile, config),
    )
    return {
        "summary.json": encode(summary) + "\n",
        "scores.jsonl": "".join(encode(r) + "\n" for r in rows),
        "review-queue.json": encode(queue) + "\n",
        "readings.json": encode(supplemental) + "\n",
    }


def report(run: Run, out: Path, through: int, readings: Path | None, *, verify: bool) -> None:
    check_output_path(out)
    if not verify and out.exists():
        raise ValueError("choose a new report directory")
    if run.setup["plan"]["profile"] == "focused":
        from .focused import artifacts as focused_artifacts
        from .run import scene_plan, scene_receipts

        if through != 1 or readings is not None:
            raise ValueError("focused reports require the masked scene stage, without overrides")
        batch = completed(run, 1)
        review = scene_plan(run, batch)
        files = focused_artifacts(run, batch, review, scene_receipts(run, batch, review))
        save(files, out, verify=verify)
        return
    if verify:
        readings = out / "readings.json"
        through = read(out / "summary.json")["through"]
    files = artifacts(run, through, read(readings) if readings else {})
    save(files, out, verify=verify)


def save(files: dict[str, str], out: Path, *, verify: bool) -> None:
    check_output_path(out)
    if verify:
        if {p.name for p in out.iterdir()} != files.keys() or any(
            (out / name).read_bytes() != text.encode("utf-8") for name, text in files.items()
        ):
            raise ValueError("report does not match replay")
    else:
        out.mkdir(parents=True)
        for name, text in files.items():
            with (out / name).open("x", encoding="utf8", newline="\n") as stream:
                stream.write(text)
