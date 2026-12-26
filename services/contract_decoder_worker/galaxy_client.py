"""Galaxy Framework REST client + In-Memory store for unit tests."""

from __future__ import annotations

from datetime import date
import json
from typing import Any, Protocol
from urllib.parse import quote
import uuid

import httpx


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


class GalaxyRestClient:
    """Production DecoderStore backed by Galaxy Framework's /api/v1/resource/* HTTP API.

    Uses session login (`POST /login`), fetches `csrf_token` from
    `GET /api/v1/auth/me`, and wraps every mutation body in `{"data": ...}`
    with `x-csrf-token` matching Galaxy's `resource_api.py` contract.
    """

    def __init__(
        self,
        *,
        base_url: str,
        username: str,
        password: str,
        default_daily_limit: int = 3,
        timeout: float = 20.0,
        client: httpx.Client | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.default_daily_limit = default_daily_limit
        self._client = client or httpx.Client(base_url=self.base_url, timeout=timeout)
        self._csrf_token: str | None = None

    def close(self) -> None:
        self._client.close()

    def ensure_authenticated(self) -> str:
        if self._csrf_token:
            return self._csrf_token
        login_resp = self._client.post(
            "/login",
            data={"username": self.username, "password": self.password},
        )
        if login_resp.status_code >= 400:
            raise RuntimeError(f"Galaxy login failed with HTTP {login_resp.status_code}")
        me_resp = self._client.get("/api/v1/auth/me")
        me_resp.raise_for_status()
        payload = me_resp.json()
        token = str((payload.get("data") or {}).get("csrf_token") or "")
        if not token:
            raise RuntimeError("Galaxy /api/v1/auth/me did not return csrf_token")
        self._csrf_token = token
        return token

    def _list(self, doctype: str, filters: dict[str, Any] | None = None, limit: int = 20) -> list[dict[str, Any]]:
        self.ensure_authenticated()
        params: dict[str, Any] = {"limit": limit}
        if filters:
            params["filters"] = json.dumps(filters)
        resp = self._client.get(f"/api/v1/resource/{quote(doctype, safe='')}", params=params)
        resp.raise_for_status()
        data = resp.json().get("data")
        return list(data) if isinstance(data, list) else []

    def _create(self, doctype: str, data: dict[str, Any]) -> dict[str, Any]:
        token = self.ensure_authenticated()
        resp = self._client.post(
            f"/api/v1/resource/{quote(doctype, safe='')}",
            headers={"x-csrf-token": token, "Content-Type": "application/json"},
            json={"data": data},
        )
        resp.raise_for_status()
        return dict(resp.json().get("data") or {})

    def _update(self, doctype: str, record_id: str, data: dict[str, Any]) -> dict[str, Any]:
        token = self.ensure_authenticated()
        resp = self._client.patch(
            f"/api/v1/resource/{quote(doctype, safe='')}/{quote(record_id, safe='')}",
            headers={"x-csrf-token": token, "Content-Type": "application/json"},
            json={"data": data},
        )
        resp.raise_for_status()
        return dict(resp.json().get("data") or {})

    def has_message(self, channel_message_id: str) -> bool:
        rows = self._list("Voice Query", filters={"channel_message_id": channel_message_id}, limit=1)
        return len(rows) > 0

    def get_or_create_user(self, phone: str, display_name: str = "") -> dict[str, Any]:
        rows = self._list("Decoder User", filters={"phone": phone}, limit=1)
        if rows:
            return rows[0]
        return self._create("Decoder User", {
            "phone": phone,
            "display_name": display_name or phone,
            "preferred_language": "ur",
            "plan": "free",
            "daily_limit": self.default_daily_limit,
            "total_queries": 0,
            "status": "active",
        })

    def count_queries_today(self, phone: str) -> int:
        today_prefix = date.today().isoformat()
        rows = self._list("Voice Query", filters={"user": phone, "direction": "inbound"}, limit=100)
        count = 0
        for row in rows:
            created = str(row.get("created_at") or row.get("creation") or "")
            if not created or created.startswith(today_prefix):
                count += 1
        return count

    def save_document(self, data: dict[str, Any]) -> str:
        created = self._create("Contract Document", data)
        return str(created.get("name") or "")

    def save_analysis(self, data: dict[str, Any]) -> str:
        created = self._create("Contract Analysis", data)
        return str(created.get("name") or "")

    def save_voice_query(self, data: dict[str, Any]) -> str:
        created = self._create("Voice Query", data)
        return str(created.get("name") or "")

    def increment_user_queries(self, phone: str) -> None:
        user = self.get_or_create_user(phone)
        record_id = str(user.get("name") or phone)
        current = int(user.get("total_queries") or 0)
        self._update("Decoder User", record_id, {"total_queries": current + 1})
