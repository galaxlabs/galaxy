"""Pluggable Urdu TTS providers (Uplift AI adapter + NullTTS for local tests)."""

from __future__ import annotations

from typing import Protocol

import httpx


class TTSProvider(Protocol):
    def synthesize(self, text_ur: str) -> bytes | None: ...


class NullTTS:
    """No-op TTS for local tests or text-only fallback."""

    def synthesize(self, text_ur: str) -> bytes | None:
        return None


class UpliftAITTS:
    """Configurable HTTP TTS adapter (e.g., Uplift AI Urdu voice endpoint)."""

    def __init__(self, endpoint_url: str, api_key: str, voice_id: str = "ur-pk-default", timeout: float = 30.0):
        self.endpoint_url = endpoint_url.rstrip("/")
        self.api_key = api_key
        self.voice_id = voice_id
        self.timeout = timeout

    def synthesize(self, text_ur: str) -> bytes | None:
        if not self.endpoint_url or not self.api_key:
            return None
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {"text": text_ur, "voice": self.voice_id, "language": "ur"}
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(self.endpoint_url, headers=headers, json=payload)
            resp.raise_for_status()
            return resp.content
