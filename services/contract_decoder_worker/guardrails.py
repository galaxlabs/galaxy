"""Mandatory legal disclaimer, privacy redaction, and voice formatting guardrails."""

from __future__ import annotations

import re
from typing import Sequence

DISCLAIMER_UR = (
    "نوٹ: یہ صرف آسان تفہیم اور آگاہی کے لیے ہے، باقاعدہ قانونی مشورہ یا وکیل کی رائے نہیں۔"
)

BLURRED_IMAGE_REPLY_UR = (
    "تصویر صاف نہیں ہے، اس لیے میں غلط اندازہ نہیں لگاؤں گا۔ "
    "براہِ کرم اچھی روشنی میں معاہدے کی سیدھی اور واضح تصویر دوبارہ بھیجیں۔\n\n"
    f"{DISCLAIMER_UR}"
)

QUOTA_EXCEEDED_REPLY_UR = (
    "آج کے 3 مفت سوالات مکمل ہو گئے ہیں۔ مزید لامحدود معاہدہ چیک کرنے کے لیے "
    "ماہانہ پلان (200 تا 500 روپے، EasyPaisa / JazzCash) فعال کریں یا کل دوبارہ کوشش کریں۔\n\n"
    f"{DISCLAIMER_UR}"
)

# Patterns for sensitive Pakistani personal/financial identifiers
_CNIC_RE = re.compile(r"\b\d{5}-\d{7}-\d\b")
_IBAN_PK_RE = re.compile(r"\bPK\d{2}[A-Z]{4}\d{16}\b", re.IGNORECASE)
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_ACCOUNT_LABEL_RE = re.compile(
    r"(?i)(account\s*(?:no|number|#)?\s*[:\-]?\s*)(\d{8,18})"
)


def redact_sensitive_text(text: str) -> str:
    """Strip CNIC, PK IBAN, card numbers, and labeled bank accounts before logging."""
    if not text:
        return ""
    out = _CNIC_RE.sub("[REDACTED-CNIC]", text)
    out = _IBAN_PK_RE.sub("[REDACTED-IBAN]", out)
    out = _ACCOUNT_LABEL_RE.sub(r"\1[REDACTED-ACCOUNT]", out)
    out = _CARD_RE.sub("[REDACTED-NUMBER]", out)
    return out


def ensure_disclaimer(text: str) -> str:
    """Always append the mandatory Urdu disclaimer if not already present."""
    cleaned = (text or "").strip()
    if DISCLAIMER_UR in cleaned:
        return cleaned
    if not cleaned:
        return DISCLAIMER_UR
    return f"{cleaned}\n\n{DISCLAIMER_UR}"


def format_urdu_reply(
    *,
    summary_ur: str,
    red_flags: Sequence[str],
    questions_to_ask: Sequence[str],
    risk_level: str = "medium",
) -> str:
    """Format a concise, WhatsApp-friendly Urdu response with mandatory disclaimer."""
    risk_label = {
        "low": "کم خطرہ",
        "medium": "درمیانہ خطرہ — توجہ درکار",
        "high": "زیادہ خطرہ — دستخط سے پہلے ضرور جانچیں",
    }.get(risk_level.lower(), "توجہ درکار")

    parts = [f"خلاصہ ({risk_label}):", summary_ur.strip()]

    if red_flags:
        parts.append("\nخطرناک شقیں:")
        for idx, flag in enumerate(red_flags[:5], start=1):
            parts.append(f"{idx}. {flag.strip()}")

    if questions_to_ask:
        parts.append("\nدستخط سے پہلے پوچھنے والے سوال:")
        for idx, q in enumerate(questions_to_ask[:3], start=1):
            parts.append(f"{idx}. {q.strip()}")

    return ensure_disclaimer("\n".join(parts))
