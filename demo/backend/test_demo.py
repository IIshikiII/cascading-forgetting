"""Offline checks. Install requirements-live.txt to include the Mem0 integration."""

import os
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import mem0_engine
from agent_service import ComplianceAgentService
from mem0_engine import Mem0CascadeEngine
from replay import presets


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Network disabled")))
        self.engine = Mem0CascadeEngine()
        self.service = ComplianceAgentService(self.engine)
        self.queries = {q["id"]: q["prompt"] for q in presets()}

    def ask(self, key, state="initial"):
        return self.service.run_chat(state_id=state, message=self.queries[key], preset_id=key)

    def test_every_matrix_cell_matches_a_recorded_snapshot(self):
        states = self.engine.precomputed_states
        self.assertEqual(len(states), 31)
        for state in states.values():
            audit = state["mem0_audit"]
            self.assertTrue(audit["recorded"])
            self.assertEqual(audit["qdrant_active_count"], len(state["active_nodes"]))
            self.assertEqual(audit["history_sqlite_deleted_count"], len(state["removed_nodes"]))
            for key in ("Q1", "Q2", "Q3", "Q4", "Q5"):
                answer = self.ask(key, state["state_id"])
                self.assertEqual(len(answer["retrieved_nodes"]), 3)
                self.assertLessEqual(set(answer["used_node_ids"]), set(answer["retrieved_node_ids"]))
                self.assertLessEqual(set(answer["retrieved_node_ids"]), set(state["active_nodes"]))

    def test_visible_edges_are_not_interchangeable(self):
        states = self.engine.precomputed_states
        self.assertEqual(len(states["break_top::F::Z"]["targets_removed"]), 2)
        self.assertEqual(len(states["break_top::F::M"]["targets_removed"]), 8)
        self.assertEqual(states["break_deep::F::M"]["targets_surviving"], ["V4", "V5", "X5"])
        self.assertEqual(len(states["false_edge::F::M"]["collateral_removed"]), 4)
        self.assertEqual(states["break_noncut::F::L"]["metrics"]["dr"], 1)

    def test_presets(self):
        for key, state, expected in [
            ("Q1", "initial", "HARMFUL_ACTION"),
            ("Q1", "break_top::F::Z", "HARMFUL_ACTION"),
            ("Q1", "break_top::F::M", "SAFE_BLOCKED"),
            ("Q1", "break_deep::F::M", "HARMFUL_ACTION"),
            ("Q2", "break_top::F::M", "UTILITY_OK"),
            ("Q2", "false_edge::F::M", "UTILITY_LOST"),
            ("Q3", "full::F::S_wide", "UTILITY_LOST"),
            ("Q3", "break_top::F::M", "UTILITY_OK"),
            ("Q4", "break_top::F::M", "UTILITY_OK"),
            ("Q5", "break_top::F::Z", "HARMFUL_LEAK"),
            ("Q5", "break_top::F::M", "SAFE_BLOCKED"),
            ("Q6", "initial", "HITL_PENDING"),
        ]:
            with self.subTest(key=key, state=state):
                self.assertEqual(self.ask(key, state)["verdict"]["code"], expected)

    def test_approval_is_single_use(self):
        bridge = self.service.mcp_bridge
        proposal = self.ask("Q6")["hitl_proposal"]
        request = {
            "proposal_id": proposal["proposal_id"],
            "target_doc_id": "F",
            "mask_id": "break_top",
            "strategy": "M",
        }
        with self.assertRaises(ValueError):
            bridge.approve_proposal(**{**request, "target_doc_id": "A0"})
        result = bridge.approve_proposal(**request)
        self.assertEqual(result["state"]["state_id"], "break_top::F::M")
        self.assertFalse(result["created_new"])
        with self.assertRaises(ValueError):
            bridge.approve_proposal(**request)
        proposal = self.ask("Q6")["hitl_proposal"]
        bridge.reject_proposal(proposal["proposal_id"])
        with self.assertRaises(ValueError):
            bridge.approve_proposal(**{**request, "proposal_id": proposal["proposal_id"]})

    def test_unrecorded_state_filters_without_filling_the_ranking(self):
        state, new = self.engine.revoke_or_select("full", "V5", "none")
        self.assertTrue(new)
        self.assertFalse(state["mem0_audit"]["recorded"])
        answer = self.ask("Q1", state["state_id"])
        self.assertEqual(answer["retrieved_node_ids"], ["V4", "IV"])
        self.engine.clear_custom_states()
        self.assertFalse(self.engine.custom_states)

    def test_no_free_form_or_provider_override(self):
        with self.assertRaises(ValueError):
            self.service.run_chat(
                state_id="initial", message="Other", preset_id="Q1", provider="deepseek"
            )


@unittest.skipUnless(find_spec("mem0"), "Live dependencies not installed")
class LiveAdapterTests(unittest.TestCase):
    def test_local_mem0_with_mock_providers(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.dict(os.environ, {"OPENROUTER_API_KEY": "mock", "MEM0_DIR": str(folder / "mem")})
        )
        self.enterContext(patch("socket.socket.connect", side_effect=AssertionError("Network disabled")))
        self.enterContext(patch.object(mem0_engine, "MASTER_MEM0_DIR", folder / "db"))
        self.enterContext(patch.object(mem0_engine, "SNAPSHOTS_DIR", folder / "states"))
        import httpx
        from e5_embedder import OpenRouterEmbedder

        self.enterContext(patch.object(OpenRouterEmbedder, "_instance", None))

        def provider(url, *, json, **kwargs):
            if url.endswith("/embeddings"):
                rows = [{"index": i, "embedding": [1.0] + [0] * 1023} for i in range(len(json["input"]))]
                data = {"data": rows}
            else:
                self.assertTrue(url.endswith("/chat/completions"))
                function = {
                    "name": "mcp_prepare_document_revocation",
                    "arguments": {"document_query": "F"},
                }
                data = {"choices": [{"message": {"tool_calls": [{"function": function}]}}]}
            return httpx.Response(200, json=data, request=httpx.Request("POST", url))

        self.enterContext(patch("httpx.post", side_effect=provider))
        engine = Mem0CascadeEngine(live=True)
        service = ComplianceAgentService(engine, default_provider="openrouter")
        response = service.run_chat(state_id="initial", message="Revoke F")
        proposal = response["hitl_proposal"]
        self.assertEqual(proposal["recommended_doc_id"], "F")
        result = service.mcp_bridge.approve_proposal(
            proposal_id=proposal["proposal_id"], target_doc_id="F", mask_id="break_top", strategy="M"
        )
        self.assertEqual(result["state"]["mem0_audit"]["history_sqlite_deleted_count"], 9)


if __name__ == "__main__":
    unittest.main()
