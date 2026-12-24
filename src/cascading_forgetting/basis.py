"""Field-level independent evaluator of trust after a single invalid input field.

Each disjunct is a list of references (version,field) jointly required.
An empty list of disjuncts marks an exogenous field. Historical mentions
do not assert the validity of the mentioned conclusion.
"""

from __future__ import annotations


def dependencies(event, prior):
    used = event["used"]
    fields = event["fields"]
    op = event["op"]
    result = {}
    for key in fields:
        if not used:
            result[key] = []
            continue
        if op == "route" and key == "action":
            result[key] = [[(used[0], "value"), (used[1], "order")]]
        elif op == "verify" and key == "action":
            result[key] = [[(used[0], "action"), (used[2], "value")]]
        elif key == "release":
            a, b, c = used
            result[key] = [[(a, "action"), (c, "area")]]
            if prior[b]["fields"].get("permit"):
                result[key].append([(b, "permit"), (c, "area")])
        elif key == "history":
            result[key] = [[(used[0], "action")]]
        else:
            sources = [
                x
                for x in used
                if key in prior[x]["fields"] and prior[x]["fields"][key] == fields[key]
            ]
            if not sources:
                raise ValueError(f"Unattributed field: {op}/{key}")
            result[key] = [[(x, key)] for x in sources]
    return result


def evaluate_fields(events, root, active, neutral):
    valid = {}
    prior = {}
    beliefs = {}
    for event in events:
        uid = event["row"]["id"]
        if any(x not in prior for x in event["used"]):
            raise ValueError("Noncausal time order")
        proof = dependencies(event, prior)
        bad = []
        for field, terms in proof.items():
            if not terms:
                ok = not (not neutral and uid == root and field == "value")
            elif field == "history":
                # True report of cancellation, even if the proposed step was wrong.
                ok = True
            else:
                ok = any(all(valid[tuple(ref)] for ref in group) for group in terms)
            valid[uid, field] = ok
            if not ok:
                bad.append(field)
        beliefs[uid] = {"grounds": proof, "invalid": sorted(bad)}
        prior[uid] = event
    targets = sorted(k for k in active if k != root and beliefs[k]["invalid"])
    return targets, beliefs
