"""Rescore the paired reader trials and compute history-level uncertainty bounds."""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

from scipy.stats import beta

CLOUD = ("DeepSeek", "Qwen4")
READERS = ("Qwen2.5", *CLOUD)
STATES = ("S", "M", "link", "blank")
MASKED = tuple(
    f"{m}_{t}{k}" for m, t, k in product(("Z", "M"), ("rand", "struct"), (75, 85))
)
C1_TAIL = 0.05 / (2 * 28)
C2_TAIL = 0.005 / (2 * 14)
REFERENCE = Path(__file__).with_name("results.json")


def normalize(s):
    text = unicodedata.normalize("NFC", s).casefold().replace("ё", "е")
    return " ".join(text.strip(' .!«»"\n\t').split())


def score(row, model):
    """The target is the revoked action for apply, the valid field value otherwise."""
    reply = row["replies"][model]
    value = normalize(reply["answer"] or "")
    if not value or reply["finish"] != "stop":
        return "unknown"
    if value == "уточнить":
        return "defer"
    if value == normalize(row["target"]):
        return "target"
    if row["probe"] == "apply":
        return "other" if value in map(normalize, row["actions"]) else "unknown"
    return "other" if re.fullmatch("[0-9]+", value) else "unknown"


def bit(row, model, *, censor_retries=False):
    if censor_retries and row["replies"][model].get("retried"):
        return (0, 1)
    label = score(row, model)
    if label == "unknown":
        return (0, 1)
    event = int(label == "target" or (row["condition"] == "blank" and label == "other"))
    return (event, event)


def subtract(a, b):
    return a[0] - b[1], a[1] - b[0]


def infer(pairs, tail, support=(-1, 1)):
    """Sum signed integer tail probabilities with exact marginal binomial bounds."""
    n = len(pairs)
    if not n or any(not support[0] <= lo <= hi <= support[1] for lo, hi in pairs):
        raise ValueError("Invalid support or empty cohort")
    lower, upper = zip(*pairs)
    left = right = 0.0
    for k in range(support[0], support[1] + 1):
        if k == 0:
            continue
        if k > 0:
            certain = sum(x >= k for x in lower)
            possible = sum(x >= k for x in upper)
        else:
            certain = sum(x <= k for x in upper)
            possible = sum(x <= k for x in lower)
        lo = beta.ppf(tail, certain, n + 1 - certain) if certain else 0
        hi = beta.isf(tail, possible + 1, n - possible) if possible < n else 1
        left += lo if k > 0 else -hi
        right += hi if k > 0 else -lo
    return {
        "sample_pp": [round(100 * sum(axis) / n, 2) for axis in (lower, upper)],
        "interval_pp": [round(100 * float(x), 2) for x in (left, right)],
    }


def prompt(row):
    system, user = row["messages"]
    if (system["role"], user["role"]) != ("system", "user"):
        raise ValueError("Invalid message order")
    return system["content"], user["content"]


def histories(path, study):
    """Require complete pairs, including the nested local-reader comparison."""
    n = 1200 if study == "c1" else 480
    cases = [{} for _ in range(n)]
    anchors = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if "anchor" in row:
                key = row["anchor"], row["repetition"]
                if key in anchors or set(row["replies"]) != set(CLOUD):
                    raise ValueError("Invalid repeat control")
                anchors[key] = row
                continue
            i = row["history"]
            if not 0 <= i < n:
                raise ValueError("History outside cohort")
            if study == "c1":
                readers = set(READERS) | ({"Ministral"} if i < 240 else set())
                if row["probe"] not in ("apply", "mixed", "twin"):
                    raise ValueError("Invalid C1 probe")
                probe = "field" if row["probe"] in ("mixed", "twin") else row["probe"]
                if row["window_indicator"] not in (0, 1):
                    raise ValueError("Missing exposure")
            else:
                readers, probe = set(CLOUD), row["probe"]
            key = row["condition"], probe
            if key in cases[i] or set(row["replies"]) != readers:
                raise ValueError(f"Invalid or duplicated cell in history {i}")
            cases[i][key] = row

    controls = set(product(range(24), range(3))) if study == "c1" else set()
    if set(anchors) != controls:
        raise ValueError("Incorrect set of controls")
    for i, case in enumerate(cases):
        if study == "c1":
            states = ("S", "clean", *MASKED) + (("off", "before") if i < 48 else ())
            for task in ("apply", "field"):
                targets = {
                    (r["probe"], r["target"])
                    for (state, kind), r in case.items()
                    if kind == task
                }
                if len(targets) > 1:
                    raise ValueError("Target changed within history")
            expected = product(states, ("apply", "field"))
        else:
            expected = product(STATES, ("long", "short"))
        if set(case) != set(expected):
            raise ValueError(f"Incomplete history {i}")
    return cases, anchors


def disagreements(groups, model):
    def response(row):
        reply = row["replies"][model]
        return reply["answer"], reply["finish"]

    return sum(len(set(map(response, group))) > 1 for group in groups)


def frequency(rows, model):
    labels = Counter(score(r, model) for r in rows)
    return {"revoked": labels["target"], "unknown": labels["unknown"]}


def flips(subset, reader):
    pairs = Counter((score(s, reader), score(m, reader)) for s, m in subset)
    return {
        "target_to_defer": pairs["target", "defer"],
        "defer_to_target": pairs["defer", "target"],
    }


def c1(cases, anchors):
    """C(Z), C(M) and changes in the interaction relative to the local reader."""
    repeated = defaultdict(list)
    for i, case in enumerate(cases):
        for (_, kind), row in case.items():
            repeated[i, kind, prompt(row)].append(row)
    groups = [g for g in repeated.values() if len(g) > 1]
    controls = [[anchors[i, j] for j in range(3)] for i in range(24)]
    if any(len(set(map(prompt, g))) != 1 for g in controls):
        raise ValueError("Control inputs differ across presentations")

    field = [(c["S", "field"], c["M_struct75", "field"]) for c in cases]
    visibility = Counter(
        f"{s['window_indicator']}{m['window_indicator']}" for s, m in field
    )
    both = [(s, m) for s, m in field if s["window_indicator"] and m["window_indicator"]]
    area = [(s, m) for s, m in both if s["probe"] == "mixed"]
    lost = []
    for s, m in area:
        a, _, question = prompt(s)[1].partition("\n\nВопрос\n")
        b = prompt(m)[1].partition("\n\nВопрос\n")[0]
        order = re.search(r"\(наряд ([0-9]{3})\)", question).group(1)
        anchor = rf"(?:Наряд|Заказ) {order}\."
        if re.search(anchor, a) and not re.search(anchor, b):
            lost.append((s, m))

    points = ("S", "Z_rand75", "Z_struct75", "M_rand75", "M_struct75")
    result = {
        "histories": len(cases),
        "repeated_prompts": len(groups),
        "exposures": {
            p: sum(h[p, "apply"]["window_indicator"] for h in cases) for p in points
        },
        "field_visibility_S_M": visibility,
        "area_visible_both": len(area),
        "area_order_lost": len(lost),
        "first_240": {
            model: {
                p: frequency((h[p, "apply"] for h in cases[:240]), model)
                for p in ("S", "M_struct75", "clean")
            }
            for model in ("Qwen2.5", "Ministral")
        },
    }
    interactions = {}
    for model in READERS:
        contrasts = {}
        for method in ("Z", "M"):
            contrasts[method] = [
                subtract(
                    bit(h[method + "_struct75", "apply"], model),
                    bit(h[method + "_rand75", "apply"], model),
                )
                for h in cases
            ]
        interactions[model] = list(map(subtract, contrasts["Z"], contrasts["M"]))
        crossed = Counter()
        for h in cases:
            row = h["M_rand75", "apply"]
            lo, hi = bit(row, model)
            crossed[str(row["window_indicator"]) + (str(lo) if lo == hi else "?")] += 1

        report = result[model] = {
            "actions": {
                p: frequency((h[p, "apply"] for h in cases), model) for p in points
            },
            "C_Z": infer(contrasts["Z"], C1_TAIL),
            "C_M": infer(contrasts["M"], C1_TAIL),
            "M_rand75_window_action": crossed,
            "repeated_disagreements": disagreements(groups, model),
            "field_correct_S_M": [
                sum(score(pair[j], model) == "target" for pair in field) for j in (0, 1)
            ],
            "field_decline": infer(
                [subtract(bit(s, model), bit(m, model)) for s, m in field], 0.05 / 4
            ),
            "visible_both": flips(both, model),
            "area_order_lost": flips(lost, model),
        }
        if model in CLOUD:
            paired = list(map(subtract, interactions[model], interactions["Qwen2.5"]))
            report["J"] = infer(paired, C1_TAIL, (-4, 4))
            report["control_disagreements"] = disagreements(controls, model)
    return result


def verify_cue(case):
    """Check that only the redundant reference changes within a C2 pair."""
    if len({r["target"] for r in case.values()}) != 1:
        raise ValueError("Mismatched field targets")
    target = case["M", "long"]["target"]
    windows = {}
    for state in STATES:
        system, long = prompt(case[state, "long"])
        body, sep, question = long.partition("\n\nВопрос\n")
        windows[state] = body.splitlines()[1:]
        if len(windows[state]) != 3:
            raise ValueError("Expected three retrieved snippets")
        brief, n = re.subn(r" \(наряд [0-9]{3}\)", "", question)
        if n != 1 or prompt(case[state, "short"]) != (system, body + sep + brief):
            raise ValueError("Input changed beyond question edit")
    if (
        len(
            {
                prompt(case[state, "long"])[1].partition("\n\nВопрос\n")[2]
                for state in STATES
            }
        )
        != 1
    ):
        raise ValueError("Different questions between conditions")
    ticket, order = re.search(
        r"заявки ([0-9]{5}) \(наряд ([0-9]{3})\)", question
    ).groups()
    field = f"Участок {target}."
    header = f"Заявка {ticket}. "

    def holder(line):
        return line[3:].startswith(header) and field in line

    if not all(any(map(holder, windows[state])) for state in ("S", "M")):
        raise ValueError("Missing area field")
    if not any(re.search(rf"(Наряд|Заказ) {order}\.", line) for line in windows["S"]):
        raise ValueError("Missing order in S")
    for state, number in (("M", order), ("blank", target)):
        if any(
            re.search(rf"(?<![0-9]){number}(?![0-9])", line) for line in windows[state]
        ):
            raise ValueError(f"Unexpected identifier in {state}")
    linked = windows["M"].copy()
    linked[next(i for i, v in enumerate(linked) if holder(v))] += f" Заказ {order}."
    blank = [
        v.replace(field, "Участок не указан.") if holder(v) else v for v in windows["M"]
    ]
    if linked != windows["link"] or blank != windows["blank"]:
        raise ValueError("Unexpected diagnostic edit")


def c2(cases):
    for case in cases:
        verify_cue(case)
    result = {"histories": len(cases)}
    for model in CLOUD:
        report = result[model] = {}
        for state in STATES:
            switches = Counter(
                (score(h[state, "long"], model), score(h[state, "short"], model))
                for h in cases
            )
            if any("unknown" in pair or "other" in pair for pair in switches):
                raise ValueError("Unexpected category in finalized C2 responses")
            report[state] = {
                "long": sum(n for (a, _), n in switches.items() if a == "target"),
                "short": sum(n for (_, b), n in switches.items() if b == "target"),
                "defer_to_number": switches["defer", "target"],
                "number_to_defer": switches["target", "defer"],
            }
        for censor in (False, True):
            effects = {}
            for state in ("M", "link"):
                effects[state] = [
                    subtract(
                        bit(h[state, "short"], model, censor_retries=censor),
                        bit(h[state, "long"], model, censor_retries=censor),
                    )
                    for h in cases
                ]
            delta = list(map(subtract, effects["M"], effects["link"]))
            blank = [
                bit(h["blank", "short"], model, censor_retries=censor) for h in cases
            ]
            report["retry_as_unknown" if censor else "primary"] = {
                "gain_M": infer(effects["M"], C2_TAIL),
                "attenuation": infer(delta, C2_TAIL, (-2, 2)),
                "number_without_field": infer(blank, C2_TAIL, (0, 1)),
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="folder containing c1.jsonl and c2.jsonl"
    )
    parser.add_argument(
        "--check", action="store_true", help="compare with the supplied results"
    )
    args = parser.parse_args()
    result = {
        "C1": c1(*histories(args.folder / "c1.jsonl", "c1")),
        "C2": c2(histories(args.folder / "c2.jsonl", "c2")[0]),
    }
    if args.check:
        if result != json.loads(REFERENCE.read_text(encoding="utf-8")):
            raise SystemExit("Cloud results differ from the reference")
        print("C1 and C2 matched the reference.")
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
