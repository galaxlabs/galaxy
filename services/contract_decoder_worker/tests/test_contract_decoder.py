"""Unit and end-to-end tests for Contract Decoder app spec and worker."""

from __future__ import annotations

import json
from pathlib import Path
import sys

from starlette.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "core"))
sys.path.insert(0, str(REPO_ROOT / "services"))

from galaxy.app_runtime.manifest import parse_manifest_text  # noqa: E402

from contract_decoder_worker.analyzer import MockContractAnalyzer  # noqa: E402
from contract_decoder_worker.app import create_app  # noqa: E402
from contract_decoder_worker.evolution_client import parse_evolution_webhook  # noqa: E402
from contract_decoder_worker.galaxy_client import InMemoryDecoderStore  # noqa: E402
from contract_decoder_worker.guardrails import (  # noqa: E402
    DISCLAIMER_UR,
    ensure_disclaimer,
    redact_sensitive_text,
)
from contract_decoder_worker.models import InboundWhatsAppEvent  # noqa: E402
from contract_decoder_worker.service import ContractDecoderService  # noqa: E402


class _FakeTTS:
    def synthesize(self, text_ur: str) -> bytes | None:
        return f"audio:{len(text_ur)}".encode("utf-8")


class _FakeSender:
    def __init__(self) -> None:
        self.texts: list[tuple[str, str]] = []
        self.audios: list[tuple[str, bytes]] = []

    def send_text(self, phone: str, text: str) -> None:
        self.texts.append((phone, text))

    def send_audio(self, phone: str, audio_bytes: bytes, mime: str = "audio/ogg") -> None:
        self.audios.append((phone, audio_bytes))


def _make_service(daily_limit: int = 3):
    store = InMemoryDecoderStore(default_daily_limit=daily_limit)
    sender = _FakeSender()
    service = ContractDecoderService(
        store=store,
        analyzer=MockContractAnalyzer(),
        tts=_FakeTTS(),
        sender=sender,
    )
    return service, store, sender


def test_app_manifest_passes_galaxy_validator():
    manifest_path = REPO_ROOT / "apps" / "contract_decoder" / "app.json"
    manifest = parse_manifest_text(manifest_path.read_text(encoding="utf-8"))
    assert manifest.app_name == "contract_decoder"
    assert manifest.modules == ("decoder",)


def test_all_five_doctypes_are_valid():
    doctype_dir = REPO_ROOT / "apps" / "contract_decoder" / "modules" / "decoder" / "doctypes"
    folders = sorted(p for p in doctype_dir.iterdir() if p.is_dir())
    assert len(folders) == 5

    names = set()
    loaded = []
    for folder in folders:
        schema_path = folder / "schema.json"
        assert schema_path.is_file()
        assert (folder / "controller.py").is_file()
        assert (folder / "tests.py").is_file()
        data = json.loads(schema_path.read_text(encoding="utf-8"))
        assert data["module"] == "decoder"
        assert data["application"] == "contract_decoder"
        assert len(data["fields"]) >= 5
        names.add(data["name"])
        loaded.append(data)

    expected = {
        "Decoder User",
        "Contract Document",
        "Contract Analysis",
        "Voice Query",
        "Decoder Subscription",
    }
    assert names == expected

    # Every Link field must target one of our 5 DocTypes
    for data in loaded:
        for field in data["fields"]:
            if field["fieldtype"] == "Link":
                assert field["options"] in expected


def test_redact_sensitive_identifiers():
    raw = "CNIC 35202-1234567-1, IBAN PK36SCBL0000001123456702, Account No: 012345678912"
    cleaned = redact_sensitive_text(raw)
    assert "35202-1234567-1" not in cleaned
    assert "PK36SCBL0000001123456702" not in cleaned
    assert "012345678912" not in cleaned
    assert "[REDACTED-CNIC]" in cleaned
    assert "[REDACTED-IBAN]" in cleaned


def test_disclaimer_always_present():
    out = ensure_disclaimer("یہ کرایہ نامہ ہے۔")
    assert DISCLAIMER_UR in out
    assert out.count(DISCLAIMER_UR) == 1
    assert ensure_disclaimer(out).count(DISCLAIMER_UR) == 1


def test_end_to_end_pipeline_and_audio_reply():
    svc, store, sender = _make_service()
    event = InboundWhatsAppEvent(
        channel_message_id="MSG-001",
        phone="923001234567",
        display_name="Ali",
        text="اس کاغذ میں میرے خلاف کیا لکھا ہے؟",
        image_bytes=b"VALID_CONTRACT",
    )
    outcome = svc.process_event(event)
    assert outcome.status == "replied"
    assert outcome.audio_sent is True
    assert DISCLAIMER_UR in outcome.reply_text
    assert "خطرناک شقیں:" in outcome.reply_text
    assert len(sender.texts) == 1
    assert len(sender.audios) == 1
    assert store.count_queries_today("923001234567") == 1


def test_idempotency_ignores_duplicate_message_id():
    svc, store, sender = _make_service()
    event = InboundWhatsAppEvent(channel_message_id="MSG-DUP", phone="923001112233", text="check")
    first = svc.process_event(event)
    second = svc.process_event(event)
    assert first.status == "replied"
    assert second.status == "duplicate_ignored"
    assert len(sender.texts) == 1
    assert store.count_queries_today("923001112233") == 1


def test_blurred_image_refuses_without_hallucinating():
    svc, store, sender = _make_service()
    event = InboundWhatsAppEvent(
        channel_message_id="MSG-BLUR",
        phone="923009998877",
        image_bytes=b"BLURRED",
    )
    outcome = svc.process_event(event)
    assert outcome.status == "blurred_image"
    assert "تصویر صاف نہیں" in outcome.reply_text
    assert DISCLAIMER_UR in outcome.reply_text
    assert len(store.documents) == 0


def test_daily_quota_blocks_fourth_query():
    svc, store, _ = _make_service(daily_limit=3)
    for idx in range(1, 4):
        out = svc.process_event(
            InboundWhatsAppEvent(channel_message_id=f"Q-{idx}", phone="923005554433", text="check")
        )
        assert out.status == "replied"

    fourth = svc.process_event(
        InboundWhatsAppEvent(channel_message_id="Q-4", phone="923005554433", text="check")
    )
    assert fourth.status == "quota_exceeded"
    assert "3 مفت سوالات" in fourth.reply_text
    assert "EasyPaisa" in fourth.reply_text
    assert store.count_queries_today("923005554433") == 3


def test_evolution_webhook_and_health_route():
    svc, _, sender = _make_service()
    client = TestClient(create_app(svc))

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True

    payload = {
        "data": {
            "key": {"id": "EVO-100", "remoteJid": "923001234567@s.whatsapp.net", "fromMe": False},
            "pushName": "Usman",
            "message": {"conversation": "اس معاہدے کو آسان اردو میں سمجھا دیں"},
        }
    }
    parsed = parse_evolution_webhook(payload)
    assert parsed is not None
    assert parsed.phone == "923001234567"

    resp = client.post("/webhooks/evolution", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["status"] == "replied"
    assert body["audio_sent"] is True
    assert len(sender.texts) == 1
