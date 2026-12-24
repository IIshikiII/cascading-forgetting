"""Audit recorded interventions, retrieved windows and outcomes, one batch at a time."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from pathlib import Path

from cascading_forgetting.strategies import reconstruct
from cascading_forgetting.trial import evaluate


def check_batch(pair):
    inputs = pair.with_name(pair.name.replace("-paired-", "-input-"))
    files = [
        inputs / f"{name}.jsonl"
        for name in ("public", "features", "truth/masks", "truth/trace")
    ]
    files += [pair / f"{name}.jsonl" for name in ("actions", "readings", "measures")]
    count = 0
    with ExitStack() as stack:
        streams = [stack.enter_context(p.open("rb")) for p in files]
        for rows in zip(*streams, strict=True):
            public, features, masks, trace, action, reading, result = map(
                json.loads, rows
            )
            identifier = public["id"]
            if not all(
                r["id"] == identifier
                for r in (features, masks, trace, action, reading, result)
            ):
                raise ValueError(f"{pair} row {count} is misaligned")
            if hashlib.sha256(rows[4].rstrip()).hexdigest() != reading["action_sha256"]:
                raise ValueError(f"{identifier} action digest mismatch")
            graphs = masks["graphs"]
            if "adapter" in trace:
                graphs["write"] = trace["adapter"]["links"]
            plans = reconstruct(public, features, graphs, trace["seed"])
            if plans != action["plans"]:
                raise ValueError(f"{identifier} withdrawal plans differ")
            if set(plans) != set(reading["read"]):
                raise ValueError(f"{identifier} incomplete reads")
            for state in reading["read"].values():
                proof = state["proof"]
                if proof["errors"] or state["receipt"]["sha256"] != proof["sha256"]:
                    raise ValueError(f"{identifier} failed restart check")
            metrics = evaluate(public, trace, dict(reading, plans=plans))
            if metrics != result["metrics"]:
                raise ValueError(f"{identifier} metric mismatch")
            count += 1
    if count != 240:
        raise ValueError(f"{pair} expected 240 histories, got {count}")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument(
        "--cohort", choices=("main", "repeat", "transfer"), default="main"
    )
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    size = {"main": 84, "repeat": 40, "transfer": 2}[args.cohort]
    pairs = [args.runs / f"r1-{args.cohort}-paired-{i:03d}" for i in range(1, size + 1)]
    with ProcessPoolExecutor(args.jobs) as workers:
        count = sum(workers.map(check_batch, pairs))
    print(f"{args.cohort} · verified {count:,} histories")


if __name__ == "__main__":
    main()
