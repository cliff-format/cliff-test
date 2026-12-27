"""Compute paired contrasts for the two protocols without pooling their observations."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations

from .schedule import ARMS, FORMATS, ROUTES
from .scoring import conjunction
from .statistics import average, choose, contrast, macro, rank_ranges, rates, summarize, terms

POSITION = {
    "placement": (("E0",), ("G0",)),
    "group_scope": (("GR",), ("GM",)),
    "entry_scope": (("ER",), ("EM",)),
    "scope_interaction": (("GR", "EM"), ("GM", "ER")),
    "group_reminder": (("GM",), ("G0",)),
    "entry_reminder": (("EM",), ("E0",)),
    "group_po": (("G0",), ("P0",)),
    "entry_po": (("E0",), ("P0",)),
}


def _comparisons(position: bool) -> dict:
    if position:
        return POSITION
    pairs = {}
    for fmt in FORMATS:
        for a, b in (("N", "B"), ("S", "B"), ("N", "S")):
            pairs[f"{fmt}:{a}-{b}"] = ((f"{fmt}/{a}",), (f"{fmt}/{b}",))
    for arm in ARMS:
        for a, b in combinations(FORMATS, 2):
            pairs[f"{arm}:{a}-{b}"] = ((f"{a}/{arm}",), (f"{b}/{arm}",))
    return pairs


def _paths(rows: list[dict], route: tuple[str, ...]) -> dict:
    index: dict[tuple, dict] = defaultdict(dict)
    for row in rows:
        if row["stage"] in route:
            key = row["condition"], row["case"], row["first"], row["repeat"]
            if row["stage"] in index[key]:
                raise ValueError("duplicate observation")
            index[key][row["stage"]] = row
    paths: dict[str, dict] = defaultdict(dict)
    for (arm, cid, first, repeat), steps in index.items():
        path = [steps[s] for s in route]
        if any(a["task"] != b["parent"] for a, b in zip(path[:-1], path[1:], strict=True)):
            raise ValueError("broken relay")
        paths[arm][cid, first, repeat] = path
    return dict(paths)


def _measure(paths: dict, metric: str, through: bool = True) -> dict:
    return {
        arm: {k: terms(p if through else p[-1:], metric) for k, p in samples.items()}
        for arm, samples in paths.items()
    }


def _compare_costs(paths: dict, quality: dict, arms: tuple, policy: dict) -> dict:
    # Charge only paired, metered routes for relative prices. The run ledger
    # accounts separately for every physical call, including failed attempts.
    keys = list(paths[arms[0]])
    matched = [
        k
        for k in keys
        if all(not row["error"] and row["credits"] is not None for a in arms for row in paths[a][k])
    ]
    gaps = {}
    for a, b in combinations(arms, 2):
        lo, hi = average(contrast(quality, (a,), (b,)).values())
        gaps[a, b] = (lo, hi)
        gaps[b, a] = (-hi, -lo)
    results = {}
    for field, scale in (
        ("credits", 1000),
        ("uncached_prompt_credits", 1000),
        ("prompt_tokens", 1),
    ):
        costs = (
            {
                a: scale * macro((k[0], sum(r[field] for r in paths[a][k])) for k in matched)
                for a in arms
            }
            if matched
            else {}
        )
        results[field] = choose(costs, gaps, policy)
    return dict(planned=len(keys), matched=len(matched), prices=results)


def _route_report(
    rows: list[dict], route: tuple[str, ...], position: bool, policy: dict, resample: bool
) -> dict:
    paths = _paths(rows, route)
    quality = _measure(paths, "quality")
    scores: dict[str, dict] = {arm: {} for arm in paths}
    differences: dict[str, dict] = {}
    for metric in ("quality", "kept", "raw", "fit", "usable", "specific"):
        values = quality if metric == "quality" else _measure(paths, metric)
        for arm, v in values.items():
            scores[arm][metric] = rates(v)
        if metric in ("quality", "kept"):
            differences[metric] = {
                name: summarize(
                    contrast(values, pos, neg), policy, resample=resample and metric == "quality"
                )
                for name, (pos, neg) in _comparisons(position).items()
            }
    ranking = (
        {"native": ("G0", "E0", "P0")}
        if position
        else {arm: tuple(f"{fmt}/{arm}" for fmt in FORMATS) for arm in ARMS}
    )
    costs = {
        key: _compare_costs(paths, quality, conditions, policy)
        for key, conditions in ranking.items()
    }
    return dict(rates=scores, paired=differences, decisions=costs)


def _stability(rows: list[dict]) -> dict:
    result = {}
    for arm, samples in _paths(rows, ("d1",)).items():
        same_input: dict[tuple, list] = defaultdict(list)
        twins: dict[tuple, list] = defaultdict(list)
        wrong = []
        compatible = []
        for (cid, first, rep), (row,) in samples.items():
            if not row["error"]:
                same_input[cid, first].append(row["candidate"])
            twins[cid[:2], first, rep].append(row["specific"])
            wrong.append((cid, 100.0 * bool(row["fit"] == "0" and not row["error"])))
            compatible.append((cid, 100.0 * bool(row["fit"] == "1" and row["specific"] == "?")))
        changed = []
        for (cid, _), answers in same_input.items():
            n = len(answers)
            if n > 1:
                same = sum(v * (v - 1) for v in Counter(answers).values())
                changed.append((cid, 100 * (1 - same / (n * (n - 1)))))
        pairs = [
            (topic, conjunction(bits)) for (topic, _, _), bits in twins.items() if len(bits) == 2
        ]
        result[arm] = {
            "wrong_sense": macro(wrong),
            "compatible_unspecific": macro(compatible),
            "different_translation": macro(changed) if changed else None,
            "both_specific": [
                macro((t, 100.0 * (v == "1")) for t, v in pairs),
                macro((t, 100.0 * (v != "0")) for t, v in pairs),
            ]
            if pairs
            else None,
        }
    return result


def strata_for(rows: list[dict], profile: str, config: dict) -> dict[str, list]:
    """Separate the common repeat count from targeted German Add oversampling."""
    position = profile != "relay"
    strata: dict[str, list] = defaultdict(list)
    for row in rows:
        if profile == "focused" and row["case"].startswith("U1") and row["first"] == "de-DE":
            strata["add-de"].append(row)
        if profile == "focused" and row["repeat"] > config["profiles"][profile]["repeats"]:
            continue
        strata["all"].append(row)
        strata["first/" + row["first"]].append(row)
        if position:
            strata["sense/" + row["separation"]].append(row)
        else:
            strata["domain/" + row["domain"]].append(row)
            if row["domain"] == "paper":
                strata["paper/" + row["genre"]].append(row)
    return dict(strata)


def analyze(rows: list[dict], profile: str, config: dict) -> dict:
    position = profile != "relay"
    policy = config["scoring"]
    result: dict = {}
    for group, data in strata_for(rows, profile, config).items():
        study = {}
        for name, route in ROUTES.items():
            if position and name != "direct":
                continue
            study[name] = _route_report(data, route, position, policy, group == "all")
            if name != "direct":
                hops: dict[str, dict] = {}
                for i, stage in enumerate(route[1:], 2):
                    paths = _paths(data, route[:i])
                    hops[stage] = {}
                    for metric in ("kept", "quality", "raw", "usable"):
                        for through in (False, True):
                            label = ("through_" if through else "") + metric
                            values = _measure(paths, metric, through)
                            hops[stage][label] = {a: rates(v) for a, v in values.items()}
                study[name]["hops"] = hops
        if position:
            study["stability"] = _stability(data)
        result[group] = study
    return result


def comparison(rows: list[dict], arms: tuple[str, ...], policy: dict) -> dict:
    """Summarize one direct comparison without counting review calls as translation cost."""
    paths = _paths(rows, ROUTES["direct"])
    quality = _measure(paths, "quality")
    cells = paths[arms[0]].keys()
    if not cells or any(paths[a].keys() != cells for a in arms):
        raise ValueError("incomplete focused comparison")
    prices = _compare_costs(paths, quality, arms, policy)
    scores = {}
    for arm in arms:
        counts = Counter(path[0]["quality"] for path in paths[arm].values())
        scores[arm] = dict(
            passed=counts["1"], failed=counts["0"], pending=counts["?"], rate=rates(quality[arm])
        )
    balanced = len(set(Counter(cid for cid, _, _ in cells).values())) == 1
    return {
        "arms": scores,
        "quality_rank": rank_ranges(rows, arms) if balanced else None,
        "prices": prices["prices"],
        "matched": prices["matched"],
        "positions_per_arm": len(cells),
    }
