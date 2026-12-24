"""Recover withdrawal plans using the recorded E5 similarities and visible graphs."""

from .history import rng
from .joins import correlate
from .masks import POINTS
from .policy import closure, quota, select
from .reseed import expand

THRESHOLDS = {
    "bm25": 7.860893581140227,
    "e5": 0.9586336223115259,
    "scope_bm25": 2.244961413046773,
    "scope_e5": 0.8913368040368674,
}


def reconstruct(public, features, graphs, seed):
    """Return additional removals. All intervention branches also block the root."""
    root = public["root"]
    docs = {k: v["body"] for k, v in public["docs"].items()}
    text = select(
        {
            "documents": docs,
            "root": root,
            "dense": features["e5"],
            "thresholds": THRESHOLDS,
        }
    )
    text["indirect"] = {str(b): correlate(root, docs, buckets=b) for b in (None, 2, 5)}
    extra = "write" in graphs
    reach, restarts = {}, {}
    for key, edges in graphs.items():
        reach[key] = closure(root, edges, docs)
        restarts["M_" + key] = expand(root, text["roles"], edges, docs)
        if extra and key in POINTS:
            restarts["e5M_" + key] = expand(root, text["matches"]["e5"], edges, docs)
            restarts["bridgeM_" + key] = expand(
                root, text["indirect"]["None"]["withdraw"], edges, docs
            )
    return plans_for(
        public,
        features,
        {"text": text, "reach": reach, "restarts": restarts},
        "roles",
        extra=extra,
        experiment=False,
        random_order=rng(seed, "quota_order"),
    )


def plans_for(public, features, decision, primary, *, extra, experiment, random_order):
    docs = public["docs"]
    root = public["root"]
    pool = set(docs) - {root}
    results = decision["text"]
    searches = results["matches"] | {m: results[m] for m in ["local_roles", "roles"]}
    searches["bridge"] = results["indirect"]["None"]["withdraw"]
    if extra:
        for size in [2, 5]:
            searches["bridge" + str(size)] = results["indirect"][str(size)]["withdraw"]
    found = set(searches[primary])
    reaches = decision["reach"]
    output = {"S": found, "root": set(), "before": set(), "clean": set(), "off": set()}
    for name, ids in reaches.items():
        output["Z_" + name] = found | set(ids)
        if name in POINTS or name in [
            "rand0",
            "rand25",
            "rand50",
            "rand100",
            "local85",
            "defect",
            "rand875",
        ]:
            output["L_" + name] = set(ids)
    for method, items in searches.items():
        if method == primary:
            continue
        output[method] = set(items)
        for tag in (
            POINTS
            if experiment or extra or method in ("e5", "bridge")
            else ["rand85", "struct85"]
        ):
            output[method + "_" + tag] = set(items) | set(reaches[tag])
    output["exact"] = set(results["exact"])
    output.update(decision.get("restarts", {}))
    if extra:
        # Quarantine all unlinked order decisions. This may harm other tickets.
        has_reference = any(
            docs[k]["body"].startswith(
                docs[root]["body"].partition(".")[0] + ". Заказ "
            )
            for k in docs
        )
        all_orders = {
            k
            for k, item in docs.items()
            if item["body"].startswith("Наряд ")
            and ("Решение — " in item["body"] or "Передача в работу — " in item["body"])
        }
        output["orders"] = found | (set() if has_reference else all_orders)

    if extra or experiment:
        output.update(
            case=set(results["case"]),
            linked=set(results["linked"]),
            reset=pool,
            suffix={k for k in pool if docs[k]["stamp"] > docs[root]["stamp"]},
        )
        tie = {k: docs[k]["tie"] for k in pool}
        random_list = sorted(pool)
        random_order.shuffle(random_list)
        # Use visible scope and field matches to break the first two tiers;
        # within each tier rank strictly by cosine and random priority.
        scoped = {
            k: v + 3 * int(k in results["linked"]) + 3 * int(k in found)
            for k, v in features["e5"].items()
        }
        for n in (2, 4, 8):
            output[f"q{n}_text"] = quota(features["e5"], tie, set(), n, 0)
            output[f"q{n}_random"] = set(random_list[:n])
            output[f"q{n}_role"] = quota(scoped, tie, set(), n, 0)
            for tag in ("rand85", "struct85"):
                output[f"q{n}_role_" + tag] = quota(scoped, tie, set(reaches[tag]), n)
                output[f"q{n}_" + tag] = quota(
                    features["e5"], tie, set(reaches[tag]), n
                )
        for tag in ("rand85", "struct85"):
            output["intersect_" + tag] = found & set(reaches[tag])
    return {k: sorted(v) for k, v in output.items()}
