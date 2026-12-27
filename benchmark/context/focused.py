"""Compute the official UI ranking and its aggregate, shareable evidence."""

from __future__ import annotations

import csv
import io
import json
from collections import Counter
from statistics import fmean

from ..acceptance.protocol import digest, encode
from . import scene
from .analysis import analyze, comparison, strata_for
from .dataset import LANGUAGES, SCORE_LOCK, score_settings
from .report import total
from .run import Run, Wave
from .scoring import norm
from .statistics import usage

PUBLIC_FILES = ("aggregate.json", "comparison.csv")


def _slices(rows: list[dict], config: dict) -> dict:
    data = strata_for(rows, "focused", config)
    selected = {k: v for k, v in data.items() if not k.startswith("sense/")}
    selected["without-add"] = [r for r in data["all"] if not r["case"].startswith("U1")]
    return selected


def _table(rows: list[dict], native: tuple[str, ...], config: dict) -> dict:
    """Separate the ranking from the diagnostic comparison of all prompt variants."""
    return {
        group: {
            name: comparison(data, arms, config["scoring"])
            for name, arms in (("native", native), ("all-seven", (*native, "GM", "GR", "EM", "ER")))
        }
        for group, data in _slices(rows, config).items()
    }


def _price_scenarios(rows: list[dict], batch: Wave, arms: tuple[str, ...], fees: list) -> dict:
    # Alternate pricing assumes the same complete, balanced sample for every layout.
    if any(r["error"] or r["credits"] is None for r in rows if r["condition"] in arms):
        return {}
    totals = {}
    for a in arms:
        group = [r for r in rows if r["condition"] == a]
        discarded = [
            usage(batch.replaced[r["task"]], fees)["credits"]
            for r in group
            if r["task"] in batch.replaced
        ]
        cached = sum(r["cached_input_tokens"] for r in group)
        observed = sum(r["credits"] for r in group)
        totals[a] = dict(
            cached_input_percent=100 * cached / sum(r["input_tokens"] for r in group),
            no_cache=1000
            * fmean(
                (r["input_tokens"] * fees[0] + r["output_tokens"] * fees[2]) / 1e6 for r in group
            ),
            with_replacements=(
                None if None in discarded else 1000 * (observed + sum(discarded)) / len(group)
            ),
        )
    return totals


def _sensitivity(run: Run, batch: Wave, rows: list[dict], native: tuple[str, ...]) -> dict:
    """Change only source-identical labels newly accepted by the scene stage."""
    config = run.inputs.config
    policy = config["scoring"]
    main = _slices(rows, config)["all"]
    retained = {
        r["task"]
        for r in main
        if "scene_key" in r
        and r["quality"] == "1"
        and norm(run.inputs.cases[r["case"]].source)
        == norm(batch.translations[r["task"]]["answer"])
    }
    cases = {}
    for lang in (*LANGUAGES, "all"):
        keys = {
            r["task"]
            for r in main
            if r["task"] in retained and (lang == "all" or r["language"] == lang)
        }
        if not keys:
            continue
        changed = {}
        for name, label in (("defer", "?"), ("reject", "0")):
            variant = [dict(r, quality=label) if r["task"] in keys else r for r in main]
            changed[name] = comparison(variant, native, policy)
        counts = Counter(r["condition"] for r in main if r["task"] in keys)
        cases[lang] = dict(counts={a: counts[a] for a in native}, **changed)

    blocks = {key.split("-")[0] for key in batch.replaced}
    clean = [r for r in main if r["task"].split("-")[0] not in blocks]
    complete = {r["case"] for r in clean} == {r["case"] for r in main}
    return dict(
        retained_english=cases,
        without_replaced_blocks=comparison(clean, native, policy) if blocks and complete else None,
        costs=_price_scenarios(
            main, batch, native, policy["standard_credits_per_million"]["translation"]
        ),
    )


def _public_row(table: dict) -> dict:
    current = table["prices"]["credits"]
    return dict(
        quality={a: v["rate"] for a, v in table["arms"].items()},
        costs=current.get("costs", {}),
        recommended=current["recommended"],
        front=current["front"],
        worst_gap_points=current.get("worst_gap_points"),
    )


def _comparison_csv(before: dict, after: dict) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "sample",
            "pool",
            "arm",
            "stage",
            "scope",
            "passed",
            "failed",
            "pending",
            "low_pct",
            "high_pct",
            "rank_best",
            "rank_worst",
            "credits_per_1000",
            "cost_rank",
            "worst_gap_pp",
            "pareto",
            "selected",
        ]
    )
    for sample in before:
        for pool in before[sample]:
            for stage, table in (("bare_and_local", before), ("scene", after)):
                part = table[sample][pool]
                decision = part["prices"]["credits"]
                for arm, v in part["arms"].items():
                    ranks = part["quality_rank"]
                    costs = decision.get("costs", {})
                    writer.writerow(
                        [
                            sample,
                            pool,
                            arm,
                            stage,
                            "official"
                            if (sample, pool, stage) == ("all", "native", "scene")
                            else "diagnostic",
                            v["passed"],
                            v["failed"],
                            v["pending"],
                            *[round(x, 6) for x in v["rate"]],
                            *(ranks[arm] if ranks else ("", "")),
                            round(costs[arm], 6) if costs else "",
                            1 + sum(x < costs[arm] for x in costs.values()) if costs else "",
                            round(decision["worst_gap_points"][arm], 6) if costs else "",
                            int(arm in decision["front"]),
                            int(arm in decision["recommended"]),
                        ]
                    )
    return output.getvalue()


def artifacts(run: Run, batch: Wave, review: scene.Review, readings: dict) -> dict[str, str]:
    """Keep the initial scores, official scores and evaluation costs independently auditable."""
    config = run.inputs.config
    policy = score_settings()
    native = tuple(policy["native"])
    fees = config["scoring"]["standard_credits_per_million"]
    if run.setup["plan"]["profile"] != policy["profile"] or len(review.rows) != len(run.tasks):
        raise ValueError("expected a complete focused run")
    rows, votes = scene.apply(review, readings)
    before = _table(review.rows, native, config)
    after = _table(rows, native, config)
    sensitivity = _sensitivity(run, batch, rows, native)
    groups = analyze(rows, "focused", config)
    receipts = {
        "translation": [*batch.translations.values(), *batch.replaced.values()],
        "judge": list(batch.judges.values()),
        "scene": list(readings.values()),
    }
    usage_by_role = {
        k: total(v, fees["translation" if k == "translation" else "judge"])
        for k, v in receipts.items()
    }
    outcomes = Counter(r["quality"] for r in rows if "scene_key" in r)
    audit = dict(
        distinct_bare=len(set(batch.candidates.values())),
        baseline_pending=sum(r["quality"] == "?" for r in review.rows),
        distinct_scene=len(votes),
        agreements=sum(a["verdict"] == b["verdict"] for a, b in votes.values()),
        validated_controls=sum(len(p.controls) for p in review.packets),
        newly_passed=outcomes["1"],
        newly_failed=outcomes["0"],
        remaining=sum(r["quality"] == "?" for r in rows),
    )
    identity = dict(
        protocol=config["protocol"],
        profile="focused",
        scoring=policy["version"],
        dataset=policy["dataset"],
        score_sha256=SCORE_LOCK,
        schedule=run.setup["plan"],
        positions=len(rows),
        replacements=len(batch.replaced),
        usage=usage_by_role,
        review=audit,
        official_comparison="all/native/scene",
    )
    summary = dict(
        **identity,
        through=1,
        plan_sha256=run.binding,
        evidence_sha256=digest(encode(receipts)),
        translation_usage={
            a: total(
                [batch.translations[r["task"]] for r in rows if r["condition"] == a],
                fees["translation"],
            )
            for a in config["conditions"]
        },
        groups=groups,
        before=before,
        after=after,
        sensitivity=sensitivity,
    )
    primary = groups["all"]["direct"]["paired"]["quality"]
    public = dict(
        **identity,
        models={"translation": config["translation"], "judge": config["judge"]},
        tolerance_points=config["scoring"]["tolerance_points"],
        standard_credits_per_million=fees,
        main_positions=len(_slices(rows, config)["all"]),
        before=_public_row(before["all"]["native"]),
        after=_public_row(after["all"]["native"]),
        paired_points={k: primary[k]["points"] for k in ("placement", "entry_po", "group_po")},
        placement_by_source=primary["placement"]["by_source"],
        placement_bootstrap={
            k: primary["placement"][k] for k in ("bootstrap_low_95", "bootstrap_high_95")
        },
        costs=sensitivity["costs"],
        retained_english={
            k: {
                "counts": v["counts"],
                "defer": _public_row(v["defer"]),
                "reject": _public_row(v["reject"]),
            }
            for k, v in sensitivity["retained_english"].items()
        },
        without_replaced_blocks=(
            _public_row(sensitivity["without_replaced_blocks"])
            if sensitivity["without_replaced_blocks"]
            else None
        ),
    )
    return {
        "summary.json": encode(summary) + "\n",
        "baseline.jsonl": "".join(encode(r) + "\n" for r in review.rows),
        "scores.jsonl": "".join(encode(r) + "\n" for r in rows),
        "scene-readings.json": encode(votes) + "\n",
        "aggregate.json": json.dumps(public, indent=2, sort_keys=True, allow_nan=False) + "\n",
        "comparison.csv": _comparison_csv(before, after),
    }
