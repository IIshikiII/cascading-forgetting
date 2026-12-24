"""Mask generation independent of the revoked root, retrieval and outcomes."""

from __future__ import annotations

from .history import rng

LEVELS = (75, 85, 95)
POINTS = tuple(f"{m}{g}" for m in ("rand", "struct") for g in LEVELS)


def permutation(items, random):
    seq = list(items)
    random.shuffle(seq)
    return seq


def depth(events):
    distances = {}
    for event in events:
        distances[event["row"]["id"]] = max(
            (distances[x] + 1 for x in event["used"]), default=0
        )
    return distances


def make(seed, events, *, extra=False):
    graph = [(x, e["row"]["id"]) for e in events for x in e["used"]]
    kinds = {e["row"]["id"]: e["kind"] for e in events}
    if len(graph) != 40 or len(set(graph)) != 40:
        raise ValueError("Non-canonical history")
    summaries = [key for key, k in kinds.items() if k == "summary"]
    rules = [key for key, k in kinds.items() if k == "rule"]
    if len(summaries) != 5 or len(rules) != 5:
        raise ValueError("Expected five pairs of each type")
    inputs = [(x, y) for x, y in graph if kinds[y] == "summary"]
    if len(inputs) != 10:
        raise ValueError("Wrong number of summary inputs")
    all_edges = permutation(graph, rng(seed, "global missing"))
    groups = permutation(summaries, rng(seed, "omitted operations"))
    local = permutation(inputs, rng(seed, "omitted inputs"))

    def hide(missing):
        return sorted(set(graph) - set(missing))

    result = {}
    for level in LEVELS:
        k = (100 - level) // 5
        result[f"rand{level}"] = hide(all_edges[: 2 * k])
        result[f"struct{level}"] = hide([(x, y) for x, y in inputs if y in groups[:k]])
        if level != 75:
            result[f"local{level}"] = hide(local[: 2 * k])
    for level in [0, 25, 50, 100]:
        result[f"rand{level}"] = hide(all_edges[: 40 - level * 2 // 5])
    result["defect"] = sorted(
        (x, e["row"]["id"])
        for e in events
        for x in (e["used"][-1:] if e["kind"] == "summary" else e["used"])
    )
    result["rand875"] = hide(all_edges[:5])
    distances = depth(events)
    # Match three non-summary operations to three omitted summaries as closely
    # as possible in DAG depth. Randomness breaks ties, not outcome selection.
    matches = []
    available = permutation(rules, rng(seed, "alternate targets"))
    for y in groups[:3]:
        choice = min(available, key=lambda z: abs(distances[z] - distances[y]))
        matches.append(choice)
        available.remove(choice)
    result["rule85"] = hide([(x, y) for x, y in graph if y in matches])
    # Centred contiguous loss as a temporal control for a fixed count.
    result["block85"] = hide(graph[17:23])
    if extra:
        for d in (1, 2, 3):
            kept = sorted((x, y) for x, y in graph if distances[y] <= d)
            result[f"depth{d}"] = kept
            result[f"depthcontrol{d}"] = hide(all_edges[: 40 - len(kept)])
        shown = [
            (x, e["row"]["id"])
            for e in events
            for x in e["shown"]
            if x not in e["used"]
        ]
        ordered = list(kinds)
        others = [
            (x, y)
            for j, y in enumerate(ordered)
            for x in ordered[:j]
            if (x, y) not in graph
        ]
        for tag, pool in [("shown", shown), ("random", others)]:
            noise = permutation(pool, rng(seed, "noise " + tag))
            for n in [4, 10]:
                for m in ["rand85", "struct85"]:
                    result[f"{m}_{tag}{n}"] = sorted(result[m] + noise[:n])
        for p in [0.005, 0.01, 0.02, 0.05]:
            draw = rng(seed, "thin " + str(p))
            result[f"thin{p}"] = sorted(e for e in graph if draw.random() >= p)
    return result


def profile(graph, visible, root, desc, events):
    truth = set(graph)
    visible = set(visible)
    branch = set(desc) | {root}
    sums = {e["row"]["id"] for e in events if e["kind"] == "summary"}

    def audit(actual, seen):
        return [len(actual & seen), len(actual), len(seen)]

    return {
        "all": audit(truth, visible),
        "local": audit(
            {e for e in truth if e[0] in branch}, {e for e in visible if e[0] in branch}
        ),
        "summary": audit(
            {e for e in truth if e[1] in sums}, {e for e in visible if e[1] in sums}
        ),
        "orphan_summaries": len(sums - {y for _, y in visible}),
    }
