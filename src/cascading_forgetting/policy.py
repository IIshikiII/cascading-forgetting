"""Selection in a worker without access to outcomes, prompts or audit data."""

import math
import re
import sqlite3
from collections import defaultdict, deque


def closure(root, graph, active):
    successors = defaultdict(list)
    for parent, child in graph:
        successors[parent].append(child)
    queue = deque([root])
    found = {root}
    while queue:
        for child in successors[queue.popleft()]:
            if child not in found:
                queue.append(child)
                found.add(child)
    return (found & set(active)) - {root}


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def lexical(root, documents):
    """Positive BM25 relevance, single joint corpus, query terms used once."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE VIRTUAL TABLE corpus USING fts5(key UNINDEXED,body)")
        connection.executemany(
            "INSERT INTO corpus VALUES(?,?)", sorted(documents.items())
        )
        terms = sorted(set(normalized(documents[root]).split()))
        query = " OR ".join(f'"{w}"' for w in terms)
        scores = {key: 0.0 for key in documents if key != root}
        if query:
            scores.update(
                connection.execute(
                    "SELECT key, -bm25(corpus) FROM corpus WHERE corpus MATCH ? AND key != ?",
                    (query, root),
                )
            )
        return scores
    finally:
        connection.close()


def search(root, scores, threshold):
    return {k for k, v in scores.items() if k != root and v >= threshold}


def ranked(scores, tie):
    return sorted(scores, key=lambda k: (-scores[k], tie[k]))


def quota(scores, tie, reached, size, weight=0.25):
    queue = ranked(scores, tie)
    norm = max(1, len(queue) - 1)
    composite = {k: 1 - i / norm + weight * (k in reached) for i, k in enumerate(queue)}
    return set(ranked(composite, tie)[:size])


def identifiers(root, documents):
    """Operational baseline using only public fields and one explicit order join."""
    tag = documents[root].partition(".")[0] + "."
    same = {k for k, s in documents.items() if k != root and s.startswith(tag)}
    refs = {m[1] for k in same for m in re.finditer(r"\bЗаказ (\d+)\.", documents[k])}
    linked = same | {
        k
        for k, s in documents.items()
        if s.partition(".")[0] in {"Наряд " + x for x in refs}
    }
    found = re.search(r" — ([^.]+)\.", documents[root])
    if not found:
        return same, linked, set(), set()
    markers = [" — " + found[1] + ".", "Решение — ", "Передача в работу — "]
    active = {k for k in linked if any(m in documents[k] for m in markers)}
    return same, linked, same & active, active


def select(data):
    root = data["root"]
    # Separate entrypoints. The S process is never sent a graph.
    if "documents" in data:
        if set(data) != {"root", "documents", "dense", "thresholds"}:
            raise ValueError("Invalid search interface")
        documents = data["documents"]
        dense = data["dense"]
        if set(dense) != set(documents) - {root} or not all(
            map(math.isfinite, dense.values())
        ):
            raise ValueError("Incomplete similarity vector")
        bm = lexical(root, documents)
        scores = {"e5": dense, "bm25": bm}
        same, linked, local_roles, roles = identifiers(root, documents)
        for key in ("e5", "bm25"):
            scores["scope_" + key] = {k: v for k, v in scores[key].items() if k in same}
        matches = {
            method: sorted(search(root, scores[method], cut))
            for method, cut in data["thresholds"].items()
        }
        exact = [
            k
            for k, v in documents.items()
            if k != root and normalized(v) == normalized(documents[root])
        ]
        return {
            "bm25": bm,
            "matches": matches,
            "exact": sorted(exact),
            "case": sorted(same),
            "linked": sorted(linked),
            "local_roles": sorted(local_roles),
            "roles": sorted(roles),
        }
    if set(data) != {"root", "graph", "active"}:
        raise ValueError("Invalid graph interface")
    return sorted(closure(root, data["graph"], data["active"]))
