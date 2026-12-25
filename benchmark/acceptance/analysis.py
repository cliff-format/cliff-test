"""Document-level summaries and paired contrasts for the frozen two-arm design."""

from __future__ import annotations

from collections import defaultdict
from itertools import product
from math import fsum
from statistics import mean, median

from ..formats.registry import DEFAULT_FORMATS
from ..metrics.stats import bootstrap_mean
from .protocol import ARMS

USAGE = (
    "input_tokens",
    "cached_input_tokens",
    "cache_write_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def totals(rows: list[dict]) -> dict:
    """Never replace unreported provider usage with a local token estimate."""
    counts = {}
    for field in USAGE:
        values = [r["usage"].get(field) for r in rows]
        if any(v is not None and (type(v) is not int or v < 0) for v in values):
            raise ValueError(f"invalid usage for {field}")
        counts[field] = sum(values) if None not in values else None
    return counts


def summarize(rows: list[dict]) -> dict:
    return {
        "attempts": len(rows),
        "usable": sum(r["usable"] for r in rows),
        "transport_errors": sum(bool(r["transport_error"]) for r in rows),
        "delivery_errors": sum(bool(r["delivery_errors"]) for r in rows),
        "rules_passed": sum(r["rules_passed"] for r in rows),
        "rules_total": sum(r["rules_total"] for r in rows),
        "mean_chrf_pp": mean(r["chrf_pp"] for r in rows),
        "mean_file_chrf_pp": mean(r["file_chrf_pp"] for r in rows),
        "median_ms": median(r["elapsed_ms"] for r in rows),
        "local_prompt_tokens": sum(r["prompt_tokens"] for r in rows),
        "usage": totals(rows),
    }


def _exact_sign_test(diffs: list[float]) -> float:
    """Enumerate all sign flips for the locked corpus of at most 16 documents."""
    if not 1 <= len(diffs) <= 16:
        raise ValueError("exact test needs 1 to 16 paired documents")
    observed = abs(fsum(diffs))
    extreme = sum(
        abs(fsum(sign * d for sign, d in zip(signs, diffs, strict=True))) >= observed
        for signs in product((-1, 1), repeat=len(diffs))
    )
    return extreme / 2 ** len(diffs)


def holm(values: list[float]) -> list[float]:
    adjusted = [1.0] * len(values)
    bound = 0.0
    for index, key in enumerate(sorted(range(len(values)), key=values.__getitem__)):
        bound = max(bound, (len(values) - index) * values[key])
        adjusted[key] = min(1.0, bound)
    return adjusted


def contrast(left: list[dict], right: list[dict], *, pilot: bool, seed: int) -> dict:
    """Match repeat identifiers first, then collapse them within each file."""

    def index(rows):
        paired = {(r["document"], r["repeat"]): r for r in rows}
        if not paired or len(paired) != len(rows):
            raise ValueError("empty or duplicate comparison")
        return paired

    a, b = index(left), index(right)
    if a.keys() != b.keys():
        raise ValueError("unpaired comparison")
    clusters = defaultdict(list)
    for key in sorted(a):
        clusters[key[0]].append(a[key]["chrf_pp"] - b[key]["chrf_pp"])
    diffs = [mean(cluster) for cluster in clusters.values()]
    result = {
        "documents": len(diffs),
        "delta": mean(diffs),
        "ci95": None,
        "p": None,
        "p_holm": None,
        "status": "insufficient",
    }
    if not pilot and len(diffs) >= 10:
        ci = bootstrap_mean(diffs, resamples=10000, level=0.95, seed=seed)
        result.update(ci95=[ci.low, ci.high], p=_exact_sign_test(diffs), status="exploratory")
    return result


def analyze(rows: list[dict], manifest: dict) -> dict:
    planned = [t["key"] for t in manifest["tasks"]]
    if len(set(planned)) != len(planned) or [r["key"] for r in rows] != planned:
        raise ValueError("scores do not match the complete planned matrix")
    groups = defaultdict(list)
    for row in rows:
        groups[row["direction"], row["arm"], row["format"]].append(row)
    contrasts = []
    cells = []
    for direction in sorted({r["direction"] for r in rows}):
        for arm in ARMS:
            base = groups[direction, arm, "cliff"]
            for fmt in DEFAULT_FORMATS:
                current = groups[direction, arm, fmt]
                key = {"direction": direction, "arm": arm, "format": fmt}
                cells.append({**key, **summarize(current)})
                if fmt == "cliff":
                    continue
                result = contrast(
                    base,
                    current,
                    pilot=manifest["profile"] == "pilot",
                    seed=manifest["protocol"]["seed"],
                )
                contrasts.append({**key, **result})
    if len(contrasts) != 36:
        raise ValueError("expected 36 predeclared contrasts")
    adjusted = holm([1.0 if c["p"] is None else c["p"] for c in contrasts])
    for c, adj in zip(contrasts, adjusted, strict=True):
        if c["p"] is not None:
            c["p_holm"] = adj
    overall = summarize(rows)
    # A global mean would combine incomparable directions and reference styles.
    del overall["mean_chrf_pp"], overall["mean_file_chrf_pp"]
    return {"overall": overall, "cells": cells, "contrasts": contrasts}
