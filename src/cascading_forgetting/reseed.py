"""Graph closure with multiple public starting vertices. One visible graph at a time."""

from collections import defaultdict, deque


def expand(root, selected, graph, active):
    pool = set(active)
    reached = {root, *selected}
    if not reached <= pool:
        raise ValueError("Invalid sources")
    successors = defaultdict(list)
    for u, v in graph:
        successors[u].append(v)
    work = deque(sorted(reached))
    while work:
        for node in successors[work.popleft()]:
            if node not in reached:
                reached.add(node)
                work.append(node)
    return sorted((reached & pool) - {root})
