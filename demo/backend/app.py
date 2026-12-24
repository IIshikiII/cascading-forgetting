"""FastAPI backend for the Mem0 Cascade Forgetting & Compliance Agent interactive demo."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from agent_service import ComplianceAgentService
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from graph_spec import MASKS, PRESET_QUERIES, STRATEGIES
from mcp_revocation import MCPRevocationBridge
from mem0_engine import Mem0CascadeEngine
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

BACKEND_DIR = Path(__file__).resolve().parent
DEMO_DIR = BACKEND_DIR.parent
FRONTEND_DIST = DEMO_DIR / "frontend" / "dist"

LIVE = os.getenv("DEMO_MODE") == "live"
if LIVE:
    from dotenv import load_dotenv

    load_dotenv(DEMO_DIR / ".env")
    if not os.getenv("OPENROUTER_API_KEY"):
        raise RuntimeError("Set OPENROUTER_API_KEY in demo/.env for Live mode")
PROVIDERS = (
    [key for key in ("deepseek", "openrouter") if os.getenv(key.upper() + "_API_KEY")]
    if LIVE
    else ["replay"]
)

engine: Mem0CascadeEngine | None = None
mcp_bridge: MCPRevocationBridge | None = None
agent: ComplianceAgentService | None = None


def _get_engine() -> Mem0CascadeEngine:
    global engine
    if engine is None:
        engine = Mem0CascadeEngine(live=LIVE)
    return engine


def _get_mcp() -> MCPRevocationBridge:
    global mcp_bridge
    if mcp_bridge is None:
        mcp_bridge = MCPRevocationBridge(_get_engine())
    return mcp_bridge


def _get_agent() -> ComplianceAgentService:
    global agent
    if agent is None:
        agent = ComplianceAgentService(_get_engine(), _get_mcp(), default_provider=PROVIDERS[0])
    return agent


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _get_engine()
    _get_agent()
    yield


app = FastAPI(
    title="Cascade Forgetting · Mem0 Compliance Agent API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


class RevokeRequest(BaseModel):
    target_doc_id: str = Field(default="F", description="Document node ID to revoke (default: F)")
    mask_id: str = Field(default="break_top", description="Graph incompleteness mask ID")
    strategy: str = Field(default="M", description="Revocation strategy: none, S, S_wide, L, Z, M")
    custom_tau: float | None = Field(
        default=None, ge=0.5, le=1.0, description="Optional custom E5 threshold"
    )


class ChatRequest(BaseModel):
    state_id: str = Field(default="initial", description="Active memory state ID")
    message: str = Field(..., min_length=1, max_length=2000)
    preset_id: str | None = Field(default=None)
    provider: str | None = None
    top_k: int = Field(default=3, ge=1, le=6)


class ThresholdPreviewRequest(BaseModel):
    target_doc_id: str = Field(default="F")
    tau: float = Field(default=0.95, ge=0.70, le=1.0)


class HITLApproveRequest(BaseModel):
    proposal_id: str
    target_doc_id: str
    mask_id: str = Field(default="break_top")
    strategy: str = Field(default="M")
    custom_tau: float | None = Field(default=None, ge=0.5, le=1.0)


class HITLRejectRequest(BaseModel):
    proposal_id: str
    comment: str = Field(default="")


@app.get("/api/health")
def health() -> dict[str, Any]:
    eng = _get_engine()
    return {
        "ok": True,
        "mode": "live" if LIVE else "replay",
        "nodes": len(eng.nodes),
        "edges": len(eng.true_edges),
        "precomputed_states": len(eng.precomputed_states),
        "custom_states": len(eng.custom_states),
    }


@app.get("/api/bootstrap")
def bootstrap() -> dict[str, Any]:
    eng = _get_engine()
    if LIVE:
        presets = PRESET_QUERIES
    else:
        from replay import presets as replay_presets

        presets = replay_presets()

    return {
        "corpus": {
            "nodes": eng.corpus["nodes"],
            "edges": eng.corpus["edges"],
            "tau_work": eng.tau_work,
            "tau_wide": eng.tau_wide,
            "pairwise_e5": eng.pairwise_e5,
        },
        "masks": list(MASKS.values()),
        "strategies": STRATEGIES,
        "presets": presets,
        "matrix": eng.matrix_summary(),
        "initial_state": eng.get_state("initial"),
        "default_target_doc_id": "F",
        "embedder": eng.corpus["embedder"],
        "mcp_tools": _get_mcp().tool_descriptors(),
        "mode": "live" if LIVE else "replay",
        "providers": PROVIDERS,
    }


@app.get("/api/states/{state_id:path}")
def get_state(state_id: str) -> dict[str, Any]:
    eng = _get_engine()
    try:
        return eng.get_state(state_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/revoke")
def revoke(req: RevokeRequest) -> dict[str, Any]:
    eng = _get_engine()
    try:
        state, created_new = eng.revoke_or_select(
            mask_id=req.mask_id,
            target_doc_id=req.target_doc_id,
            strategy=req.strategy,
            custom_tau=req.custom_tau,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {
        "state": state,
        "created_new": created_new,
        "is_precomputed": state["is_precomputed"],
        "matrix": eng.matrix_summary(),
    }


@app.post("/api/preview-threshold")
def preview_threshold(req: ThresholdPreviewRequest) -> dict[str, Any]:
    eng = _get_engine()
    if req.target_doc_id not in eng.nodes:
        raise HTTPException(status_code=400, detail=f"Unknown doc: {req.target_doc_id}")
    hits = eng.semantic_matches(req.target_doc_id, req.tau)
    return {
        "target_doc_id": req.target_doc_id,
        "tau": req.tau,
        "hits": hits,
        "hit_ids": [h["id"] for h in hits],
        "count": len(hits),
    }


@app.post("/api/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    if LIVE and req.provider is not None and req.provider not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Provider unavailable")
    svc = _get_agent()
    try:
        result = svc.run_chat(
            state_id=req.state_id,
            message=req.message,
            preset_id=req.preset_id,
            provider=req.provider,
            top_k=req.top_k,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail="Live request failed. Check credentials and provider availability."
        ) from exc
    return result


@app.post("/api/reset-custom")
def reset_custom() -> dict[str, Any]:
    eng = _get_engine()
    eng.clear_custom_states()
    return {"ok": True, "matrix": eng.matrix_summary()}


@app.get("/api/mcp/tools")
def list_mcp_tools() -> dict[str, Any]:
    return {"tools": _get_mcp().tool_descriptors()}


@app.post("/api/mcp/hitl/approve")
def hitl_approve(req: HITLApproveRequest) -> dict[str, Any]:
    try:
        return _get_mcp().approve_proposal(
            proposal_id=req.proposal_id,
            target_doc_id=req.target_doc_id,
            mask_id=req.mask_id,
            strategy=req.strategy,
            custom_tau=req.custom_tau,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/mcp/hitl/reject")
def hitl_reject(req: HITLRejectRequest) -> dict[str, Any]:
    try:
        return {"proposal": _get_mcp().reject_proposal(req.proposal_id, req.comment)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/reset-all")
def reset_all() -> dict[str, Any]:
    eng = _get_engine()
    svc = _get_agent()
    eng.clear_custom_states()
    _get_mcp().clear_proposals()
    svc._op_counter = 0
    return {
        "ok": True,
        "initial_state": eng.get_state("initial"),
        "matrix": eng.matrix_summary(),
    }


if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/")
    def serve_index():
        return FileResponse(str(FRONTEND_DIST / "index.html"))
