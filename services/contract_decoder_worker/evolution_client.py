"""Evolution API webhook parser and outbound WhatsApp sender."""

from __future__ import annotations

import base64
from typing import Any, Protocol

import httpx

from .models import InboundWhatsAppEvent


def parse_evolution_webhook(payload: dict[str, Any]) -> InboundWhatsAppEvent | None:
    """Parse Evolution API `messages.upsert` payload into InboundWhatsAppEvent."""
    data = payload.get("data") or {}
    key = data.get("key") or {}
    if key.get("fromMe"):
        return None
    message_id = str(key.get("id") or "").strip()
    remote_jid = str(key.get("remoteJid") or "").strip()
    if not message_id or not remote_jid:
        return None
    phone = remote_jid.split("@", 1)[0]
    display_name = str(data.get("pushName") or "").strip()
    msg = data.get("message") or {}

    text = ""
    if isinstance(msg.get("conversation"), str):
        text = msg["conversation"]
    elif isinstance(msg.get("extendedTextMessage"), dict):
        text = str(msg["extendedTextMessage"].get("text") or "")
    elif isinstance(msg.get("imageMessage"), dict):
        text = str(msg["imageMessage"].get("caption") or "")

    image_bytes = None
    audio_bytes = None
    if isinstance(msg.get("base64Image"), str):
        image_bytes = base64.b64decode(msg["base64Image"])
    if isinstance(msg.get("base64Audio"), str):
        audio_bytes = base64.b64decode(msg["base64Audio"])

    return InboundWhatsAppEvent(
        channel_message_id=message_id,
        phone=phone,
        display_name=display_name,
        text=text.strip(),
        image_bytes=image_bytes,
        audio_bytes=audio_bytes,
    )


class WhatsAppSender(Protocol):
    def send_text(self, phone: str, text: str) -> None: ...
    def send_audio(self, phone: str, audio_bytes: bytes, mime: str = "audio/ogg") -> None: ...


class EvolutionWhatsAppSender:
    def __init__(self, base_url: str, api_key: str, instance: str, timeout: float = 20.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.instance = instance
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"apikey": self.api_key, "Content-Type": "application/json"}

    def send_text(self, phone: str, text: str) -> None:
        url = f"{self.base_url}/message/sendText/{self.instance}"
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json={"number": phone, "text": text})
            resp.raise_for_status()

    def send_audio(self, phone: str, audio_bytes: bytes, mime: str = "audio/ogg") -> None:
        url = f"{self.base_url}/message/sendWhatsAppAudio/{self.instance}"
        b64 = base64.b64encode(audio_bytes).decode("ascii")
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, headers=self._headers(), json={"number": phone, "audio": b64})
            resp.raise_for_status()
