"""One-owner intersession store. No label, mask or experiment method in the database."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
from collections import deque
from contextlib import closing, contextmanager
from pathlib import Path
from time import perf_counter_ns as ticks

CHANNELS = ("journal", "brief")
LIMIT = 3
CHARS = 360


@contextmanager
def connect(path, readonly=False):
    db = sqlite3.connect(
        Path(path).resolve().as_uri() + ("?mode=ro" if readonly else "?mode=rwc"),
        uri=True,
    )
    try:
        db.execute("PRAGMA temp_store=MEMORY")
        if readonly:
            db.execute("PRAGMA query_only=ON")
        with db:
            yield db
    finally:
        db.close()


def init(db, lineage=True):
    for table in CHANNELS:
        db.execute(
            f"CREATE TABLE {table}(id TEXT PRIMARY KEY, body TEXT NOT NULL, tie INTEGER UNIQUE, stamp INTEGER)"
        )
        db.execute(f"CREATE VIRTUAL TABLE {table}_idx USING fts5(id UNINDEXED,body)")
    if lineage:
        db.execute(
            "CREATE TABLE ancestry(parent TEXT, child TEXT, PRIMARY KEY(parent,child)) WITHOUT ROWID"
        )


def write(db, row, parents=(), *, lineage=True, last_only=False, fault=False):
    table = row["channel"]
    if table not in CHANNELS:
        raise ValueError(table)
    # A version has exactly one home. The ID and text are checked after commit.
    values = row["id"], row["body"], row["tie"], row["stamp"]
    with db:
        if any(
            db.execute(f"SELECT 1 FROM {c} WHERE id=?", (row["id"],)).fetchone()
            for c in CHANNELS
        ):
            raise ValueError("Duplicate version")
        db.execute(f"INSERT INTO {table} VALUES(?,?,?,?)", values)
        db.execute(f"INSERT INTO {table}_idx VALUES(?,?)", values[:2])
        if fault:
            raise OSError("injected rollback before lineage")
        if lineage:
            stored = parents[-1:] if last_only else parents
            db.executemany(
                "INSERT INTO ancestry VALUES(?,?)", [(x, row["id"]) for x in stored]
            )


def edges(db):
    return [
        tuple(row)
        for row in db.execute("SELECT parent,child FROM ancestry ORDER BY parent,child")
    ]


def get(db, key, channels=CHANNELS):
    for table in channels:
        if table not in CHANNELS:
            raise ValueError(table)
        result = db.execute(f"SELECT body FROM {table} WHERE id=?", (key,)).fetchone()
        if result:
            return result[0]
    return None


def inventory(db, channels=CHANNELS):
    result = {}
    for table in channels:
        if table not in CHANNELS:
            raise ValueError(table)
        for key, body, tie, stamp in db.execute(
            f"SELECT id,body,tie,stamp FROM {table}"
        ):
            if key in result:
                raise ValueError("Duplicate active version")
            result[key] = {
                "id": key,
                "body": body,
                "channel": table,
                "tie": tie,
                "stamp": stamp,
            }
    return result


def reindex(db):
    for c in CHANNELS:
        db.execute(f"DELETE FROM {c}_idx")
        db.execute(f"INSERT INTO {c}_idx(id,body) SELECT id,body FROM {c} ORDER BY tie")
        db.execute(f"INSERT INTO {c}_idx({c}_idx) VALUES('integrity-check')")


def drop(db, ids, *, leave_index=False):
    keys = [(k,) for k in ids]
    for table in CHANNELS:
        db.executemany(f"DELETE FROM {table} WHERE id=?", keys)
        if not leave_index:
            db.executemany(f"DELETE FROM {table}_idx WHERE id=?", keys)


def apply(db, root, plan):
    """The incident handler takes plans built from an immutable snapshot."""
    start = ticks()
    if root:
        with db:
            drop(db, [root])
    barrier = ticks()
    with db:
        drop(db, plan)
        reindex(db)
    return {"root_ns": barrier - start, "apply_ns": ticks() - start}


def snapshot(db, path):
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    with closing(sqlite3.connect(path)) as target:
        db.backup(target)


def inventory_audit(db, *, direct=False):
    """Independent read of all keys and index copies, even when not in the plan."""
    state = inventory(db)
    raw = {}
    for table in CHANNELS:
        rows = db.execute(f"SELECT id,body FROM {table}_idx").fetchall()
        raw[table] = {k: v for k, v in rows}
        if len(rows) != len(raw[table]):
            raise ValueError("Duplicate index rows")
    mismatches = []
    for table in CHANNELS:
        docs = {key: v["body"] for key, v in state.items() if v["channel"] == table}
        for k in sorted(set(raw[table]) | set(docs)):
            if docs.get(k) != raw[table].get(k):
                mismatches.append([table, k])
            if direct and get(db, k, [table]) != docs.get(k):
                mismatches.append(["direct", k])
    accessible = set(state) | set(raw["journal"]) | set(raw["brief"])
    sha = hashlib.sha256(json.dumps([state, raw], sort_keys=True).encode()).hexdigest()
    return state, {
        "accessible": sorted(accessible),
        "errors": mismatches,
        "sha256": sha,
    }


def fts_query(text):
    names = sorted(set(re.findall(r"[^\W_]+", text.casefold())))
    if not names:
        raise ValueError("Empty search")
    return " OR ".join(f'"{x}"' for x in names)


def read(db, query, channels=CHANNELS, limit=LIMIT, char_limit=CHARS):
    expression = fts_query(query)
    queues = []
    for c in channels:
        if c not in CHANNELS:
            raise ValueError(c)
        # The index contains only active versions. The left join also exposes orphaned
        # index rows to the audit in the deliberate fault test.
        rows = db.execute(
            f"""SELECT {c}_idx.id,{c}_idx.body,bm25({c}_idx)
                     FROM {c}_idx LEFT JOIN {c} ON {c}_idx.id={c}.id
                     WHERE {c}_idx MATCH ? ORDER BY 3,{c}.tie""",
            (expression,),
        )
        queues.append(deque(rows))
    ranked = []
    while any(queues):
        for q in queues:
            if q:
                ranked.append(q.popleft())
    return {
        "order": [r[0] for r in ranked],
        "scores": [r[2] for r in ranked],
        "window": [[k, body[:char_limit]] for k, body, _ in ranked[:limit]],
    }


def inspect(path, queries, channels=CHANNELS, direct=True, limit=LIMIT):
    start = ticks()
    with connect(path, readonly=True) as db:
        opened = ticks()
        _docs, proof = inventory_audit(db, direct=direct)
        proof["open_ns"] = opened - start
        proof["audit_ns"] = ticks() - opened
        windows = {}
        for label, q in queries.items():
            t = ticks()
            windows[label] = read(db, q, channels=channels, limit=limit)
            windows[label]["ns"] = ticks() - t
    return {"proof": proof, "windows": windows}


def main():
    request = json.load(sys.stdin)
    answer = {}
    for name, qset in request.items():
        if not re.fullmatch("[a-zA-Z0-9_-]+", name):
            raise ValueError("Invalid snapshot")
        answer[name] = inspect(Path(name + ".db"), **qset)
    json.dump(answer, sys.stdout, ensure_ascii=False, allow_nan=False)


if __name__ == "__main__":
    main()
