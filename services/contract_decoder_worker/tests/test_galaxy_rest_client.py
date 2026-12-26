"""Tests for GalaxyRestClient (HTTP/CSRF contract) and 10 sample contract scenarios."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import httpx

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "services"))

from contract_decoder_worker.analyzer import MockContractAnalyzer  # noqa: E402
from contract_decoder_worker.galaxy_client import GalaxyRestClient, InMemoryDecoderStore  # noqa: E402
from contract_decoder_worker.guardrails import DISCLAIMER_UR  # noqa: E402
from contract_decoder_worker.sample_contracts import build_ten_sample_scenarios  # noqa: E402
from contract_decoder_worker.service import ContractDecoderService  # noqa: E402
from contract_decoder_worker.tts import NullTTS  # noqa: E402


class _FakeSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_text(self, phone: str, text: str) -> None:
        self.sent.append((phone, text))

    def send_audio(self, phone: str, audio_bytes: bytes, mime: str = "audio/ogg") -> None:
        pass


def test_galaxy_rest_client_auth_csrf_and_crud_contract():
    recorded: list[tuple[str, str, dict | None, str | None]] = []
    db: dict[str, list[dict]] = {
        "Decoder User": [],
        "Contract Document": [],
        "Contract Analysis": [],
        "Voice Query": [],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method
        csrf = request.headers.get("x-csrf-token")
        body = json.loads(request.content.decode("utf-8")) if request.content and request.headers.get("content-type", "").startswith("application/json") else None
        recorded.append((method, path, body, csrf))

        if method == "POST" and path == "/login":
            return httpx.Response(303, headers={"set-cookie": "session=ok"})
        if method == "GET" and path == "/api/v1/auth/me":
            return httpx.Response(200, json={"success": True, "data": {"user": "Administrator", "csrf_token": "tok-123"}})
        if path.startswith("/api/v1/resource/"):
            rest = path[len("/api/v1/resource/"):]
            parts = rest.split("/", 1)
            doctype = httpx.URL("http://x/" + parts[0]).path.lstrip("/")
            if method == "GET":
                return httpx.Response(200, json={"success": True, "data": db.get(doctype, [])})
            if method == "POST":
                assert csrf == "tok-123"
                assert body is not None and set(body) == {"data"}
                row = dict(body["data"])
                row["name"] = f"{doctype[:2].upper()}-{len(db[doctype]) + 1}"
                db[doctype].append(row)
                return httpx.Response(201, json={"success": True, "data": row})
            if method == "PATCH":
                assert csrf == "tok-123"
                assert body is not None and set(body) == {"data"}
                target_id = parts[1]
                for row in db[doctype]:
                    if row["name"] == target_id:
                        row.update(body["data"])
                        return httpx.Response(200, json={"success": True, "data": row})
        return httpx.Response(404, json={"success": False})

    mock_http = httpx.Client(base_url="http://galaxy.test", transport=httpx.MockTransport(handler))
    client = GalaxyRestClient(
        base_url="http://galaxy.test",
        username="Administrator",
        password="test-password",
        client=mock_http,
    )

    assert client.has_message("MSG-X") is False
    user = client.get_or_create_user("923001234567", "Ali")
    assert user["phone"] == "923001234567"
    assert client.count_queries_today("923001234567") == 0

    doc_id = client.save_document({"title": "Rent", "user": "923001234567"})
    assert doc_id.startswith("CO-")
    analysis_id = client.save_analysis({"title": "A1", "document": doc_id, "user": "923001234567"})
    assert analysis_id.startswith("CO-")
    client.save_voice_query({"channel_message_id": "MSG-X", "user": "923001234567", "direction": "inbound"})
    assert client.has_message("MSG-X") is True
    assert client.count_queries_today("923001234567") == 1

    client.increment_user_queries("923001234567")
    assert db["Decoder User"][0]["total_queries"] == 1


def test_ten_sample_pakistani_contracts_end_to_end():
    scenarios = build_ten_sample_scenarios()
    assert len(scenarios) == 10

    for sc in scenarios:
        store = InMemoryDecoderStore()
        sender = _FakeSender()
        svc = ContractDecoderService(
            store=store,
            analyzer=MockContractAnalyzer(result=sc.mock_result),
            tts=NullTTS(),
            sender=sender,
        )
        outcome = svc.process_event(sc.event)
        assert outcome.status == sc.expected_status, f"{sc.scenario_id} failed"
        assert DISCLAIMER_UR in outcome.reply_text, f"{sc.scenario_id} missing disclaimer"
        assert len(sender.sent) == 1

        if sc.scenario_id == "S06":
            stored_q = next(iter(store.voice_queries.values()))
            assert "35202-1234567-1" not in stored_q["transcript_text"]
            assert "PK36SCBL0000001123456702" not in stored_q["transcript_text"]
        if sc.scenario_id == "S03":
            stored_doc = next(iter(store.documents.values()))
            assert "123456789012" not in stored_doc["extracted_text"]
