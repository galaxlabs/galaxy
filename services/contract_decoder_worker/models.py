"""Data models for the Contract Decoder worker."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class InboundWhatsAppEvent:
    channel_message_id: str
    phone: str
    display_name: str = ""
    text: str = ""
    image_bytes: bytes | None = None
    image_mime: str = "image/jpeg"
    audio_bytes: bytes | None = None
    audio_mime: str = "audio/ogg"


@dataclass(frozen=True)
class AnalysisResult:
    readable: bool
    document_type: str = "Other"
    extracted_text: str = ""
    summary_ur: str = ""
    red_flags: tuple[str, ...] = field(default_factory=tuple)
    questions_to_ask: tuple[str, ...] = field(default_factory=tuple)
    risk_level: str = "medium"
    model_used: str = "mock"
    tokens_used: int = 0
    latency_ms: int = 0


@dataclass(frozen=True)
class ProcessingOutcome:
    status: str  # "replied", "duplicate_ignored", "quota_exceeded", "blurred_image", "failed"
    channel_message_id: str
    phone: str
    reply_text: str = ""
    audio_sent: bool = False
    document_id: str = ""
    analysis_id: str = ""
