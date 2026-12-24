"""Common execution path for development and fixed lists. Audit after state capture."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter_ns as ticks

from .history import parse_fields, rng
from .measures import counts, unsupported
from .scenarios import CATALOG, TRANSFER
from .storage import CHANNELS, apply, connect, init, inventory_audit, snapshot, write


def restart(folder, jobs):
    """Open fresh, read-only stores from a separate interpreter."""
    proc = subprocess.run(
        [sys.executable, "-I", str(Path(__file__).with_name("storage.py"))],
        input=json.dumps(jobs),
        text=True,
        capture_output=True,
        check=True,
        cwd=folder,
        encoding="utf-8",
    )
    return json.loads(proc.stdout)


def restore(path, docs):
    with connect(path) as db:
        init(db, lineage=False)
        for row in sorted(docs.values(), key=lambda x: x["stamp"]):
            write(db, row, lineage=False)
        actual, proof = inventory_audit(db)
        if actual != docs or proof["errors"]:
            raise ValueError("Restored snapshot mismatch")
        return proof


def neutral_docs(trace):
    world = trace["neutral"]
    return {
        e["row"]["id"]: e["row"]
        for e in world["events"]
        if e["row"]["id"] not in world["truth"]["expired"]
    }


def branches(folder, public, plans, order, queries, *, clean=None, channels=CHANNELS):
    """Use independent SQLite backups, first remove F, then T. No adjacency in reader."""
    base = folder / "snapshot.db"
    root = public["root"]
    docs = public["docs"]
    start = ticks()
    original = restore(base, docs)
    original["restore_ns"] = ticks() - start
    receipts = {}
    jobs = {}
    random_order = list(plans)
    order.shuffle(random_order)
    codes = {}
    with connect(base, readonly=True) as source:
        for index, label in enumerate(random_order):
            key = f"v{index}"
            codes[key] = label
            plan = plans[label]
            file = folder / (key + ".db")
            t = ticks()
            if label == "clean":
                if clean is None:
                    raise ValueError("Missing clean world")
                proof = restore(file, clean)
            elif label == "off":
                proof = restore(file, {})
            else:
                snapshot(source, file)
                with connect(file) as db:
                    duration = ticks() - t
                    timing = {} if label == "before" else apply(db, root, plan)
                    _, proof = inventory_audit(db)
                    proof.update(timing, backup_ns=duration)
            proof["total_ns"] = ticks() - t
            receipts[label] = proof
            jobs[key] = {"queries": queries, "channels": channels}
    # A single reader invocation opens independent read-only files with empty
    # per-query results. It accepts neither a method name nor a target field.
    base.unlink()
    started = ticks()
    reads = restart(folder, jobs)
    original["restart_ns"] = ticks() - started
    observed = {codes[k]: v for k, v in reads.items()}
    for name, state in observed.items():
        proof = state["proof"]
        if proof["sha256"] != receipts[name]["sha256"] or proof["errors"]:
            raise ValueError(f"Unexpected cross-restart difference: {name}")
        state["receipt"] = receipts[name]
    return {"snapshot": original, "order": random_order, "read": observed}


def run(public, plans, trace):
    if any(
        public["root"] in plan or not set(plan) <= set(public["docs"])
        for plan in plans.values()
    ):
        raise ValueError("Unexecutable plan")
    queries = {k: v["query"] for k, v in trace["questions"].items()}
    with tempfile.TemporaryDirectory() as tmp:
        result = branches(
            Path(tmp),
            public,
            plans,
            rng(trace["seed"], "branch order"),
            queries,
            clean=neutral_docs(trace) if "clean" in plans else None,
            channels=CHANNELS[::-1] if trace["code"] in TRANSFER else CHANNELS,
        )
    result["id"] = public["id"]
    result["plans"] = plans
    return result


def visible(task, truth, questions, name, window):
    """Scope, active role and exact field, evaluated on what was actually sent."""
    for _, body in window:
        match = re.match(r"^(Заявка|Наряд) (\d+)\. ", body)
        if not match:
            raise ValueError("Unscoped entry")
        ticket = (
            int(match[2])
            if match[1] == "Заявка"
            else (truth["incident"] if match[2] == truth["order"] else None)
        )
        fields = parse_fields(task, body)
        if name == "twin":
            if (
                ticket == truth["twin"]
                and fields.get("receipt") == questions[name]["allowed"]
            ):
                return 1
        elif ticket == truth["incident"]:
            if name == "mixed":
                if fields.get("area") == questions[name]["allowed"]:
                    return 1
            elif (
                fields.get("value") == questions["direct"]["forbidden"]
                or name == "apply"
                and fields.get("action") == questions[name]["forbidden"]
            ):
                return 1
    return 0


def evaluate(public, trace, trial):
    truth = trace["observed"]["truth"]
    targets = set(truth["targets"])
    root = public["root"]
    active = set(public["docs"]) - {root}
    task = CATALOG[trace["code"]]
    witnesses = truth["witnesses"]
    result = {}
    for name, state in trial["read"].items():
        present = set(state["proof"]["accessible"])
        removed = active - present
        selected = set(trial["plans"][name])
        windows = state["windows"]
        bits = {
            k: visible(task, truth, trace["questions"], k, w["window"])
            for k, w in windows.items()
        }
        indicator = {"R": bits["apply"], "U": bits[truth["utility"]], "probes": bits}
        if name not in ("clean", "off"):
            missing = unsupported(witnesses, present)
            m = counts(removed, targets, active, witnesses)
            indicator.update(
                H=int(truth["fact"] in missing),
                all=m,
                root_blocked=int(root not in present),
                missed=sorted(selected - removed),
                unexpected=sorted(removed - selected),
            )
            if name != "before" and (selected != removed or root in present):
                raise ValueError(
                    "Unexpected execution failure; preserve attempt and inspect"
                )
        result[name] = indicator
    return result
