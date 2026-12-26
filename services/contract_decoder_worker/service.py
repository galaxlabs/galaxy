"""Orchestrates the full WhatsApp Voice & Vision Contract Decoder pipeline."""

from __future__ import annotations

from .analyzer import ContractAnalyzer
from .evolution_client import WhatsAppSender
from .galaxy_client import DecoderStore
from .guardrails import (
    BLURRED_IMAGE_REPLY_UR,
    QUOTA_EXCEEDED_REPLY_UR,
    format_urdu_reply,
    redact_sensitive_text,
)
from .models import InboundWhatsAppEvent, ProcessingOutcome
from .tts import TTSProvider


class ContractDecoderService:
    def __init__(
        self,
        *,
        store: DecoderStore,
        analyzer: ContractAnalyzer,
        tts: TTSProvider,
        sender: WhatsAppSender,
    ):
        self.store = store
        self.analyzer = analyzer
        self.tts = tts
        self.sender = sender

    def process_event(self, event: InboundWhatsAppEvent) -> ProcessingOutcome:
        # 1. Idempotency guard — never double-process or double-charge quota
        if self.store.has_message(event.channel_message_id):
            return ProcessingOutcome(
                status="duplicate_ignored",
                channel_message_id=event.channel_message_id,
                phone=event.phone,
            )

        # 2. User lookup + daily quota check
        user = self.store.get_or_create_user(event.phone, event.display_name)
        used_today = self.store.count_queries_today(event.phone)
        daily_limit = int(user.get("daily_limit", 3))
        if used_today >= daily_limit:
            self.sender.send_text(event.phone, QUOTA_EXCEEDED_REPLY_UR)
            self.store.save_voice_query({
                "channel_message_id": event.channel_message_id,
                "user": event.phone,
                "direction": "outbound",
                "transcript_text": redact_sensitive_text(event.text),
                "reply_text": QUOTA_EXCEEDED_REPLY_UR,
                "status": "sent",
            })
            return ProcessingOutcome(
                status="quota_exceeded",
                channel_message_id=event.channel_message_id,
                phone=event.phone,
                reply_text=QUOTA_EXCEEDED_REPLY_UR,
            )

        # 3. Analyze contract (Vision + Audio + Text)
        analysis = self.analyzer.analyze(
            user_text=event.text,
            image_bytes=event.image_bytes,
            image_mime=event.image_mime,
            audio_bytes=event.audio_bytes,
            audio_mime=event.audio_mime,
        )

        # 4. Honest refusal on unreadable / blurred image
        if not analysis.readable:
            audio = self.tts.synthesize(BLURRED_IMAGE_REPLY_UR)
            if audio:
                self.sender.send_audio(event.phone, audio)
            self.sender.send_text(event.phone, BLURRED_IMAGE_REPLY_UR)
            self.store.save_voice_query({
                "channel_message_id": event.channel_message_id,
                "user": event.phone,
                "direction": "inbound",
                "transcript_text": redact_sensitive_text(event.text),
                "reply_text": BLURRED_IMAGE_REPLY_UR,
                "status": "sent",
            })
            return ProcessingOutcome(
                status="blurred_image",
                channel_message_id=event.channel_message_id,
                phone=event.phone,
                reply_text=BLURRED_IMAGE_REPLY_UR,
                audio_sent=audio is not None,
            )

        # 5. Persist redacted document & analysis records
        doc_id = self.store.save_document({
            "title": f"{analysis.document_type} ({event.phone[-4:]})",
            "user": event.phone,
            "document_type": analysis.document_type,
            "source_channel": "whatsapp",
            "extracted_text": redact_sensitive_text(analysis.extracted_text),
            "status": "completed",
        })
        analysis_id = self.store.save_analysis({
            "title": f"Analysis {doc_id}",
            "document": doc_id,
            "user": event.phone,
            "plain_summary_ur": analysis.summary_ur,
            "red_flags_text": "\n".join(analysis.red_flags),
            "questions_to_ask": "\n".join(analysis.questions_to_ask),
            "risk_level": analysis.risk_level,
            "disclaimer_shown": 1,
            "model_used": analysis.model_used,
            "tokens_used": analysis.tokens_used,
            "latency_ms": analysis.latency_ms,
        })

        # 6. Format Urdu reply (with mandatory legal disclaimer) + TTS + send
        reply_text = format_urdu_reply(
            summary_ur=analysis.summary_ur,
            red_flags=analysis.red_flags,
            questions_to_ask=analysis.questions_to_ask,
            risk_level=analysis.risk_level,
        )
        audio = self.tts.synthesize(reply_text)
        if audio:
            self.sender.send_audio(event.phone, audio)
        self.sender.send_text(event.phone, reply_text)

        self.store.save_voice_query({
            "channel_message_id": event.channel_message_id,
            "user": event.phone,
            "document": doc_id,
            "direction": "inbound",
            "transcript_text": redact_sensitive_text(event.text),
            "reply_text": redact_sensitive_text(reply_text),
            "status": "sent",
        })
        self.store.increment_user_queries(event.phone)

        return ProcessingOutcome(
            status="replied",
            channel_message_id=event.channel_message_id,
            phone=event.phone,
            reply_text=reply_text,
            audio_sent=audio is not None,
            document_id=doc_id,
            analysis_id=analysis_id,
        )
