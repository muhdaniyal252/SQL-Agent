"""Shared ChromaDB persistent client.

ChromaDB ships with a default local embedding function (all-MiniLM-L6-v2 via
ONNX), so no external embedding API key is required. The model is downloaded
lazily on first use.
"""
from __future__ import annotations

import os
import threading

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings

_LOCK = threading.RLock()
_CLIENT: "chromadb.ClientAPI | None" = None


def get_client() -> "chromadb.ClientAPI":
    global _CLIENT
    with _LOCK:
        if _CLIENT is None:
            persist_dir = os.path.join(settings.data_dir, "chroma")
            os.makedirs(persist_dir, exist_ok=True)
            _CLIENT = chromadb.PersistentClient(
                path=persist_dir,
                settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
            )
        return _CLIENT


def _safe_name(prefix: str, conn_hash: str) -> str:
    # Chroma collection names: 3-63 chars, alphanumerics/._- , start+end alnum.
    return f"{prefix}_{conn_hash[:32]}"


def schema_collection(conn_hash: str):
    return get_client().get_or_create_collection(_safe_name("schema", conn_hash))


def examples_collection(conn_hash: str):
    return get_client().get_or_create_collection(_safe_name("examples", conn_hash))
