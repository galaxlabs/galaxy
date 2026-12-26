"""Lightweight Starlette HTTP app for the Contract Decoder worker."""

from __future__ import annotations

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .analyzer import MockContractAnalyzer
from .evolution_client import parse_evolution_webhook
from .galaxy_client import InMemoryDecoderStore
from .service import ContractDecoderService
from .tts import NullTTS


class _NoopSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []

    def send_text(self, phone: str, text: str) -> None:
        self.sent.append(("text", phone, text))

    def send_audio(self, phone: str, audio_bytes: bytes, mime: str = "audio/ogg") -> None:
        self.sent.append(("audio", phone, f"{len(audio_bytes)} bytes"))


def create_app(service: ContractDecoderService | None = None) -> Starlette:
    svc = service or ContractDecoderService(
        store=InMemoryDecoderStore(),
        analyzer=MockContractAnalyzer(),
        tts=NullTTS(),
        sender=_NoopSender(),
    )

    async def health(_request: Request) -> JSONResponse:
        return JSONResponse({"ok": True, "service": "contract_decoder_worker"})

    async def evolution_webhook(request: Request) -> JSONResponse:
        payload = await request.json()
        event = parse_evolution_webhook(payload)
        if event is None:
            return JSONResponse({"ok": True, "ignored": True})
        outcome = svc.process_event(event)
        return JSONResponse({
            "ok": True,
            "status": outcome.status,
            "document_id": outcome.document_id,
            "analysis_id": outcome.analysis_id,
            "audio_sent": outcome.audio_sent,
        })

    return Starlette(routes=[
        Route("/health", health, methods=["GET"]),
        Route("/webhooks/evolution", evolution_webhook, methods=["POST"]),
    ])
