"""In-memory multi-turn conversation memory.

Keyed by conversation_id. Keeps the most recent turns (question + generated SQL
+ short result summary) so follow-up questions resolve in context.
"""
from __future__ import annotations

import threading

from app.core.config import settings


class ConversationStore:
    def __init__(self) -> None:
        self._turns: dict[str, list[dict]] = {}
        self._lock = threading.RLock()

    def history(self, conversation_id: str | None) -> list[dict]:
        if not conversation_id:
            return []
        with self._lock:
            return list(self._turns.get(conversation_id, []))[-settings.max_history_turns :]

    def add_turn(
        self,
        conversation_id: str | None,
        question: str,
        sql: str,
        summary: str = "",
    ) -> None:
        if not conversation_id:
            return
        with self._lock:
            turns = self._turns.setdefault(conversation_id, [])
            turns.append({"question": question, "sql": sql, "summary": summary})
            # Cap stored turns to avoid unbounded growth.
            if len(turns) > settings.max_history_turns * 2:
                del turns[: len(turns) - settings.max_history_turns * 2]

    def reset(self, conversation_id: str) -> None:
        with self._lock:
            self._turns.pop(conversation_id, None)


conversation_store = ConversationStore()
