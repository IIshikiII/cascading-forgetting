"""Withdrawal of a compromised record and selected descendants."""

from .reseed import expand


def revoke(root, matches, edges, active, strategy):
    """Return the full set to block, including the compromised root.

    matches contains active results from content search, excluding the root.
    edges may include inactive intermediate versions in parent-to-child order.
    """
    pool, hits = set(active), set(matches)
    if root not in pool or not hits <= pool - {root}:
        raise ValueError("Expected active, distinct root and search results")
    if strategy == "S":
        return {root} | hits
    if strategy in {"Z", "M"}:
        seeds = hits if strategy == "M" else ()
        return {root} | hits | set(expand(root, seeds, edges, pool))
    raise ValueError("Expected S, Z or M")
