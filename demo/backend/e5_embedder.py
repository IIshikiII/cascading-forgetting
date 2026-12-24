"""OpenRouter Embeddings API client (intfloat/multilingual-e5-large, 1024 dims) + Mem0 adapter."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Sequence
from typing import Any

import httpx
import numpy as np

EMBEDDING_MODEL = "intfloat/multilingual-e5-large"
EMBEDDING_DIMS = 1024


class OpenRouterEmbedder:
    """Thread-safe OpenRouter Embeddings API client."""

    _instance: OpenRouterEmbedder | None = None
    _init_lock = threading.Lock()
    _tls = threading.local()

    def __init__(self, model: str = EMBEDDING_MODEL):
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        self.base_url = "https://openrouter.ai/api/v1"
        self.model = model
        if not self.api_key:
            raise RuntimeError("Set OPENROUTER_API_KEY in demo/.env for Live mode")
        self._cache: dict[str, list[float]] = {}
        self._cache_lock = threading.Lock()

    @classmethod
    def get(cls) -> OpenRouterEmbedder:
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def set_live_bypass(self, enabled: bool) -> None:
        """Force the current thread to bypass cache and record last call metrics."""
        self._tls.bypass_cache = enabled
        self._tls.last_metrics = None

    def last_call_metrics(self) -> dict[str, Any] | None:
        return getattr(self._tls, "last_metrics", None)

    def _call_api(self, prefixed_texts: Sequence[str]) -> np.ndarray:
        t0 = time.perf_counter()
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Cascade Forgetting Mem0 Demo",
        }
        resp = httpx.post(
            f"{self.base_url}/embeddings",
            headers=headers,
            json={"model": self.model, "input": list(prefixed_texts)},
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        rows = sorted(data["data"], key=lambda x: x["index"])
        if [r["index"] for r in rows] != list(range(len(prefixed_texts))):
            raise ValueError("Unexpected embedding response indices")
        arr = np.array([r["embedding"] for r in rows], dtype=np.float32)
        if arr.shape != (len(rows), EMBEDDING_DIMS) or not np.isfinite(arr).all():
            raise ValueError("Invalid embedding response")
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        arr = arr / np.maximum(norms, 1e-12)
        metrics = {
            "model": data.get("model", self.model),
            "provider": "OpenRouter API",
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "live_api": True,
        }
        self._tls.last_metrics = metrics
        return arr

    def encode_raw(
        self,
        texts: Sequence[str],
        prefix: str = "query: ",
        *,
        bypass_cache: bool | None = None,
    ) -> np.ndarray:
        if not texts:
            return np.zeros((0, EMBEDDING_DIMS), dtype=np.float32)
        prefixed = [prefix + t for t in texts]
        use_bypass = (
            bypass_cache if bypass_cache is not None else bool(getattr(self._tls, "bypass_cache", False))
        )
        if use_bypass:
            # Free-form queries are never reused or retained in the local cache.
            return self._call_api(prefixed)

        missing_indices: list[int] = []
        missing_texts: list[str] = []
        result: list[list[float] | None] = [None] * len(prefixed)
        with self._cache_lock:
            for idx, p in enumerate(prefixed):
                cached = self._cache.get(p)
                if cached is not None:
                    result[idx] = cached
                else:
                    missing_indices.append(idx)
                    missing_texts.append(p)

        if missing_texts:
            arr = self._call_api(missing_texts)
            vecs = arr.tolist()
            with self._cache_lock:
                for idx, p, v in zip(missing_indices, missing_texts, vecs):
                    self._cache[p] = v
                    result[idx] = v

        return np.array(result, dtype=np.float32)


class E5Mem0Embedder:
    """Mem0-compatible embedder calling OpenRouter intfloat/multilingual-e5-large API (1024 dims).

    Follows multilingual-e5 model card:
    - passage: prefix when storing documents (add/update)
    - query: prefix when searching user queries (search)
    """

    def __init__(self, config=None):
        dims = (
            getattr(config, "embedding_dims", EMBEDDING_DIMS) if config is not None else EMBEDDING_DIMS
        )
        if dims != EMBEDDING_DIMS:
            raise ValueError(f"Expected embedding_dims={EMBEDDING_DIMS}, got {dims}")
        self._encoder = OpenRouterEmbedder.get()

    def _prefix(self, memory_action: str | None) -> str:
        return "query: " if memory_action == "search" else "passage: "

    def embed(self, text: str, memory_action: str | None = None) -> list[float]:
        return self._encoder.encode_raw([text], prefix=self._prefix(memory_action))[0].tolist()

    def embed_batch(self, texts: list[str], memory_action: str | None = None) -> list[list[float]]:
        return self._encoder.encode_raw(texts, prefix=self._prefix(memory_action)).tolist()
