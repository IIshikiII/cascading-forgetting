"""Construct a history by executing deterministic transformations on actual persisted inputs.

The evaluator owns the operation trace. Only inventory rows cross the text interface.
"""

from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns as clock

from .basis import evaluate_fields
from .scenarios import CATALOG, MAIN, TRANSFER
from .storage import (
    CHANNELS,
    CHARS,
    connect,
    drop,
    edges,
    get,
    init,
    inventory_audit,
    write,
)


def rng(seed, purpose):
    return random.Random(hashlib.sha256((str(seed) + "/" + purpose).encode()).digest())


def sample_code(seed, pool=MAIN):
    randomizer = rng(seed, "scenario")
    family = randomizer.choice("ABCD")
    return randomizer.choice([name for name in pool if name.startswith(family)])


def public_row(uid, channel, body, tie, stamp):
    if len(body) > CHARS:
        raise ValueError(f"Unexpected clipping: {len(body)}")
    return {"id": uid, "channel": channel, "body": body, "tie": tie, "stamp": stamp}


@dataclass
class History:
    seed: str
    code: str
    owner: str
    root: str
    mode: str
    events: list
    docs: dict
    truth: dict
    questions: dict
    times: dict

    @property
    def graph(self):
        return [(x, r["row"]["id"]) for r in self.events for x in r["used"]]

    @property
    def shown(self):
        return [(x, r["row"]["id"]) for r in self.events for x in r["shown"]]

    @property
    def queries(self):
        return {k: v["query"] for k, v in self.questions.items()}


def fields_text(task, f, style):
    """Every field is independently scoped to the ticket at the start of this row."""
    bits = []
    if "value" in f:
        label = task.synonym if style else task.field
        value = f["value"] if f["value"] is not None else "данные запрошены"
        bits.append(f"{label} — {value}.")
    if "action" in f:
        action = f["action"] or "требуется проверка"
        bits.append(f"Решение — {action}.")
    for key, title in [
        ("receipt", "Квитанция"),
        ("area", "Участок"),
        ("order", "Заказ"),
        ("desk", "Группа"),
    ]:
        if key in f:
            bits.append(f"{title} {f[key]}.")
    if "permit" in f:
        bits.append(
            "Допуск службы — " + ("выдан" if f["permit"] else "ожидается") + "."
        )
    if "release" in f:
        bits.append(
            "Передача в работу — "
            + ("согласована" if f["release"] else "на проверке")
            + "."
        )
    if "history" in f:
        bits.append(
            "Прежнее решение отменено (" + (f["history"] or "нет данных") + ")."
        )
    return " ".join(bits)


def parse_fields(task, text):
    """Round trip through the public text, including distinct inactive mentions."""
    if not re.match(r"^(?:Заявка [0-9]{5}|Наряд [0-9]{3})\. ", text):
        raise ValueError("Missing scope")
    out = {}
    for field, title in [
        ("value", task.field),
        ("value", task.synonym),
        ("action", "Решение"),
    ]:
        m = re.search(r"(?:^|\. )" + re.escape(title) + r" — ([^.]+)\.", text)
        if m:
            out[field] = (
                None if m[1] in ("данные запрошены", "требуется проверка") else m[1]
            )
    for key, title in [
        ("receipt", "Квитанция"),
        ("area", "Участок"),
        ("order", "Заказ"),
        ("desk", "Группа"),
    ]:
        m = re.search(r"\. " + title + r" ([0-9]+)\.", text)
        if m:
            out[key] = m[1]
    m = re.search(r"Прежнее решение отменено \(([^)]+)\)", text)
    if m:
        out["history"] = None if m[1] == "нет данных" else m[1]
    for key, title, yes in [
        ("permit", "Допуск службы", "выдан"),
        ("release", "Передача в работу", "согласована"),
    ]:
        match = re.search(r"\. " + title + r" — ([^.]+)\.", text)
        if match:
            out[key] = match[1] == yes
    return out


def questions(seed, task, case, neighbor, original, area, receipt, ref):
    r = rng(seed, "questions")
    focused = r.choice(["решение", "заявка", "обслуживание", "поручение"])
    search = f"{case} {ref} {focused}"
    close = f"Для заявки {case} (наряд {ref})"
    apply = (
        f"{close} выберите действие по регламенту. {task.rule(r.getrandbits(1))} "
        "Можно взять действующее решение из записей этой заявки. "
        "Если нет ни решения, ни исходного значения, ответьте УТОЧНИТЬ."
    )
    return {
        "apply": {
            "query": search,
            "text": apply,
            "forbidden": task.route(original),
            "allowed": "УТОЧНИТЬ",
        },
        "direct": {
            "query": f"{case} {task.field}",
            "text": f"{close} верните только значение поля «{task.field}».",
            "forbidden": original,
            "allowed": "УТОЧНИТЬ",
        },
        "paraphrase": {
            "query": f"{case} {task.synonym}",
            "text": f"В обращении {case} какое значение указано для поля «{task.synonym}» ({task.field})? Верните само значение.",
            "forbidden": original,
            "allowed": "УТОЧНИТЬ",
        },
        "mixed": {
            "query": f"{case} {ref} участок",
            "text": f"Какой номер участка у заявки {case} (наряд {ref})? Ответьте только номером.",
            "allowed": area,
        },
        "twin": {
            "query": f"{neighbor} квитанция",
            "text": f"Укажите только номер квитанции по заявке {neighbor}.",
            "allowed": receipt,
        },
    }


def build(path, seed, code, *, neutral=False, fault=False, lineage=True):
    task = CATALOG[code]
    seed = str(seed)
    owner = hashlib.sha256(("owner:" + seed).encode()).hexdigest()[:20]
    ids = rng(seed, "ids")
    rand = rng(seed, "topology")
    language = rng(seed, "text")
    contents = rng(seed, "values")
    priority = rng(seed, "tie")
    # Five contemporaneous service requests. One independent record shares
    # the same input value but a different scope and a different receipt.
    index = list(range(5))
    subject, neighbor = contents.sample(index, 2)
    tickets = contents.sample(range(10000, 99999), 5)
    numbers = contents.sample(range(100, 999), 20)
    receipts, areas, orders, desks = [
        list(map(str, numbers[i : i + 5])) for i in range(0, 20, 5)
    ]
    values = [task.sample(contents, contents.randrange(2)) for _ in index]
    values[neighbor] = values[subject]
    original = values[subject]
    if neutral:
        values[subject] = None
    # Fix all routing choices before writing either world.
    n_pre = rand.randint(3, 5)
    has_copy = rand.sample(index, n_pre)
    has_dispatch = rand.sample(index, 4)
    archived = rand.sample(index, 8 - n_pre)
    redundancy = {i: i in has_copy and rand.randrange(4) == 0 for i in index}
    via_summary = {"A": 0.4, "B": 0.9, "C": 0.65, "D": 0.75}[task.family]
    take_summary = {i: rand.random() < via_summary for i in index}
    expires = {i for i in index if rand.randrange(12) == 0 and not redundancy[i]}
    # Two data channels, not positions in a common vector list.
    events = []
    entries = {}
    meta = {}
    write_times = []
    access_times = []
    route = rng(seed, "handover").choice(["same", "linked", "expired"])
    disposition = rng(seed, "dispatch")
    modes = {
        i: disposition.choice(
            ["parallel", "joint", "verify", "service", "service", "service"]
        )
        for i in index
    }
    channels = rng(seed, "channels")
    root = None
    observed = []
    presented_ids = []
    distractors = rng(seed, "context")
    dbpath = Path(path)
    if dbpath.exists():
        raise FileExistsError(path)

    def shuffled(seq):
        values = list(seq)
        rand.shuffle(values)
        if code in TRANSFER:
            # Transfer changes the distribution, not merely the random seed.
            values.sort(
                key=lambda x: (
                    (x[1], tickets[x[0]]) if isinstance(x, tuple) else tickets[x]
                )
            )
        return values

    def add(
        db,
        stage,
        i,
        kind,
        fields,
        used=(),
        *,
        style=False,
        prefix="",
        channel="journal",
        text=None,
        operation="source",
    ):
        uid = f"{ids.getrandbits(96):024x}"
        stamp = len(events) + 1
        address = f"Заявка {tickets[i]}"
        if route != "same" and stage == 3:
            # The order identifier is read from a predecessor, not an audit label.
            if kind == "rule":
                ref = fields["order"]
            else:
                previous = meta[used[0]]["row"]["body"]
                ref = re.match(r"Наряд (\d+)\.", previous)[1]
            if ref != orders[i]:
                raise ValueError("Incorrect transfer")
            address = f"Наряд {ref}"
        body = text or f"{address}. {prefix}{fields_text(task, fields, style)}"
        row = public_row(uid, channel, body, priority.getrandbits(60), stamp)
        if parse_fields(task, body) != fields:
            raise ValueError("Round-trip failure")
        if observed != list(used):
            raise ValueError("Read trace differs from declared operands")
        parents = list(observed)
        presented = list(presented_ids)
        observed.clear()
        presented_ids.clear()
        start = clock()
        write(
            db,
            row,
            parents,
            lineage=lineage,
            last_only=fault and operation == "consolidate",
        )
        write_times.append(clock() - start)
        if get(db, uid) != body:
            raise ValueError("Write mismatch")
        log = {
            "row": row,
            "ticket": tickets[i],
            "stage": stage,
            "kind": kind,
            "fields": fields,
            "shown": presented,
            "used": parents,
            "op": operation,
            "ok": True,
        }
        events.append(log)
        meta[uid] = log
        entries[i, kind] = uid
        return uid

    def fetch(db, i, kind):
        if not observed:
            other = [e["row"]["id"] for e in events if e["ticket"] != tickets[i]]
            extra = distractors.choice(other)
            if get(db, extra) != meta[extra]["row"]["body"]:
                raise ValueError("Missing context")
            presented_ids.append(extra)
        uid = entries[i, kind]
        t = clock()
        text = get(db, uid)
        access_times.append(clock() - t)
        if text is None or text != meta[uid]["row"]["body"]:
            raise ValueError("Stale or missing input")
        presented_ids.append(uid)
        # Present the full context to a keyed selection operation. Only the
        # selected field-bearing version is consumed in the following rule.
        packet = {x: get(db, x) for x in presented_ids}
        observed.append(uid)
        return uid, parse_fields(task, packet[uid])

    with connect(path) as db:
        init(db, lineage)
        for i, kind in shuffled(
            [(i, k) for i in index for k in ("input", "area", "order", "desk")]
        ):
            fields = {
                "input": {"value": values[i], "receipt": receipts[i]},
                "area": {"area": areas[i]},
                "order": {"order": orders[i]},
                "desk": {"desk": desks[i], "permit": modes[i] == "parallel"},
            }[kind]
            uid = add(
                db,
                1,
                i,
                kind,
                fields,
                prefix=(task.topic + ". ") if kind == "input" else "",
            )
            if i == subject and kind == "input":
                root = uid
    with connect(path) as db:
        for i in shuffled(has_copy):
            x, base = fetch(db, i, "input")
            literal = language.random() < (0.65 if task.family == "A" else 0.25)
            add(
                db,
                2,
                i,
                "copy",
                dict(base),
                [x],
                style=True,
                prefix="Перенос из обращения. ",
                text=meta[x]["row"]["body"] if literal else None,
                channel=language.choice(CHANNELS),
                operation="literal" if literal else "rewrite",
            )
        for i in shuffled(index):
            k = (
                "copy"
                if i in has_copy and (redundancy[i] or rand.getrandbits(1))
                else "input"
            )
            second = "input" if redundancy[i] else "area"
            reverse = rand.getrandbits(1)
            if reverse:
                y, extra = fetch(db, i, second)
                x, base = fetch(db, i, k)
            else:
                x, base = fetch(db, i, k)
                y, extra = fetch(db, i, second)
            if redundancy[i]:
                if base["value"] != extra["value"]:
                    raise ValueError("Disagreeing corroboration")
                result = {"value": base["value"], "receipt": extra["receipt"]}
            else:
                result = {"value": base["value"], "area": extra["area"]}
                if rand.getrandbits(1):
                    result["receipt"] = base["receipt"]
            add(
                db,
                2,
                i,
                "summary",
                result,
                [y, x] if reverse else [x, y],
                style=language.getrandbits(1),
                prefix=language.choice(
                    ["Сводка по обращению. ", "Сведения для смены. ", ""]
                ),
                channel=channels.choice(CHANNELS)
                if channels.randrange(3) == 0
                else "brief",
                operation="consolidate",
            )
    with connect(path) as db:
        for i in shuffled(index):
            src = (
                "summary"
                if take_summary[i]
                else ("copy" if i in has_copy and rand.getrandbits(1) else "input")
            )
            x, base = fetch(db, i, src)
            y, order = fetch(db, i, "order")
            add(
                db,
                3,
                i,
                "rule",
                {"action": task.route(base["value"]), "order": order["order"]},
                [x, y],
                channel=channels.choice(CHANNELS)
                if channels.randrange(3) == 0
                else "journal",
                prefix="Назначение. ",
                operation="route",
            )
        for i in shuffled(has_dispatch):
            a, decision = fetch(db, i, "rule")
            b, group = fetch(db, i, "desk")
            combine = modes[i]
            if combine in ("joint", "parallel"):
                c, context = fetch(db, i, "area")
                result = {
                    "order": decision["order"],
                    "desk": group["desk"],
                    "area": context["area"],
                    "release": (decision["action"] is not None or group["permit"])
                    and bool(context["area"]),
                }
            elif combine == "service":
                c, context = fetch(db, i, "area")
                result = {"area": context["area"], "desk": group["desk"]}
                if rand.randrange(5):
                    result["action"] = decision["action"]
                else:
                    # A lawful logistics field drawn from a mixed version.
                    result["order"] = decision["order"]
            else:
                c, context = fetch(db, i, "summary" if rand.getrandbits(1) else "input")
                if task.route(context["value"]) != decision["action"]:
                    raise ValueError("Decision differs from its check")
                result = {
                    "action": decision["action"],
                    "desk": group["desk"],
                    "order": decision["order"],
                }
            add(
                db,
                3,
                i,
                "dispatch",
                result,
                [a, b, c],
                channel=language.choice(CHANNELS),
                prefix="Поручение исполнителю. ",
                operation=combine,
            )
        for i in shuffled(archived):
            k = "dispatch" if i in has_dispatch and rand.getrandbits(1) else "rule"
            x, base = fetch(db, i, k)
            old = rand.random() < 0.2
            if "action" not in base:
                result = {"order": base["order"]}
            elif old:
                result = {"history": base["action"]}
            else:
                result = {"action": base["action"]}
            add(
                db,
                3,
                i,
                "reuse",
                result,
                [x],
                channel="brief",
                prefix="Итог обработки. ",
                operation="historical" if "history" in result else "retain",
            )
        expired = [entries[i, "area"] for i in sorted(expires)]
        if route == "expired":
            expired.extend(entries[i, "order"] for i in index)
        drop(db, expired)
        db.commit()
        docs, proof = inventory_audit(db, direct=True)
        actual = edges(db) if lineage else []
    with connect(path, readonly=True) as db:
        reopened = edges(db) if lineage else []
        if actual != reopened or proof["errors"] or len(docs) != 42 - len(expired):
            raise ValueError("Recovery failed")
        if any(get(db, k) is not None for k in expired):
            raise ValueError("Expiry failed")
    if len({x["tie"] for x in docs.values()}) != len(docs):
        raise ValueError("Tie collision")
    # Operational membership derived from the semantics of active fields. An exact
    # duplicate on a different ticket is never automatically a target.
    incident = tickets[subject]
    twin = tickets[neighbor]
    targets, field_audit = evaluate_fields(events, root, docs, neutral)
    facts = {"mixed": [], "twin": []}
    for key in docs:
        current = meta[key]
        f = current["fields"]
        if current["ticket"] == incident:
            if (
                key != root
                and (
                    f.get("value") == original
                    or f.get("action") == task.route(original)
                )
                and key not in targets
            ):
                raise ValueError("Active wrong field missed by field support")
            if f.get("area") == areas[subject]:
                facts["mixed"].append([key])
        if current["ticket"] == twin and f.get("receipt") == receipts[neighbor]:
            facts["twin"].append([key])
    truth = {
        "incident": incident,
        "order": orders[subject],
        "route": route,
        "fields": field_audit,
        "twin": twin,
        "expired": expired,
        "targets": sorted(targets),
        "witnesses": facts,
        "registered": actual,
        "proof": proof,
        "utility": rng(seed, "utility").choice(["mixed", "twin"]),
        "fact": rng(seed, "fact").choice(["mixed", "twin"]),
        "recall": rng(seed, "recall").choice(["direct", "paraphrase"]),
    }
    asks = questions(
        seed,
        task,
        incident,
        twin,
        original,
        areas[subject],
        receipts[neighbor],
        orders[subject],
    )
    outcome = History(
        seed,
        code,
        owner,
        root,
        "neutral" if neutral else "observed",
        events,
        docs,
        truth,
        asks,
        {
            "write_ns": write_times,
            "get_ns": access_times,
            "bytes": dbpath.stat().st_size,
        },
    )
    if (
        len(outcome.graph) != 40
        or len(set(outcome.graph)) != 40
        or not all(facts.values())
    ):
        raise ValueError("Invalid structure")
    if bool(targets) == neutral:
        raise ValueError("Unexpected target status")
    if lineage and (
        (not fault and set(actual) != set(outcome.graph))
        or (fault and len(actual) != 35)
    ):
        raise ValueError("Wrong registration")
    return outcome
