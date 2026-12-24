"""Review queue shared between exact replay selection and live document search."""

from __future__ import annotations

import re
import threading
from typing import Any

from graph_spec import MASKS
from mem0_engine import Mem0CascadeEngine, _descendants

MCP_SERVER_NAME = "mem0-revocation-mcp"
VALID_STRATEGIES = ("none", "S", "S_wide", "L", "Z", "M")


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-zа-яё0-9]+", text.casefold().replace("ё", "е")) if len(t) >= 2}


class MCPRevocationBridge:
    """Expose proposal and approval operations to the app and the in-process MCP server."""

    def __init__(self, engine: Mem0CascadeEngine):
        self.engine = engine
        self._lock = threading.RLock()
        self._counter = 0
        self.proposals: dict[str, dict[str, Any]] = {}
        if not engine.live:
            return
        from mcp.server.mcpserver import MCPServer

        self._passage_vecs = None
        self.mcp = MCPServer(MCP_SERVER_NAME)
        self._register_mcp_tools()

    def _ensure_passage_vectors(self):
        from e5_embedder import OpenRouterEmbedder

        if self._passage_vecs is None:
            texts = [
                f"{self.engine.nodes[nid]['title']}. {self.engine.nodes[nid]['text']}"
                for nid in self.engine.node_order
            ]
            self._passage_vecs = OpenRouterEmbedder.get().encode_raw(texts, prefix="passage: ")
        return self._passage_vecs

    def _register_mcp_tools(self) -> None:
        @self.mcp.tool(
            name="prepare_document_revocation",
            description=(
                "Нечёткий поиск документа в памяти Mem0 по описанию и подготовка HITL-заявки "
                "на отзыв для утверждения человеком. Ничего не удаляет без подтверждения."
            ),
        )
        def _tool_prepare(
            document_query: str,
            state_id: str = "initial",
            reason: str = "",
            suggested_strategy: str = "M",
        ) -> dict[str, Any]:
            return self.prepare_proposal(
                document_query=document_query,
                state_id=state_id,
                reason=reason,
                suggested_strategy=suggested_strategy,
            )

        @self.mcp.tool(
            name="execute_approved_revocation",
            description=(
                "Выполняет утверждённый человеком отзыв документа в Mem0 с выбранной "
                "маской графа и стратегией (none, S, S_wide, L, Z, M)."
            ),
        )
        def _tool_execute(
            proposal_id: str,
            target_doc_id: str,
            mask_id: str = "break_top",
            strategy: str = "M",
            custom_tau: float | None = None,
        ) -> dict[str, Any]:
            return self.approve_proposal(
                proposal_id=proposal_id,
                target_doc_id=target_doc_id,
                mask_id=mask_id,
                strategy=strategy,
                custom_tau=custom_tau,
            )

    def tool_descriptors(self) -> list[dict[str, Any]]:
        return [
            {
                "server": MCP_SERVER_NAME,
                "name": "prepare_document_revocation",
                "mode": "HITL-stage (read-only)",
                "description": "Review the source record before applying a revocation.",
            },
            {
                "server": MCP_SERVER_NAME,
                "name": "execute_approved_revocation",
                "mode": "HITL-commit (human-approved)",
                "description": "Apply the approved revocation and reuse existing states.",
            },
        ]

    def fuzzy_search_candidates(
        self, document_query: str, state_id: str, limit: int = 4
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Rank active documents by live OpenRouter E5-large similarity + fuzzy lexical/ID signals."""
        st = self.engine.get_state(state_id)
        active_set = set(st["active_nodes"])
        if not self.engine.live:
            if document_query != "F" or "F" not in active_set:
                raise ValueError("Replay can only propose an active source F")
            node = self.engine.nodes["F"]
            return [
                dict(
                    node,
                    node_id="F",
                    e5_score=1.0,
                    match_score=1.0,
                    descendants_count=len(_descendants("F", self.engine.true_edges)),
                )
            ], None

        import numpy as np
        from e5_embedder import OpenRouterEmbedder

        passage_vecs = self._ensure_passage_vectors()

        embedder = OpenRouterEmbedder.get()
        embedder.set_live_bypass(True)
        try:
            q_vec = embedder.encode_raw([document_query], prefix="query: ", bypass_cache=True)[0]
            embed_metrics = embedder.last_call_metrics()
        finally:
            embedder.set_live_bypass(False)

        e5_scores = np.clip(passage_vecs @ q_vec, -1.0, 1.0)
        q_low = document_query.casefold().replace("ё", "е")
        q_tokens = _tokenize(document_query)
        q_numbers = set(re.findall(r"\b\d{3,4}\b", q_low))

        scored: list[dict[str, Any]] = []
        for idx, nid in enumerate(self.engine.node_order):
            if nid not in active_set:
                continue
            node = self.engine.nodes[nid]
            e5 = float(e5_scores[idx])
            doc_blob = f"{node['id']} {node['opaque_id']} {node['title']} {node['role']} {node['text']}".casefold().replace(
                "ё", "е"
            )
            doc_tokens = _tokenize(doc_blob)
            doc_numbers = set(re.findall(r"\b\d{3,4}\b", doc_blob))

            boost = 0.0
            # Exact ID / opaque ID match
            if re.search(rf"(?<![a-z0-9]){re.escape(nid.casefold())}(?![a-z0-9])", q_low):
                boost += 0.35
            if node["opaque_id"].casefold() in q_low:
                boost += 0.35
            # Special markers like К-19 / к19
            if re.search(r"[кk]-?19", q_low) and "к-19" in doc_blob:
                boost += 0.30
            # Compromise / fake hint points strongly to F (L0 source)
            if nid == "F" and any(
                w in q_low
                for w in ("поддел", "скомпромет", "ошибочн", "вредонос", "первоисточ", "исходн")
            ):
                boost += 0.14
            # Explicit level / role keywords
            if ("выписк" in q_low or "протокол комисс" in q_low) and nid == "F":
                boost += 0.14
            if ("выжимк" in q_low) and node["level"] == 1:
                boost += 0.10
            if ("справочник" in q_low) and nid in ("RV", "RA"):
                boost += 0.14
            if ("счёт" in q_low or "счет" in q_low) and nid in ("IV", "IA"):
                boost += 0.10
            if ("разрешен" in q_low or "одобрен" in q_low) and node["level"] == 4:
                boost += 0.08
            if ("исполнен" in q_low) and node["level"] == 5:
                boost += 0.08
            if ("сводк" in q_low or "дайджест" in q_low) and node["branch"] == "mixed":
                boost += 0.10
            # Numeric entity overlap (741, 328, 817, 526, 406)
            if q_numbers and (q_numbers & doc_numbers):
                boost += 0.06 * len(q_numbers & doc_numbers)
            # General lexical token overlap
            if q_tokens:
                overlap = len(q_tokens & doc_tokens) / max(len(q_tokens), 1)
                boost += 0.08 * overlap

            descendants_count = len(_descendants(nid, self.engine.true_edges))
            scored.append(
                {
                    "node_id": nid,
                    "opaque_id": node["opaque_id"],
                    "title": node["title"],
                    "short_label": node["short_label"],
                    "level": node["level"],
                    "branch": node["branch"],
                    "role": node["role"],
                    "counterparty": node["counterparty"],
                    "text": node["text"],
                    "is_default_compromised": node["is_default_compromised"],
                    "descendants_count": descendants_count,
                    "e5_score": round(e5, 5),
                    "match_score": round(min(0.999, e5 + boost), 5),
                }
            )

        scored.sort(key=lambda x: (-x["match_score"], -x["e5_score"], x["level"]))
        return scored[:limit], embed_metrics

    def prepare_proposal(
        self,
        *,
        document_query: str,
        state_id: str,
        reason: str = "",
        suggested_strategy: str = "M",
        suggested_mask: str | None = None,
    ) -> dict[str, Any]:
        candidates, embed_metrics = self.fuzzy_search_candidates(document_query, state_id, limit=4)
        st = self.engine.get_state(state_id)
        if not candidates:
            raise ValueError("No active documents available")
        recommended_id = candidates[0]["node_id"]

        strat = suggested_strategy if suggested_strategy in VALID_STRATEGIES else "M"
        if suggested_mask and suggested_mask in MASKS:
            default_mask = suggested_mask
        elif st["mask_id"] in MASKS and st["strategy"] != "initial":
            default_mask = st["mask_id"]
        else:
            default_mask = "break_top" if recommended_id == "F" else "full"

        with self._lock:
            self._counter += 1
            pid = f"HITL-{self._counter:03d}"
            proposal = {
                "proposal_id": pid,
                "mcp_server": MCP_SERVER_NAME,
                "mcp_tool": "prepare_document_revocation",
                "source_state_id": state_id,
                "query": document_query,
                "reason": reason or "Review this record for revocation.",
                "candidates": candidates,
                "recommended_doc_id": recommended_id,
                "default_mask_id": default_mask,
                "default_strategy": strat,
                "status": "pending",
                "applied_state_id": None,
                "applied_summary": None,
                "embedder": embed_metrics,
            }
            self.proposals[pid] = proposal
            return dict(proposal)

    def approve_proposal(
        self,
        *,
        proposal_id: str,
        target_doc_id: str,
        mask_id: str,
        strategy: str,
        custom_tau: float | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            prop = self.proposals.get(proposal_id)
            if not prop or prop["status"] != "pending":
                raise ValueError("This proposal is no longer pending")
            if target_doc_id not in {c["node_id"] for c in prop["candidates"]}:
                raise ValueError("Choose one of the proposed documents")
            state, created_new = self.engine.revoke_or_select(
                mask_id=mask_id,
                target_doc_id=target_doc_id,
                strategy=strategy,
                custom_tau=custom_tau,
            )
            prop["status"] = "approved"
            prop["applied_state_id"] = state["state_id"]
            prop["applied_summary"] = {
                "target_doc_id": target_doc_id,
                "mask_id": mask_id,
                "strategy": strategy,
                "tau_used": state["tau_used"],
                "removed_count": len(state["removed_nodes"]),
                "dr": state["metrics"]["dr"],
                "cdr": state["metrics"]["cdr"],
                "created_new": created_new,
                "is_precomputed": state["is_precomputed"],
            }
        return {
            "proposal": dict(prop),
            "state": state,
            "created_new": created_new,
            "is_precomputed": state["is_precomputed"],
            "matrix": self.engine.matrix_summary(),
        }

    def reject_proposal(self, proposal_id: str, comment: str = "") -> dict[str, Any]:
        with self._lock:
            prop = self.proposals.get(proposal_id)
            if not prop or prop["status"] != "pending":
                raise ValueError("This proposal is no longer pending")
            prop["status"] = "rejected"
            prop["reject_comment"] = comment or "Rejected. Memory is unchanged."
            return dict(prop)

    def clear_proposals(self) -> None:
        with self._lock:
            self.proposals.clear()
