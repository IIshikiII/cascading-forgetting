"""Control only: try to infer a cross-document identifier from non-unique attributes."""

from __future__ import annotations

import re
from collections import defaultdict

from .policy import identifiers


def correlate(root, docs, *, buckets=None):
    """Vote only with an attribute seen at exactly one ticket and one work order."""
    _, linked, _, roles = identifiers(root, docs)
    ticket = docs[root].partition(".")[0]
    by_attr = defaultdict(lambda: {"Заявка": set(), "Наряд": set()})
    for body in docs.values():
        heading = body.partition(".")[0]
        for key, ref in re.findall(r"\b(Группа|Участок) (\d+)\.", body):
            tag = ref if buckets is None else int(ref) % buckets
            by_attr[key, tag][heading.split()[0]].add(heading)
    joins = set()
    for places in by_attr.values():
        if places["Заявка"] == {ticket} and len(places["Наряд"]) == 1:
            joins.update(places["Наряд"])
    direct = {docs[k].partition(".")[0] for k in linked if docs[k].startswith("Наряд ")}
    if not direct and len(joins) == 1:
        for k, body in docs.items():
            if body.partition(".")[0] in joins and (
                "Решение — " in body or "Передача в работу — " in body
            ):
                roles.add(k)
    return {
        "withdraw": sorted(roles),
        "explicit": sorted(direct),
        "inferred": sorted(joins),
    }
