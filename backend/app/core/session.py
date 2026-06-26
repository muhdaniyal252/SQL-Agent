"""Server-side session store with at-rest credential encryption.

The connection string never leaves the server. On /api/connect we encrypt it
with a transient Fernet key (generated at startup, held only in RAM) and store
the ciphertext server-side keyed by an opaque random session_id. The frontend
only ever receives the session_id.
"""
from __future__ import annotations

import hashlib
import secrets
import threading
from dataclasses import dataclass, field

from cryptography.fernet import Fernet

from app.core.config import settings

# Transient symmetric key — generated once at process start, never persisted.
_FERNET = Fernet(Fernet.generate_key())


@dataclass
class Session:
    session_id: str
    encrypted_connection: bytes
    dialect: str
    conn_hash: str
    # per-session settings
    provider: str
    model: str
    approval_gate: bool = False  # False = auto-run, True = approve-then-run
    extra: dict = field(default_factory=dict)


class SessionStore:
    """Thread-safe in-memory session store."""

    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _hash_connection(connection_string: str) -> str:
        return hashlib.sha256(connection_string.encode("utf-8")).hexdigest()

    def create(
        self,
        connection_string: str,
        dialect: str,
        provider: str | None = None,
        model: str | None = None,
        approval_gate: bool = False,
    ) -> Session:
        session_id = secrets.token_urlsafe(32)
        sess = Session(
            session_id=session_id,
            encrypted_connection=_FERNET.encrypt(connection_string.encode("utf-8")),
            dialect=dialect,
            conn_hash=self._hash_connection(connection_string),
            provider=provider or settings.default_provider,
            model=model or settings.default_model,
            approval_gate=approval_gate,
        )
        with self._lock:
            self._sessions[session_id] = sess
        return sess

    def get(self, session_id: str) -> Session | None:
        with self._lock:
            return self._sessions.get(session_id)

    def resolve_connection(self, session_id: str) -> str:
        """Return the decrypted connection string for a session."""
        sess = self.get(session_id)
        if sess is None:
            raise KeyError("Unknown or expired session")
        return _FERNET.decrypt(sess.encrypted_connection).decode("utf-8")

    def update_settings(self, session_id: str, **kwargs) -> Session:
        with self._lock:
            sess = self._sessions.get(session_id)
            if sess is None:
                raise KeyError("Unknown or expired session")
            for key, value in kwargs.items():
                if value is not None and hasattr(sess, key):
                    setattr(sess, key, value)
            return sess

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def all_connection_hashes(self) -> list[str]:
        with self._lock:
            return list({s.conn_hash for s in self._sessions.values()})


# module-level singleton
session_store = SessionStore()
