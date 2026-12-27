"""RTL Urdu/Arabic/English printable HTML & optional Chromium PDF engine.

Clean-room port of legacy galaxy's printing module:
- 100% HTML-escaped values (zero XSS).
- Strictly omits sensitive/hidden/layout fields.
- Urdu/Arabic RTL font stack built in.
- PDF rendering uses Playwright Chromium when installed (optional).
"""

from __future__ import annotations

import html
from datetime import UTC, datetime
from typing import Any

from galaxy.model.compiler import CompiledMetaBundle

_RTL_LANGS = frozenset({"ur", "ar", "fa"})


def render_document_html(
    bundle: CompiledMetaBundle,
    doc_data: dict[str, Any],
    *,
    lang: str = "en",
    page_size: str = "A4",
    title: str | None = None,
) -> str:
    """Render a safe, self-contained printable HTML document."""
    is_rtl = lang in _RTL_LANGS
    direction = "rtl" if is_rtl else "ltr"
    font_stack = (
        "'Noto Nastaliq Urdu', 'Noto Naskh Arabic', 'Segoe UI', Tahoma, sans-serif"
        if is_rtl
        else "'Inter', 'Segoe UI', system-ui, -apple-system, sans-serif"
    )
    heading = html.escape(title or str(doc_data.get("name") or bundle.doctype))
    dt_label = html.escape(bundle.doctype)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")

    rows_html: list[str] = []
    for f in bundle.fields:
        if f.is_layout or f.is_child_table or f.sensitive or f.hidden or getattr(f, "print_hide", False) or f.fieldtype == "Secret":
            continue
        raw = doc_data.get(f.fieldname)
        if raw is None or raw == "":
            continue
        label = html.escape(f.label or f.fieldname)
        val = html.escape(str(raw))
        rows_html.append(f"<tr><th>{label}</th><td>{val}</td></tr>")

    body_rows = "\n".join(rows_html) or '<tr><td colspan="2">No printable fields.</td></tr>'
    return f"""<!DOCTYPE html>
<html lang="{html.escape(lang)}" dir="{direction}">
<head>
<meta charset="utf-8">
<title>{heading} — {dt_label}</title>
<style>
  @page {{ size: {html.escape(page_size)}; margin: 16mm 14mm; }}
  body {{ font-family: {font_stack}; color: #111827; margin: 0; padding: 24px; line-height: 1.6; }}
  .head {{ display: flex; justify-content: space-between; align-items: baseline; border-bottom: 2px solid #18181b; padding-bottom: 10px; margin-bottom: 18px; }}
  .head h1 {{ font-size: 20px; margin: 0; }}
  .head span {{ font-size: 12px; color: #6b7280; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #e5e7eb; padding: 8px 10px; text-align: start; vertical-align: top; }}
  th {{ width: 32%; color: #4b5563; font-weight: 600; background: #f9fafb; }}
  .foot {{ margin-top: 24px; font-size: 11px; color: #9ca3af; text-align: end; }}
</style>
</head>
<body>
  <div class="head">
    <h1>{heading}</h1>
    <span>{dt_label}</span>
  </div>
  <table>
    {body_rows}
  </table>
  <div class="foot">Printed via Galaxy · {stamp}</div>
</body>
</html>
"""


def render_html_to_pdf(html_content: str, *, page_size: str = "A4") -> bytes:
    """Render HTML to PDF bytes using optional Playwright Chromium."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "PDF rendering requires optional dependency 'playwright'. "
            "Install with: pip install playwright && python -m playwright install chromium"
        ) from exc
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.set_content(html_content, wait_until="networkidle")
            return page.pdf(
                format=page_size,
                print_background=True,
                margin={"top": "16mm", "bottom": "16mm", "left": "14mm", "right": "14mm"},
            )
        finally:
            browser.close()
