"""Pluggable Contract Analyzer (Gemini 2.5 Flash + Mock for local tests)."""

from __future__ import annotations

import base64
import json
import time
from typing import Protocol

import httpx

from .models import AnalysisResult

SYSTEM_PROMPT = """You are a careful contract reading assistant for ordinary Pakistani citizens.
Analyze the provided contract image/text and optional Urdu voice question.
Return STRICT JSON ONLY with keys:
{
  "readable": true/false,
  "document_type": "Rent Agreement" | "Stamp Paper" | "Loan" | "Sale/Bayana" | "Employment" | "Other",
  "extracted_text": "brief verbatim key clauses",
  "summary_ur": "2-3 simple Urdu sentences explaining what this paper is",
  "red_flags": ["up to 5 risky clauses in simple Urdu"],
  "questions_to_ask": ["3 practical Urdu questions to ask before signing"],
  "risk_level": "low" | "medium" | "high"
}
Rules:
- If the image is blurry, dark, cut off, or unreadable, set "readable": false and do NOT invent clauses.
- Never give formal legal counsel. Keep language simple and honest.
"""


class ContractAnalyzer(Protocol):
    def analyze(
        self,
        *,
        user_text: str = "",
        image_bytes: bytes | None = None,
        image_mime: str = "image/jpeg",
        audio_bytes: bytes | None = None,
        audio_mime: str = "audio/ogg",
    ) -> AnalysisResult: ...


class GeminiContractAnalyzer:
    """Calls Gemini 2.5 Flash via REST API with image + audio + text in one pass."""

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash", timeout: float = 45.0):
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def analyze(
        self,
        *,
        user_text: str = "",
        image_bytes: bytes | None = None,
        image_mime: str = "image/jpeg",
        audio_bytes: bytes | None = None,
        audio_mime: str = "audio/ogg",
    ) -> AnalysisResult:
        started = time.monotonic()
        parts: list[dict] = [{"text": SYSTEM_PROMPT}]
        if user_text:
            parts.append({"text": f"User question: {user_text}"})
        if image_bytes:
            parts.append({
                "inline_data": {
                    "mime_type": image_mime,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                }
            })
        if audio_bytes:
            parts.append({
                "inline_data": {
                    "mime_type": audio_mime,
                    "data": base64.b64encode(audio_bytes).decode("ascii"),
                }
            })

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
        }
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(url, params={"key": self.api_key}, json=payload)
            resp.raise_for_status()
            data = resp.json()

        raw_text = (
            data.get("candidates", [{}])[0]
            .get("content", {})
            .get("parts", [{}])[0]
            .get("text", "{}")
        )
        parsed = json.loads(raw_text)
        usage = data.get("usageMetadata", {})
        latency_ms = int((time.monotonic() - started) * 1000)

        return AnalysisResult(
            readable=bool(parsed.get("readable", False)),
            document_type=str(parsed.get("document_type", "Other")),
            extracted_text=str(parsed.get("extracted_text", "")),
            summary_ur=str(parsed.get("summary_ur", "")),
            red_flags=tuple(str(x) for x in parsed.get("red_flags", [])[:5]),
            questions_to_ask=tuple(str(x) for x in parsed.get("questions_to_ask", [])[:3]),
            risk_level=str(parsed.get("risk_level", "medium")),
            model_used=self.model,
            tokens_used=int(usage.get("totalTokenCount", 0)),
            latency_ms=latency_ms,
        )


class MockContractAnalyzer:
    """Deterministic analyzer for local tests without external API calls."""

    def __init__(self, result: AnalysisResult | None = None):
        self._result = result

    def analyze(
        self,
        *,
        user_text: str = "",
        image_bytes: bytes | None = None,
        image_mime: str = "image/jpeg",
        audio_bytes: bytes | None = None,
        audio_mime: str = "audio/ogg",
    ) -> AnalysisResult:
        if self._result is not None:
            return self._result
        if image_bytes == b"BLURRED":
            return AnalysisResult(readable=False, model_used="mock")
        return AnalysisResult(
            readable=True,
            document_type="Rent Agreement",
            extracted_text="Annual rent increase 20%. Deposit non-refundable.",
            summary_ur="یہ ایک دکان کا کرایہ نامہ ہے جو 11 ماہ کے لیے ہے۔",
            red_flags=(
                "ہر سال کرایہ 20% بڑھانے کی شرط لکھی ہے (عام شرح 10% ہوتی ہے)۔",
                "سیکیورٹی ڈپازٹ واپس نہ ملنے کی شق موجود ہے۔",
            ),
            questions_to_ask=(
                "کیا سیکیورٹی ڈپازٹ خالی کرنے پر واپس ملے گا؟",
                "مرمت کے اخراجات مالک مکان کے ذمے ہوں گے یا کرایہ دار کے؟",
                "معاہدہ ختم کرنے کا نوٹس کتنے دن پہلے دینا ہوگا؟",
            ),
            risk_level="high",
            model_used="mock",
            tokens_used=120,
            latency_ms=15,
        )
