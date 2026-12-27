"""Paired bounds on shared judgments and source-balanced cost comparisons."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from functools import lru_cache
from statistics import fmean

# None means a known loss. The empty conjunction is a known success. Otherwise
# every listed judgment must resolve positively to retain the semantic unit.
Term = frozenset[str] | None
Interval = tuple[float, float]
EPS = 1e-8


def terms(path: Sequence[dict], metric: str) -> tuple[Term, ...]:
    result: list[Term] = []
    for labels in zip(*(row[metric] for row in path), strict=True):
        if "0" in labels:
            result.append(None)
        else:
            result.append(
                frozenset(
                    row["candidate"]
                    for row, label in zip(path, labels, strict=True)
                    if label == "?"
                )
            )
    return tuple(result)


def _maximum(left: Sequence[Term], right: Sequence[Term]) -> int:
    counts = Counter(t for t in left if t is not None)
    counts.subtract(t for t in right if t is not None)
    if all(len(t) <= 1 for t in counts):
        # Repeated first hops have independent singleton variables after cancellation.
        return counts[frozenset()] + sum(max(n, 0) for t, n in counts.items() if t)
    # For a multi-hop comparison only unions of satisfied positive terms matter.
    # Extra unknowns cannot improve the objective. Each side has at most three routes.
    assignments: set[frozenset[str]] = {frozenset()}
    for term, n in counts.items():
        if n > 0:
            assignments.update([state | term for state in assignments])
    return max(sum(n for t, n in counts.items() if t <= s) for s in assignments)


def paired(left: Sequence[Term], right: Sequence[Term]) -> Interval:
    """Return bounds on the difference of counts, preserving shared unknowns."""
    if len(left) != len(right):
        raise ValueError("unpaired conditions")
    return -_maximum(right, left), _maximum(left, right)


def average(values: Iterable[Interval]) -> Interval:
    low, high = zip(*values, strict=True)
    return fmean(low), fmean(high)


def macro(rows: Iterable[tuple[str, float]]) -> float:
    scenes: dict[str, list[float]] = defaultdict(list)
    for cid, score in rows:
        scenes[cid].append(score)
    sources: dict[str, list[float]] = defaultdict(list)
    for cid, scores in scenes.items():
        sources[cid[:2]].append(fmean(scores))
    return fmean(fmean(values) for values in sources.values())


def rates(values: dict[tuple, tuple[Term, ...]]) -> Interval:
    """Average units within observations, then scenes within English sources."""
    lower = []
    upper = []
    for key, units in values.items():
        lower.append((key[0], 100 * units.count(frozenset()) / len(units)))
        upper.append((key[0], 100 * (len(units) - units.count(None)) / len(units)))
    return macro(lower), macro(upper)


def contrast(values: dict, positive: Sequence[str], negative: Sequence[str]) -> dict[str, Interval]:
    """Cancel shared uncertain translations within each scene and semantic unit."""
    keys = values[positive[0]].keys()
    if len(positive) != len(negative) or any(
        values[c].keys() != keys for c in (*positive, *negative)
    ):
        raise ValueError("unpaired experiment cells")
    groups: dict[str, list] = defaultdict(list)
    for key in keys:
        groups[key[0]].append(key)
    sources: dict[str, list[Interval]] = defaultdict(list)
    for cid, positions in groups.items():
        width = len(values[positive[0]][positions[0]])
        bounds = []
        for i in range(width):
            left = [values[c][k][i] for c in positive for k in positions]
            right = [values[c][k][i] for c in negative for k in positions]
            low, high = paired(left, right)
            bounds.append((100 * low / len(positions), 100 * high / len(positions)))
        sources[cid[:2]].append(average(bounds))
    return {source: average(scenes) for source, scenes in sources.items()}


@lru_cache(maxsize=16)
def _draws(n: int, samples: int, seed: int) -> list[list[int]]:
    rng = random.Random(seed)
    return [rng.choices(range(n), k=n) for _ in range(samples)]


def summarize(sources: dict[str, Interval], policy: dict, *, resample: bool) -> dict:
    result: dict = {"points": average(sources.values()), "sources": len(sources)}
    if resample:
        result["by_source"] = sources
    if len(sources) < 2 or not resample:
        return result
    keys = sorted(sources)
    result["leave_one_out"] = {k: average(sources[s] for s in keys if s != k) for k in keys}
    count = policy["bootstrap_samples"]
    samples = _draws(len(keys), count, policy["bootstrap_seed"])
    # Separate Monte Carlo variability of the two endpoints from judgment ambiguity.
    bootstrap = []
    for i in range(2):
        endpoints = [sources[k][i] for k in keys]
        draws = sorted(fmean(endpoints[j] for j in draw) for draw in samples)
        bootstrap.append([draws[count // 40], draws[count - 1 - count // 40]])
    result["bootstrap_low_95"], result["bootstrap_high_95"] = bootstrap
    return result


def valid_meter(u: dict) -> bool:
    return (
        all(
            type(u.get(k)) is int and u[k] >= 0
            for k in ("input_tokens", "cached_input_tokens", "output_tokens")
        )
        and u["input_tokens"] > 0
        and u["cached_input_tokens"] <= u["input_tokens"]
        and type(u.get("reasoning_output_tokens", 0)) is int
        and 0 <= u.get("reasoning_output_tokens", 0) <= u["output_tokens"]
    )


def usage(record: dict, fees: Sequence[float]) -> dict:
    """The CLI includes cached inputs in inputs and reasoning in outputs."""
    measured = valid_meter(record["usage"])
    u = record["usage"] if measured else {}
    inputs, cached, outputs = (
        u.get(k, 0) for k in ("input_tokens", "cached_input_tokens", "output_tokens")
    )
    local = record.get("prompt_tokens", 0)
    cost = (
        ((inputs - cached) * fees[0] + cached * fees[1] + outputs * fees[2]) / 1e6
        if measured
        else None
    )
    return dict(
        input_tokens=inputs,
        uncached_input_tokens=inputs - cached,
        cached_input_tokens=cached,
        output_tokens=outputs,
        reasoning_tokens=u.get("reasoning_output_tokens", 0),
        prompt_tokens=local,
        credits=cost,
        uncached_prompt_credits=(local * fees[0] + outputs * fees[2]) / 1e6 if measured else None,
    )


def choose(
    costs: dict[str, float], differences: dict[tuple[str, str], Interval], policy: dict
) -> dict:
    """Use conservative paired regret. A cost advantage alone cannot qualify a format."""
    if not costs:
        return {"front": [], "recommended": [], "reason": "no matched costs"}

    def dominates(a: str, b: str) -> bool:
        lower = differences[a, b][0]
        delta = costs[a] - costs[b]
        return lower >= -EPS and delta <= EPS and (lower > EPS or delta < -EPS)

    front = [a for a in costs if not any(dominates(b, a) for b in costs if b != a)]
    regret = {a: max([0.0] + [differences[b, a][1] for b in costs if a != b]) for a in costs}
    selections = {}
    for margin in policy["margins"]:
        eligible = [a for a in front if regret[a] <= margin + EPS]
        floor = min((costs[a] for a in eligible), default=None)
        selections[str(margin)] = [
            a for a in eligible if floor is not None and costs[a] <= floor + EPS
        ]
    return dict(
        front=front,
        worst_gap_points=regret,
        costs=costs,
        by_tolerance=selections,
        recommended=selections[str(policy["tolerance_points"])],
    )


def rank_ranges(rows: list[dict], arms: tuple[str, ...]) -> dict | None:
    """Rank equally weighted balanced cells, sharing each scene's unresolved judgment."""
    base: Counter[str] = Counter()
    uncertain: dict[tuple, Counter] = defaultdict(Counter)
    for r in rows:
        arm = r["condition"]
        if arm not in arms:
            continue
        if r["quality"] == "1":
            base[arm] += 1
        elif r["quality"] == "?":
            uncertain[r["case"], r["candidate"]][arm] += 1

    # Equal offsets do not change rank. Collapse assignments with the same score gaps.
    def gaps(counts: Counter) -> tuple[int, ...]:
        return tuple(counts[a] - counts[arms[0]] for a in arms)

    states = {gaps(base)}
    for counts in uncertain.values():
        delta = gaps(counts)
        states |= {tuple(x + y for x, y in zip(s, delta, strict=True)) for s in states}
        if len(states) > 65536:
            # Unbounded enumeration is unnecessary for paired bounds or cost decisions.
            return None
    result = {}
    for i, a in enumerate(arms):
        possible = {1 + sum(v > s[i] for v in s) for s in states}
        result[a] = [min(possible), max(possible)]
    return result
