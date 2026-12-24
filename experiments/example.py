"""Rebuild one recorded history and compare five plans and their measured outcomes."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cascading_forgetting import revoke
from cascading_forgetting.history import build
from cascading_forgetting.masks import make
from cascading_forgetting.policy import identifiers
from cascading_forgetting.trial import evaluate, run

SAMPLE = Path(__file__).resolve().parents[1] / "data/sample/history.json"


def main():
    case = json.loads(SAMPLE.read_text())
    with TemporaryDirectory() as work:
        h = build(Path(work) / "memory.db", case["seed"], case["code"])
    masks = make(h.seed, h.events)
    texts = {k: v["body"] for k, v in h.docs.items()}
    matches = identifiers(h.root, texts)[-1]
    plans = {}
    for label, expected in case["expected"].items():
        strategy, _, mask = label.partition("_")
        blocked = revoke(h.root, matches, masks.get(mask, []), h.docs, strategy)
        plans[label] = sorted(blocked - {h.root})
        if plans[label] != expected["remove"]:
            raise ValueError(f"Plan mismatch for {label}")
    public = {"id": case["id"], "docs": h.docs, "root": h.root}
    trace = {
        "seed": h.seed,
        "code": h.code,
        "questions": h.questions,
        "observed": {"truth": h.truth},
    }
    metrics = evaluate(public, trace, run(public, plans, trace))
    print(f"{case['id']}   {len(h.graph)} true links")
    print("Plan          Blocked   Exposure   Utility   Fact loss")
    for name, row in metrics.items():
        if row != case["expected"][name]["metrics"]:
            raise ValueError(f"Outcome mismatch for {name}")
        print(
            f"{name:13} {len(plans[name]) + 1:7} {row['R']:10} {row['U']:9} {row['H']:11}"
        )


if __name__ == "__main__":
    main()
