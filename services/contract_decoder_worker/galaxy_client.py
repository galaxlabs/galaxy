"""Galaxy Framework REST client + In-Memory store for unit tests."""

from __future__ import annotations

from datetime import date
from typing import Any, Protocol
import uuid


class DecoderStore(Protocol):
    def has_message(self, channel_message_id: str) -> bool: ...
    def get_or_create_user(self, phone: str, display_name: str = "") -> dict[str, Any]: ...
    def count_queries_today(self, phone: str) -> int: ...
    def save_document(self, data: dict[str, Any]) -> str: ...
    def save_analysis(self, data: dict[str, Any]) -> str: ...
    def save_voice_query(self, data: dict[str, Any]) -> str: ...
    def increment_user_queries(self, phone: str) -> None: ...


class InMemoryDecoderStore:
    """Fast in-memory store for isolated unit & end-to-end tests."""

    def __init__(self, default_daily_limit: int = 3):
        self.default_daily_limit = default_daily_limit
        self.users: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.analyses: dict[str, dict[str, Any]] = {}
        self.voice_queries: dict[str, dict[str, Any]] = {}
        self._seen_message_ids: set[str] = set()
        self._daily_counts: dict[tuple[str, str], int] = {}

    def has_message(self, channel_message_id: str) -> bool:
        return channel_message_id in self._seen_message_ids

    def get_or_create_user(self, phone: str, display_name: str = "") -> dict[str, Any]:
        if phone not in self.users:
            self.users[phone] = {
                "phone": phone,
                "display_name": display_name,
                "plan": "free",
                "daily_limit": self.default_daily_limit,
                "total_queries": 0,
                "status": "active",
            }
        return dict(self.users[phone])

    def count_queries_today(self, phone: str) -> int:
        key = (phone, date.today().isoformat())
        return self._daily_counts.get(key, 0)

    def save_document(self, data: dict[str, Any]) -> str:
        doc_id = f"CD-{uuid.uuid4().hex[:8]}"
        self.documents[doc_id] = dict(data, name=doc_id)
        return doc_id

    def save_analysis(self, data: dict[str, Any]) -> str:
        analysis_id = f"CA-{uuid.uuid4().hex[:8]}"
        self.analyses[analysis_id] = dict(data, name=analysis_id)
        return analysis_id

    def save_voice_query(self, data: dict[str, Any]) -> str:
        qid = f"VQ-{uuid.uuid4().hex[:8]}"
        msg_id = str(data.get("channel_message_id") or "")
        if msg_id:
            self._seen_message_ids.add(msg_id)
        self.voice_queries[qid] = dict(data, name=qid)
        return qid

    def increment_user_queries(self, phone: str) -> None:
        user = self.users[phone]
        user["total_queries"] += 1
        key = (phone, date.today().isoformat())
        self._daily_counts[key] = self._daily_counts.get(key, 0) + 1
