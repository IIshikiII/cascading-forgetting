"""Recalculate the eight R1 panels from paired observations or joint frequencies."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from scipy.stats import beta

HERE = Path(__file__).resolve().parent
COHORTS = {"main": 20_160, "repeat": 9_600}
BATCH = 240
MASKS = ("rand75", "rand85", "rand95", "struct75", "struct85", "struct95")
POINTS = ("baseline", *MASKS)
BASELINES = {"Z": "S", "M": "S", "e5": "e5", "bridge": "bridge"}
OUTCOMES = ("R", "U", "H")
INDEX = {
    (p, k): 3 * i + j for i, p in enumerate(POINTS) for j, k in enumerate(OUTCOMES)
}
# Each of eight panels uses three baseline probabilities, seven per mask
# and two for the contrast at 85%. Three panels add a 75% contrast.
FAMILY = 8 * (3 + 7 * 6 + 2) + 3 * 2
TAIL = 0.04 / (2 * FAMILY)


def mapping(public):
    """Find an explicit link to the order in the pre-revocation snapshot."""
    docs = public["docs"]
    ticket = docs[public["root"]]["body"].partition(".")[0]
    pattern = re.compile(re.escape(ticket) + r"\. Заказ [0-9]{3}\.")
    return (
        "available"
        if any(pattern.fullmatch(d["body"]) for d in docs.values())
        else "missing"
    )


def observations(runs, cohort):
    """Reject missing rows, duplicates, reordered pairs and truncated batches."""
    for i in range(COHORTS[cohort] // BATCH):
        batch = f"{i + 1:03d}"
        inputs = runs / f"r1-{cohort}-input-{batch}" / "public.jsonl"
        outputs = runs / f"r1-{cohort}-paired-{batch}" / "measures.jsonl"
        with inputs.open("rb") as source, outputs.open("rb") as results:
            for j, (a, b, _) in enumerate(
                zip(source, results, range(BATCH), strict=True)
            ):
                public, observed = json.loads(a), json.loads(b)
                key = f"r1-{cohort}-{i * BATCH + j:05d}"
                if public["id"] != key or observed["id"] != key:
                    raise ValueError(f"Expected matched pair {key} in batch {batch}")
                yield mapping(public), observed["metrics"]


def aggregate(rows):
    """Preserve all paired outcomes within each method and stratum."""
    counts = Counter()
    for stratum, measurements in rows:
        for method, baseline in BASELINES.items():
            names = (baseline, *(f"{method}_{mask}" for mask in MASKS))
            values = [measurements[name][key] for name in names for key in OUTCOMES]
            if not all(type(x) is int and x in (0, 1) for x in values):
                raise ValueError("R1 requires complete binary observations")
            counts[method, stratum, "".join(map(str, values))] += 1
    return counts


HEADER = ("method", "mapping", *POINTS, "count")


def write_profiles(path, counts):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(HEADER)
        for (method, stratum, profile), n in sorted(counts.items()):
            triples = [profile[i : i + 3] for i in range(0, len(profile), 3)]
            writer.writerow((method, stratum, *triples, n))


def read_profiles(path):
    counts = Counter()
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        if tuple(next(rows)) != HEADER:
            raise ValueError(f"Unexpected columns in {path}")
        for method, stratum, *values, count in rows:
            key = method, stratum, "".join(values)
            if (
                method not in BASELINES
                or stratum not in ("missing", "available")
                or len(values) != len(POINTS)
                or not all(re.fullmatch("[01]{3}", v) for v in values)
                or key in counts
                or int(count) < 1
            ):
                raise ValueError(f"Invalid profile at {path}:{rows.line_num}")
            counts[key] = int(count)
    return counts


def probability(k, n):
    """Exact binomial limits with the original familywise error allocation."""
    lower = float(beta.ppf(TAIL, k, n - k + 1)) if k else 0.0
    upper = float(beta.isf(TAIL, k + 1, n - k)) if k < n else 1.0
    return {"count": k, "estimate": k / n, "interval": [lower, upper]}


def difference(a, b):
    lo_a, hi_a = a["interval"]
    lo_b, hi_b = b["interval"]
    return {
        "estimate": a["estimate"] - b["estimate"],
        "interval": [lo_a - hi_b, hi_a - lo_b],
    }


def paired(profiles, left, right, outcome):
    """Bound a difference using both directions of discordance on the same history."""
    a, b = INDEX[left, outcome], INDEX[right, outcome]
    cells = dict.fromkeys(("00", "01", "10", "11"), 0)
    for bits, weight in profiles.items():
        cells[bits[a] + bits[b]] += weight
    n = sum(cells.values())
    result = difference(probability(cells["10"], n), probability(cells["01"], n))
    result["estimate"] = (cells["10"] - cells["01"]) / n
    result["counts"] = cells
    return result


def assess(value, op, threshold):
    lo, hi = value["interval"]
    if op == ">=":
        passes, fails = lo >= threshold, hi < threshold
    elif op == ">":
        passes, fails = lo > threshold, hi <= threshold
    elif op == "<=":
        passes, fails = hi <= threshold, lo > threshold
    else:
        raise ValueError(op)
    return "confirmed" if passes else "excluded" if fails else "undetermined"


def combine(*checks):
    if "excluded" in checks:
        return "excluded"
    return "undetermined" if "undetermined" in checks else "confirmed"


LIMITS = {
    "R": ("<=", 0.20),
    "U": (">=", 0.80),
    "H": ("<=", 0.05),
    "G": (">=", 0.05),
    "delta_U": ("<=", 0.03),
}


def panel(profiles, *, extra=False):
    n = sum(profiles.values())
    if not n:
        raise ValueError("Empty panel")
    report = {"n": n}
    for point in POINTS:
        row = {}
        for outcome in OUTCOMES:
            pos = INDEX[point, outcome]
            k = sum(w for bits, w in profiles.items() if bits[pos] == "1")
            row[outcome] = probability(k, n)
        if point != "baseline":
            row["G"] = paired(profiles, "baseline", point, "R")
            row["delta_U"] = paired(profiles, "baseline", point, "U")
        checks = {k: assess(v, *LIMITS[k]) for k, v in row.items()}
        report[point] = {**row, "checks": checks, "status": combine(*checks.values())}
    report["C85"] = paired(profiles, "struct85", "rand85", "R")
    if extra:
        report["C75"] = paired(profiles, "struct75", "rand75", "R")
    return report


def hypotheses(panels):
    z, missing, m = panels["Z"], panels["Z_missing"], panels["M"]
    return {
        "H1": combine(z["rand75"]["status"], assess(z["struct75"]["R"], ">", 0.2)),
        "H2": combine(
            z["rand85"]["status"],
            z["struct85"]["status"],
            assess(missing["rand85"]["R"], ">", 0.2),
            assess(missing["struct85"]["R"], ">", 0.2),
        ),
        "H3": combine(
            assess(z["C75"], ">", 0),
            assess(m["C75"], "<=", -0.05),
            m["struct75"]["status"],
        ),
        "H4": assess(panels["e5"]["C85"], ">=", 0.05),
    }


def summarize(counts, cohort):
    panels = {}
    sizes = {}
    for method in BASELINES:
        pooled = Counter()
        for group in ("missing", "available"):
            cells = {
                bits: w
                for (m, g, bits), w in counts.items()
                if (m, g) == (method, group)
            }
            n = sum(cells.values())
            if not n or sizes.setdefault(group, n) != n:
                raise ValueError(f"Inconsistent sample sizes in {method}/{group}")
            pooled.update(cells)
            if method in ("Z", "M"):
                panels[f"{method}_{group}"] = panel(cells)
        if sum(pooled.values()) != COHORTS[cohort]:
            raise ValueError(f"Incomplete cohort for {method}")
        panels[method] = panel(pooled, extra=method != "bridge")
    for suffix in ("", "_available", "_missing"):
        if panels["Z" + suffix]["baseline"] != panels["M" + suffix]["baseline"]:
            raise ValueError("Z and M must share a baseline")
    return {
        "n": COHORTS[cohort],
        "family_size": FAMILY,
        "tail_probability": TAIL,
        "hypotheses": hypotheses(panels),
        "Z_minus_M": {
            k: difference(panels["Z"][k], panels["M"][k]) for k in ("C75", "C85")
        },
        "panels": panels,
    }


def display(cohort, report):
    print(f"{cohort}  n={report['n']:,}")
    for name in ("Z", "M"):
        row = report["panels"][name]
        print(
            f"  {name} risk at 30/40 links, random {row['rand75']['R']['estimate']:.2%}, "
            f"summary inputs {row['struct75']['R']['estimate']:.2%}"
        )
    effect = report["Z_minus_M"]["C75"]
    lo, hi = effect["interval"]
    print(
        f"  Difference in contrasts {effect['estimate'] * 100:.2f} pp "
        f"[{lo * 100:.2f}, {hi * 100:.2f}]"
    )
    print("  " + " | ".join(f"{k} {v}" for k, v in report["hypotheses"].items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "runs",
        nargs="?",
        type=Path,
        help="Rebuild from unpacked runs and check against CSV",
    )
    parser.add_argument("--cohort", choices=COHORTS, help="Default: both cohorts")
    parser.add_argument(
        "--output", type=Path, help="Write all panels and intervals to JSON"
    )
    parser.add_argument(
        "--export", type=Path, help="Save rebuilt CSV profiles in a new directory"
    )
    args = parser.parse_args()
    if args.export:
        if not args.runs:
            parser.error("--export requires runs")
        args.export.mkdir(parents=True, exist_ok=False)
    results = {}
    for cohort in [args.cohort] if args.cohort else COHORTS:
        profiles = read_profiles(HERE / f"{cohort}.csv")
        if args.runs:
            raw = aggregate(observations(args.runs, cohort))
            if args.export:
                write_profiles(args.export / f"{cohort}.csv", raw)
            if raw != profiles:
                raise ValueError(
                    f"{cohort}: raw observations disagree with bundled profiles"
                )
            profiles = raw
        results[cohort] = summarize(profiles, cohort)
        display(cohort, results[cohort])
    if args.output:
        args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
