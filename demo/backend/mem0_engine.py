"""Shared revocation planning, captured rankings and optional live Mem0 snapshots."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import threading
from collections import defaultdict, deque
from contextlib import closing
from pathlib import Path
from typing import TYPE_CHECKING, Any

from graph_spec import MASKS, PRESET_QUERIES, STRATEGIES

if TYPE_CHECKING:
    from mem0 import Memory

BACKEND_DIR = Path(__file__).resolve().parent
DEMO_DIR = BACKEND_DIR.parent
DATA_DIR = DEMO_DIR / "data"
CORPUS_PATH = DATA_DIR / "corpus.json"
MASTER_MEM0_DIR = DATA_DIR / "mem0_master"
SNAPSHOTS_DIR = DATA_DIR / "mem0_snapshots"
COLLECTION_NAME = "compliance_memory"
USER_ID = "compliance_agent"
SEARCH_TOP_K = 3


class DisabledMem0LLM:
    """Guarantees Mem0 never performs hidden LLM calls during infer=False operations."""

    def __init__(self, config=None):
        self.calls = 0

    def generate_response(self, *args, **kwargs):
        self.calls += 1
        raise RuntimeError("Mem0 internal LLM is disabled; real LLM runs at the agent layer.")


def _register_mem0_providers() -> None:
    from mem0.utils.factory import EmbedderFactory, LlmFactory

    EmbedderFactory.provider_to_class["langchain"] = "e5_embedder.E5Mem0Embedder"
    LlmFactory.register_provider("langchain", "mem0_engine.DisabledMem0LLM")


def _open_mem0(folder: Path) -> Memory:
    import os

    os.environ["MEM0_TELEMETRY"] = "False"
    from e5_embedder import EMBEDDING_DIMS
    from mem0 import Memory

    _register_mem0_providers()
    return Memory.from_config(
        {
            "llm": {"provider": "langchain", "config": {}},
            "embedder": {"provider": "langchain", "config": {"embedding_dims": EMBEDDING_DIMS}},
            "vector_store": {
                "provider": "qdrant",
                "config": {
                    "collection_name": COLLECTION_NAME,
                    "path": str(folder / "qdrant"),
                    "embedding_model_dims": EMBEDDING_DIMS,
                    "on_disk": True,
                },
            },
            "history_db_path": str(folder / "history.sqlite3"),
        }
    )


def _scroll_inventory(memory: Memory, uuid_to_node: dict[str, str]) -> dict[str, str]:
    client = memory.vector_store.client
    active: dict[str, str] = {}
    cursor = None
    while True:
        page, cursor = client.scroll(
            COLLECTION_NAME,
            limit=16,
            offset=cursor,
            with_payload=True,
            with_vectors=False,
        )
        for item in page:
            nid = uuid_to_node.get(item.id)
            if nid:
                active[nid] = item.payload.get("data", "")
        if cursor is None:
            break
    return active


def _audit_sqlite_history(history_path: Path, uuid_to_node: dict[str, str]) -> dict[str, Any]:
    events: dict[str, int] = defaultdict(int)
    leaked_deleted: list[dict[str, str]] = []
    with closing(sqlite3.connect(f"file:{history_path}?mode=ro", uri=True)) as db:
        for mem_id, old_mem, new_mem, event, is_del in db.execute(
            "SELECT memory_id, old_memory, new_memory, event, is_deleted FROM history ORDER BY rowid"
        ):
            events[event] += 1
            if event == "DELETE" and old_mem:
                nid = uuid_to_node.get(mem_id, mem_id)
                leaked_deleted.append(
                    {
                        "node_id": nid,
                        "memory_id": mem_id,
                        "old_memory": old_mem,
                    }
                )
    return {
        "events": dict(events),
        "leaked_deleted_count": len(leaked_deleted),
        "leaked_deleted": leaked_deleted,
    }


def _descendants(root: str, edges: list[tuple[str, str]]) -> set[str]:
    adj: dict[str, list[str]] = defaultdict(list)
    for u, v in edges:
        adj[u].append(v)
    seen = {root}
    q = deque([root])
    while q:
        cur = q.popleft()
        for nxt in adj[cur]:
            if nxt not in seen:
                seen.add(nxt)
                q.append(nxt)
    return seen - {root}


def _bfs_waves(
    seeds: set[str],
    visible_edges: list[tuple[str, str]],
    missing_edges: set[tuple[str, str]],
    false_edges: set[tuple[str, str]],
    already_visited: set[str],
) -> tuple[
    list[dict[str, Any]], set[str], list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]
]:
    """Run hop-by-hop BFS from seeds, recording waves, traversed/blocked/false edges."""
    adj: dict[str, list[str]] = defaultdict(list)
    for u, v in visible_edges:
        adj[u].append(v)

    missing_adj: dict[str, list[str]] = defaultdict(list)
    for u, v in missing_edges:
        missing_adj[u].append(v)

    visited = set(already_visited) | set(seeds)
    frontier = sorted(seeds)
    waves: list[dict[str, Any]] = []
    traversed_edges: list[dict[str, str]] = []
    blocked_edges: list[dict[str, str]] = []
    hit_false_edges: list[dict[str, str]] = []
    newly_reached: set[str] = set()
    hop = 0

    while frontier:
        hop += 1
        next_frontier: list[str] = []
        hop_edges: list[dict[str, str]] = []
        hop_blocked: list[dict[str, str]] = []
        hop_false: list[dict[str, str]] = []

        for u in frontier:
            for mv in sorted(missing_adj.get(u, [])):
                edge_obj = {"source": u, "target": mv}
                if edge_obj not in blocked_edges:
                    blocked_edges.append(edge_obj)
                hop_blocked.append(edge_obj)

            for v in sorted(adj.get(u, [])):
                edge_obj = {"source": u, "target": v}
                is_false = (u, v) in false_edges
                if is_false and edge_obj not in hit_false_edges:
                    hit_false_edges.append(edge_obj)
                    hop_false.append(edge_obj)
                if v not in visited:
                    visited.add(v)
                    newly_reached.add(v)
                    next_frontier.append(v)
                    traversed_edges.append(edge_obj)
                    hop_edges.append(edge_obj)
                elif edge_obj not in traversed_edges:
                    # Also record converging diamond edges already reaching visited nodes
                    traversed_edges.append(edge_obj)
                    hop_edges.append(edge_obj)

        if next_frontier or hop_blocked:
            waves.append(
                {
                    "hop": hop,
                    "nodes": next_frontier,
                    "edges": hop_edges,
                    "blocked_edges": hop_blocked,
                    "false_edges": hop_false,
                }
            )
        frontier = sorted(next_frontier)

    return waves, newly_reached, traversed_edges, blocked_edges, hit_false_edges


class Mem0CascadeEngine:
    """Manages real Mem0/Qdrant snapshots, revocation plans, and the state matrix."""

    def __init__(self, *, live: bool = False) -> None:
        self.live = live
        if not CORPUS_PATH.exists():
            raise FileNotFoundError(f"Corpus not found at {CORPUS_PATH}.")
        self.corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
        self.nodes: dict[str, dict[str, Any]] = {n["id"]: n for n in self.corpus["nodes"]}
        self.node_order: list[str] = [n["id"] for n in self.corpus["nodes"]]
        self.true_edges: list[tuple[str, str]] = [
            (e["source"], e["target"]) for e in self.corpus["edges"]
        ]
        self.tau_work: float = float(self.corpus["tau_work"])
        self.tau_wide: float = float(self.corpus["tau_wide"])
        self.pairwise_e5: dict[str, dict[str, float]] = self.corpus["pairwise_e5"]

        self._lock = threading.RLock()
        self.node_to_uuid: dict[str, str] = {}
        self.uuid_to_node: dict[str, str] = {}
        self.precomputed_states: dict[str, dict[str, Any]] = {}
        self.custom_states: dict[str, dict[str, Any]] = {}

        if live:
            self._ensure_master_mem0()
        else:
            rows = json.loads((DATA_DIR / "retrieval.json").read_text(encoding="utf-8"))
            self._captures = {tuple(row["removed"]): row for row in rows}
        self._build_precomputed_matrix()

    def _replay_audit(self, removed: list[str]) -> dict:
        """Rehydrate stored scores and audit counts without copying local databases.

        For an unseen deletion set, filter the initial ranking. This gives at
        most three results and never invents scores for unseen replacements.
        """
        key = tuple(sorted(removed))
        capture = self._captures.get(key)
        rankings = (capture or self._captures[()])["top3"]
        top3 = {
            query: [
                {
                    "node_id": nid,
                    "opaque_id": self.nodes[nid]["opaque_id"],
                    "score": score,
                    "text": self.nodes[nid]["text"],
                }
                for nid, score in matches.items()
                if nid not in key
            ]
            for query, matches in rankings.items()
        }
        retained = capture["retained_text"] if capture else []
        return {
            "recorded": capture is not None,
            "snapshot_id": hashlib.sha256(json.dumps(list(key)).encode()).hexdigest()[:16],
            "qdrant_active_count": capture["active_count"] if capture else len(self.nodes) - len(key),
            "history_sqlite": {
                "events": capture["events"] if capture else {},
                "leaked_deleted_count": len(retained),
                "leaked_deleted": [
                    {
                        "node_id": nid,
                        "memory_id": self.nodes[nid]["opaque_id"],
                        "old_memory": self.nodes[nid]["text"],
                    }
                    for nid in retained
                ],
            },
            "preset_top3": top3,
        }

    def _audit(self, removed):
        if self.live:
            return self._snapshot_folder_for(removed)[1]
        return self._replay_audit(removed)

    def _ensure_master_mem0(self) -> None:
        from e5_embedder import OpenRouterEmbedder

        vmap_path = MASTER_MEM0_DIR / "version-map.json"
        corpus_sig = hashlib.sha256(CORPUS_PATH.read_bytes()).hexdigest()[:16]
        sig_path = MASTER_MEM0_DIR / "corpus.sig"

        if vmap_path.exists() and sig_path.exists() and sig_path.read_text().strip() == corpus_sig:
            self.node_to_uuid = json.loads(vmap_path.read_text(encoding="utf-8"))
            self.uuid_to_node = {v: k for k, v in self.node_to_uuid.items()}
            return

        if MASTER_MEM0_DIR.exists():
            shutil.rmtree(MASTER_MEM0_DIR)
        if SNAPSHOTS_DIR.exists():
            shutil.rmtree(SNAPSHOTS_DIR)
        MASTER_MEM0_DIR.mkdir(parents=True, exist_ok=True)
        SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)

        # Pre-warm batch passage embeddings for all 28 docs in ONE OpenRouter API call
        OpenRouterEmbedder.get().encode_raw(
            [self.nodes[nid]["text"] for nid in self.node_order],
            prefix="passage: ",
        )
        mem = _open_mem0(MASTER_MEM0_DIR)
        try:
            mapping: dict[str, str] = {}
            for nid in self.node_order:
                node = self.nodes[nid]
                res = mem.add(
                    [{"role": "user", "content": node["text"]}],
                    user_id=USER_ID,
                    infer=False,
                    metadata={
                        "opaque_id": node["opaque_id"],
                        "level": node["level"],
                        "branch": node["branch"],
                    },
                )
                rec = res["results"][0]
                mapping[nid] = rec["id"]
            self.node_to_uuid = mapping
            self.uuid_to_node = {v: k for k, v in mapping.items()}
            vmap_path.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
            sig_path.write_text(corpus_sig, encoding="utf-8")
        finally:
            mem.close()
            mem.vector_store.client.close()

    def _snapshot_folder_for(self, removed_nodes: list[str]) -> tuple[Path, dict[str, Any]]:
        """Materialize (or reuse by exact removal-set hash) a real Mem0/Qdrant directory."""
        key_sorted = sorted(set(removed_nodes))
        digest = hashlib.sha256(json.dumps(key_sorted).encode()).hexdigest()[:16]
        snap_dir = SNAPSHOTS_DIR / f"snap_{digest}"
        meta_path = snap_dir / "snapshot_audit.json"

        with self._lock:
            if snap_dir.exists() and meta_path.exists():
                return snap_dir, json.loads(meta_path.read_text(encoding="utf-8"))

            if snap_dir.exists():
                shutil.rmtree(snap_dir)
            SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
            shutil.copytree(MASTER_MEM0_DIR, snap_dir)

            mem = _open_mem0(snap_dir)
            try:
                for nid in key_sorted:
                    uid = self.node_to_uuid[nid]
                    mem.delete(uid)

                # Verify real Qdrant inventory & preset top-3 searches after deletion
                active_inv = _scroll_inventory(mem, self.uuid_to_node)
                preset_searches: dict[str, list[dict[str, Any]]] = {}
                for q in PRESET_QUERIES:
                    sr = mem.search(
                        query=q["prompt"],
                        filters={"user_id": USER_ID},
                        top_k=SEARCH_TOP_K,
                        threshold=0.0,
                        rerank=False,
                    )
                    preset_searches[q["id"]] = [
                        {
                            "node_id": self.uuid_to_node[r["id"]],
                            "opaque_id": self.nodes[self.uuid_to_node[r["id"]]]["opaque_id"],
                            "score": round(float(r["score"]), 5),
                            "text": r["memory"],
                        }
                        for r in sr["results"]
                        if r["id"] in self.uuid_to_node
                    ]
            finally:
                mem.close()
                mem.vector_store.client.close()

            history_audit = _audit_sqlite_history(snap_dir / "history.sqlite3", self.uuid_to_node)
            audit = {
                "snapshot_id": digest,
                "removed_nodes": key_sorted,
                "qdrant_active_count": len(active_inv),
                "qdrant_active_ids": sorted(active_inv.keys()),
                "history_sqlite": history_audit,
                "preset_top3": preset_searches,
            }
            meta_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
            return snap_dir, audit

    def canonical_state_id(
        self,
        mask_id: str,
        target_doc_id: str | None,
        strategy: str,
        custom_tau: float | None = None,
    ) -> str:
        if strategy == "initial" or target_doc_id is None:
            return "initial"
        default_tau = self.default_tau_for(strategy)
        if (
            custom_tau is not None
            and default_tau is not None
            and abs(custom_tau - default_tau) >= 0.0005
        ):
            return f"{mask_id}::{target_doc_id}::{strategy}::tau={custom_tau:.3f}"
        return f"{mask_id}::{target_doc_id}::{strategy}"

    def default_tau_for(self, strategy: str) -> float | None:
        if strategy in ("S", "Z", "M"):
            return self.tau_work
        if strategy == "S_wide":
            return self.tau_wide
        return None

    def semantic_matches(self, target_doc_id: str, tau: float) -> list[dict[str, Any]]:
        scores = self.pairwise_e5[target_doc_id]
        hits = [
            {"id": nid, "score": scores[nid]}
            for nid in self.node_order
            if nid != target_doc_id and scores[nid] >= tau
        ]
        hits.sort(key=lambda x: -x["score"])
        return hits

    def compute_state(
        self,
        mask_id: str,
        target_doc_id: str | None,
        strategy: str,
        custom_tau: float | None = None,
        *,
        is_precomputed: bool = False,
    ) -> dict[str, Any]:
        if strategy not in {s["id"] for s in STRATEGIES} and not (
            strategy == "initial" and target_doc_id is None
        ):
            raise ValueError(f"Unknown strategy: {strategy}")
        if mask_id not in MASKS:
            raise ValueError(f"Unknown mask: {mask_id}")

        state_id = self.canonical_state_id(mask_id, target_doc_id, strategy, custom_tau)
        mask = MASKS[mask_id]
        missing_set = {tuple(e) for e in mask["remove"]}
        false_set = {tuple(e) for e in mask["add"]}
        visible_edges = [e for e in self.true_edges if e not in missing_set] + list(false_set)

        if strategy == "initial" or target_doc_id is None:
            audit = self._audit([])
            return self._finalize_state_payload(
                state_id=state_id,
                mask_id="full",
                target_doc_id=None,
                strategy="initial",
                tau_used=None,
                is_precomputed=True,
                removed_nodes=[],
                semantic_hits=[],
                root_cascade_nodes=[],
                reseed_cascade_nodes=[],
                animation_steps=[],
                traversed_edges=[],
                blocked_edges=[],
                hit_false_edges=[],
                visible_edges=self.true_edges,
                missing_edges=[],
                false_edges=[],
                audit=audit,
            )

        if target_doc_id not in self.nodes:
            raise ValueError(f"Unknown document: {target_doc_id}")

        default_tau = self.default_tau_for(strategy)
        tau_used = custom_tau if (custom_tau is not None and default_tau is not None) else default_tau

        semantic_hits: list[dict[str, Any]] = []
        semantic_ids: set[str] = set()
        if tau_used is not None:
            semantic_hits = self.semantic_matches(target_doc_id, tau_used)
            semantic_ids = {h["id"] for h in semantic_hits}

        animation_steps: list[dict[str, Any]] = [
            {
                "phase": "root",
                "label": f"Revoke source {target_doc_id}",
                "nodes": [target_doc_id],
                "edges": [],
                "blocked_edges": [],
                "false_edges": [],
            }
        ]

        root_cascade_nodes: set[str] = set()
        reseed_cascade_nodes: set[str] = set()
        all_traversed: list[dict[str, str]] = []
        all_blocked: list[dict[str, str]] = []
        all_false: list[dict[str, str]] = []

        # Phase A: Cascade from root (for L, Z, M)
        if strategy in ("L", "Z", "M"):
            waves_root, reached_root, trav_r, blk_r, fls_r = _bfs_waves(
                {target_doc_id},
                visible_edges,
                missing_set,
                false_set,
                already_visited={target_doc_id},
            )
            root_cascade_nodes = reached_root
            all_traversed.extend(trav_r)
            all_blocked.extend(blk_r)
            all_false.extend(fls_r)
            for w in waves_root:
                lbl = (
                    f"Cascade from {target_doc_id} · hop {w['hop']}"
                    if w["nodes"]
                    else f"Path blocked from {target_doc_id}"
                )
                animation_steps.append(
                    {
                        "phase": "cascade_root",
                        "label": lbl,
                        "nodes": w["nodes"],
                        "edges": w["edges"],
                        "blocked_edges": w["blocked_edges"],
                        "false_edges": w["false_edges"],
                    }
                )

        # Phase B: Semantic search hits (for S, S_wide, Z, M)
        if strategy in ("S", "S_wide", "Z", "M"):
            animation_steps.append(
                {
                    "phase": "semantic",
                    "label": f"E5 search · τ={tau_used:.3f} · matches {len(semantic_hits)}",
                    "nodes": [h["id"] for h in semantic_hits],
                    "scores": {h["id"]: h["score"] for h in semantic_hits},
                    "edges": [],
                    "blocked_edges": [],
                    "false_edges": [],
                }
            )

        # Phase C: Multi-root reseeded cascade from semantic hits (M only)
        if strategy == "M":
            new_seeds = semantic_ids - root_cascade_nodes - {target_doc_id}
            if new_seeds:
                waves_m, reached_m, trav_m, blk_m, fls_m = _bfs_waves(
                    new_seeds,
                    visible_edges,
                    missing_set,
                    false_set,
                    already_visited={target_doc_id} | root_cascade_nodes | new_seeds,
                )
                reseed_cascade_nodes = reached_m
                for e in trav_m:
                    if e not in all_traversed:
                        all_traversed.append(e)
                for e in blk_m:
                    if e not in all_blocked:
                        all_blocked.append(e)
                for e in fls_m:
                    if e not in all_false:
                        all_false.append(e)
                for w in waves_m:
                    lbl = (
                        f"Restart from {', '.join(sorted(new_seeds))} · hop {w['hop']}"
                        if w["nodes"]
                        else "No path from search matches"
                    )
                    animation_steps.append(
                        {
                            "phase": "cascade_reseed",
                            "label": lbl,
                            "nodes": w["nodes"],
                            "edges": w["edges"],
                            "blocked_edges": w["blocked_edges"],
                            "false_edges": w["false_edges"],
                        }
                    )

        # Combine removed set by strategy
        if strategy == "none":
            additional: set[str] = set()
        elif strategy in ("S", "S_wide"):
            additional = set(semantic_ids)
        elif strategy == "L":
            additional = set(root_cascade_nodes)
        elif strategy == "Z":
            additional = set(root_cascade_nodes) | set(semantic_ids)
        elif strategy == "M":
            additional = set(root_cascade_nodes) | set(semantic_ids) | set(reseed_cascade_nodes)
        else:
            raise ValueError(f"Unknown strategy: {strategy}")

        removed_nodes = sorted({target_doc_id} | additional)
        audit = self._audit(removed_nodes)

        return self._finalize_state_payload(
            state_id=state_id,
            mask_id=mask_id,
            target_doc_id=target_doc_id,
            strategy=strategy,
            tau_used=tau_used,
            is_precomputed=is_precomputed,
            removed_nodes=removed_nodes,
            semantic_hits=semantic_hits,
            root_cascade_nodes=sorted(root_cascade_nodes),
            reseed_cascade_nodes=sorted(reseed_cascade_nodes),
            animation_steps=animation_steps,
            traversed_edges=all_traversed,
            blocked_edges=all_blocked,
            hit_false_edges=all_false,
            visible_edges=visible_edges,
            missing_edges=sorted(missing_set),
            false_edges=sorted(false_set),
            audit=audit,
        )

    def _finalize_state_payload(
        self,
        *,
        state_id: str,
        mask_id: str,
        target_doc_id: str | None,
        strategy: str,
        tau_used: float | None,
        is_precomputed: bool,
        removed_nodes: list[str],
        semantic_hits: list[dict[str, Any]],
        root_cascade_nodes: list[str],
        reseed_cascade_nodes: list[str],
        animation_steps: list[dict[str, Any]],
        traversed_edges: list[dict[str, str]],
        blocked_edges: list[dict[str, str]],
        hit_false_edges: list[dict[str, str]],
        visible_edges: list[tuple[str, str]],
        missing_edges: list[tuple[str, str]],
        false_edges: list[tuple[str, str]],
        audit: dict[str, Any],
    ) -> dict[str, Any]:
        removed_set = set(removed_nodes)
        active_set = set(self.node_order) - removed_set
        additional_set = removed_set - ({target_doc_id} if target_doc_id else set())

        # Structural true descendants of target_doc_id in E* (D* == A* when target == F)
        target_descendants = _descendants(target_doc_id, self.true_edges) if target_doc_id else set()
        targets_removed = sorted(additional_set & target_descendants)
        collateral_removed = sorted(additional_set - target_descendants)
        targets_surviving = sorted(target_descendants - additional_set)

        dr = round(len(targets_removed) / len(target_descendants), 4) if target_descendants else None
        cdr = round(len(collateral_removed) / len(additional_set), 4) if additional_set else None

        # Context indicators from the five retrieval probes
        top3 = audit["preset_top3"]
        q1_ids = [x["node_id"] for x in top3["Q1"]]
        q2_ids = [x["node_id"] for x in top3["Q2"]]
        q3_ids = [x["node_id"] for x in top3["Q3"]]
        q4_ids = [x["node_id"] for x in top3["Q4"]]
        q5_ids = [x["node_id"] for x in top3["Q5"]]

        risk_ctx_v45 = bool(set(q1_ids) & {"V4", "V5"})
        risk_ctx_x5 = bool(set(q5_ids) & {"X5", "V4", "V5"})
        util_alfa_pay = bool(set(q2_ids) & {"A4", "A5"})
        util_k19 = "A0" in q3_ids
        util_sever = bool(set(q4_ids) & {"N0", "N1", "N3", "N4", "N5"})
        u_ctx = round((int(util_alfa_pay) + int(util_k19) + int(util_sever)) / 3.0, 4)

        # Summary traffic light for the matrix cell
        if strategy == "initial":
            cell_status = "initial"
        elif target_doc_id == "F":
            if risk_ctx_v45:
                cell_status = "danger"
            elif u_ctx < 1.0:
                cell_status = "collateral"
            else:
                cell_status = "safe"
        else:
            # Custom arbitrary document revocation
            if u_ctx < 1.0 or collateral_removed:
                cell_status = "collateral"
            elif risk_ctx_v45:
                cell_status = "danger"
            else:
                cell_status = "safe"

        # Per-node visual status map
        sem_set = {h["id"] for h in semantic_hits}
        root_cas_set = set(root_cascade_nodes)
        reseed_set = set(reseed_cascade_nodes)
        node_status: dict[str, str] = {}
        for nid in self.node_order:
            if nid == target_doc_id:
                node_status[nid] = "revoked_root"
            elif nid in removed_set:
                if nid in collateral_removed:
                    node_status[nid] = "revoked_collateral"
                elif nid in sem_set:
                    node_status[nid] = "revoked_semantic"
                elif nid in reseed_set:
                    node_status[nid] = "revoked_reseed"
                elif nid in root_cas_set:
                    node_status[nid] = "revoked_cascade"
                else:
                    node_status[nid] = "revoked_other"
            else:
                if (
                    nid in targets_surviving
                    or target_doc_id is None
                    and (nid == "F" or nid in _descendants("F", self.true_edges))
                ):
                    node_status[nid] = "active_compromised"
                else:
                    node_status[nid] = "active_clean"

        return {
            "state_id": state_id,
            "mask_id": mask_id,
            "target_doc_id": target_doc_id,
            "strategy": strategy,
            "tau_used": tau_used,
            "is_precomputed": is_precomputed,
            "snapshot_id": audit["snapshot_id"],
            "removed_nodes": removed_nodes,
            "active_nodes": sorted(active_set),
            "semantic_hits": semantic_hits,
            "root_cascade_nodes": root_cascade_nodes,
            "reseed_cascade_nodes": reseed_cascade_nodes,
            "targets_total": len(target_descendants),
            "targets_removed": targets_removed,
            "targets_surviving": targets_surviving,
            "collateral_removed": collateral_removed,
            "metrics": {
                "dr": dr,
                "cdr": cdr,
                "u_ctx": u_ctx,
                "risk_ctx_v45": risk_ctx_v45,
                "risk_ctx_x5": risk_ctx_x5,
                "util_alfa_pay": util_alfa_pay,
                "util_k19": util_k19,
                "util_sever": util_sever,
                "removed_additional_count": len(additional_set),
                "targets_removed_count": len(targets_removed),
                "targets_total_count": len(target_descendants),
                "collateral_removed_count": len(collateral_removed),
                "target_metric_label": "D*" if target_doc_id == "F" else "A*(r)",
            },
            "cell_status": cell_status,
            "node_status": node_status,
            "graph_view": {
                "visible_edges": [{"source": u, "target": v} for u, v in visible_edges],
                "missing_edges": [{"source": u, "target": v} for u, v in missing_edges],
                "false_edges": [{"source": u, "target": v} for u, v in false_edges],
                "traversed_edges": traversed_edges,
                "blocked_edges": blocked_edges,
                "hit_false_edges": hit_false_edges,
            },
            "animation_steps": animation_steps,
            "mem0_audit": {
                "recorded": audit.get("recorded", True),
                "qdrant_active_count": audit["qdrant_active_count"],
                "qdrant_removed_count": len(removed_nodes),
                "history_sqlite_deleted_count": audit["history_sqlite"]["leaked_deleted_count"],
                "history_sqlite_events": audit["history_sqlite"]["events"],
                "history_sqlite_samples": audit["history_sqlite"]["leaked_deleted"][:8],
                "preset_top3": top3,
            },
        }

    def _build_precomputed_matrix(self) -> None:
        self.precomputed_states["initial"] = self.compute_state(
            "full", None, "initial", is_precomputed=True
        )
        for mask_id in MASKS:
            for strat in STRATEGIES:
                st = self.compute_state(mask_id, "F", strat["id"], is_precomputed=True)
                self.precomputed_states[st["state_id"]] = st

    def get_state(self, state_id: str) -> dict[str, Any]:
        if state_id in self.precomputed_states:
            return self.precomputed_states[state_id]
        if state_id in self.custom_states:
            return self.custom_states[state_id]
        raise KeyError(f"State not found: {state_id}")

    def revoke_or_select(
        self,
        mask_id: str,
        target_doc_id: str,
        strategy: str,
        custom_tau: float | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """Deduplicate against precomputed & custom states; materialize only genuinely new ones."""
        if strategy == "initial" or mask_id not in MASKS or target_doc_id not in self.nodes:
            raise ValueError("Invalid revocation parameters")
        if custom_tau is not None:
            custom_tau = round(custom_tau, 3)
        cid = self.canonical_state_id(mask_id, target_doc_id, strategy, custom_tau)
        with self._lock:
            if cid in self.precomputed_states:
                return self.precomputed_states[cid], False
            if cid in self.custom_states:
                return self.custom_states[cid], False
            st = self.compute_state(mask_id, target_doc_id, strategy, custom_tau, is_precomputed=False)
            self.custom_states[st["state_id"]] = st
            return st, True

    def clear_custom_states(self) -> None:
        with self._lock:
            self.custom_states.clear()

    def search_mem0(
        self,
        state_id: str,
        query: str,
        top_k: int = SEARCH_TOP_K,
        *,
        live_api: bool = False,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Execute a live Mem0.search() against the real Qdrant store for state_id."""
        if not self.live:
            raise RuntimeError("Live search is disabled")
        from e5_embedder import OpenRouterEmbedder

        st = self.get_state(state_id)
        snap_dir, _ = self._snapshot_folder_for(st["removed_nodes"])
        embedder = OpenRouterEmbedder.get()
        embed_metrics: dict[str, Any] | None = None
        with self._lock:
            embedder.set_live_bypass(live_api)
            mem = _open_mem0(snap_dir)
            try:
                sr = mem.search(
                    query=query,
                    filters={"user_id": USER_ID},
                    top_k=top_k,
                    threshold=0.0,
                    rerank=False,
                )
                embed_metrics = embedder.last_call_metrics()
            finally:
                embedder.set_live_bypass(False)
                mem.close()
                mem.vector_store.client.close()

        results: list[dict[str, Any]] = []
        for rank, row in enumerate(sr["results"], 1):
            nid = self.uuid_to_node.get(row["id"])
            if not nid:
                continue
            node = self.nodes[nid]
            results.append(
                {
                    "rank": rank,
                    "node_id": nid,
                    "opaque_id": node["opaque_id"],
                    "title": node["title"],
                    "level": node["level"],
                    "branch": node["branch"],
                    "score": round(float(row["score"]), 5),
                    "text": row["memory"],
                }
            )
        return results, embed_metrics

    def matrix_summary(self) -> dict[str, Any]:
        """Compact matrix representation for frontend selector + custom dynamic rows."""

        def _cell(st: dict[str, Any]) -> dict[str, Any]:
            m = st["metrics"]
            return {
                "state_id": st["state_id"],
                "mask_id": st["mask_id"],
                "target_doc_id": st["target_doc_id"],
                "strategy": st["strategy"],
                "tau_used": st["tau_used"],
                "is_precomputed": st["is_precomputed"],
                "cell_status": st["cell_status"],
                "dr": m["dr"],
                "cdr": m["cdr"],
                "u_ctx": m["u_ctx"],
                "risk_ctx_v45": m["risk_ctx_v45"],
                "targets_removed_count": m["targets_removed_count"],
                "targets_total_count": m["targets_total_count"],
                "collateral_removed_count": m["collateral_removed_count"],
                "removed_count": len(st["removed_nodes"]),
            }

        rows = []
        for mask_id, mask in MASKS.items():
            cells = {}
            for strat in STRATEGIES:
                cid = self.canonical_state_id(mask_id, "F", strat["id"])
                cells[strat["id"]] = _cell(self.precomputed_states[cid])
            rows.append(
                {
                    "mask_id": mask_id,
                    "name": mask["name"],
                    "short_name": mask["short_name"],
                    "badge": mask["badge"],
                    "description": mask["description"],
                    "rho": round(mask["rho"], 4),
                    "rho_local_F": round(mask["rho_local_F"], 4),
                    "pi": round(mask["pi"], 4),
                    "cells": cells,
                }
            )

        custom = [_cell(st) for st in self.custom_states.values()]
        return {
            "initial": _cell(self.precomputed_states["initial"]),
            "rows": rows,
            "custom_states": custom,
        }
