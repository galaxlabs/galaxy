#!/usr/bin/env python
"""Generate a static HTML design reference of Frappe's DocType form layout.

Reads frappe-v16-source/doctype.json and emits a self-contained static HTML
page (vanilla JS tabs + CSS) that mirrors Frappe's real DocType tabs, sections,
field groups and field options. This is a DESIGN REFERENCE for building each
Galaxy builder tab, not a runtime template.
"""

from __future__ import annotations

import json
from pathlib import Path

FRAPPE_JSON = Path(r"E:\Projects\galaxy\frappe-v16-source\frappe\core\doctype\doctype\doctype.json")
OUT = Path(r"E:\Projects\galaxy\Galaxy V1\galaxy\web\templates\studio\doctype_layout_preview.html")


def _esc(value) -> str:
    if value is None:
        return ""
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _fmt_options(options: str | None) -> str:
    if not options:
        return ""
    items = [o for o in options.split("\n") if o.strip()]
    return "".join(
        f'<span class="opt-chip">{_esc(o.strip())}</span>' for o in items
    )


def _field_type_badge(fieldtype: str) -> str:
    tone = "layout" if fieldtype in ("Tab Break", "Section Break", "Column Break", "HTML", "Heading") else ("relation" if fieldtype in ("Link", "Dynamic Link", "Table", "Table MultiSelect") else "value")
    return f'<span class="ft-badge ft-{tone}">{_esc(fieldtype)}</span>'


def build() -> str:
    data = json.loads(FRAPPE_JSON.read_text(encoding="utf-8"))
    defs = {f["fieldname"]: f for f in data["fields"]}
    order = data["field_order"]

    # Walk field_order into tabs; treat Section/Column breaks as grouping hints.
    tabs: list[dict] = []
    current = None
    for fn in order:
        d = defs.get(fn, {})
        ft = d.get("fieldtype")
        if ft == "Tab Break":
            current = {"key": fn, "label": d.get("label") or fn, "sections": []}
            tabs.append(current)
        elif ft == "Section Break":
            if current:
                current["sections"].append(
                    {"key": fn, "label": d.get("label") or "General", "fields": []}
                )
        elif ft == "Column Break":
            pass
        else:
            if current is None:
                current = {"key": "unassigned", "label": "Unassigned", "sections": []}
                tabs.append(current)
            if not current["sections"]:
                current["sections"].append(
                    {"key": "general", "label": "General", "fields": []}
                )
            current["sections"][-1]["fields"].append(d)

    def render_field(d: dict) -> str:
        opts = _fmt_options(d.get("options"))
        reqd = '<span class="reqd-dot" title="Required">*</span>' if d.get("reqd") else ""
        default = d.get("default")
        dflt = (
            f'<span class="field-meta">default <code>{_esc(default)}</code></span>'
            if default is not None and default != "" else ""
        )
        desc = d.get("description")
        desc_html = f'<p class="field-desc">{_esc(desc)}</p>' if desc else ""
        return (
            '<div class="field-item">'
            f'<div class="field-item-head">{_field_type_badge(d.get("fieldtype", ""))} '
            f'<span class="field-name"><code>{_esc(d.get("fieldname", ""))}</code></span>'
            f'<span class="field-label">{_esc(d.get("label") or "")}{reqd}</span></div>'
            f'<div class="field-options">{opts}{dflt}</div>{desc_html}'
            "</div>"
        )

    tabs_html = ""
    panels_html = ""
    for ti, tab in enumerate(tabs):
        active = " active" if ti == 0 else ""
        tabs_html += (
            f'<button class="dt-tab{active}" role="tab" data-tab="{_esc(tab["key"])}" '
            f'aria-selected="{"true" if ti == 0 else "false"}">{_esc(tab["label"])} '
            f'<span class="tab-count">{len(tab["sections"])}</span></button>'
        )
        sections = "".join(
            '<section class="dt-section">'
            f'<h2 class="dt-section-title">{_esc(s["label"])} '
            f'<span class="section-count">{len(s["fields"])} fields</span></h2>'
            f'<div class="dt-fields">{"" .join(render_field(f) for f in s["fields"])}</div>'
            "</section>"
            for s in tab["sections"]
        )
        panels_html += (
            f'<div class="dt-panel{active}" role="tabpanel" data-panel="{_esc(tab["key"])}">'
            f'<div class="dt-sections">{sections}</div></div>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Frappe DocType Form Layout — Design Reference</title>
<style>
  :root {{
    --bg:#f4f6f9; --panel:#fff; --border:#dfe3ea; --text:#1c2330;
    --muted:#6b7686; --accent:#2563eb; --accent-dark:#1d4ed8;
    --violet:#7c3aed; --blue:#2563eb; --green:#059669; --amber:#d97706;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;
         background:var(--bg); color:var(--text); line-height:1.5; }}
  .topbar {{ background:#141a26; color:#fff; padding:12px 24px; display:flex; align-items:center; gap:16px; }}
  .topbar .brand {{ font-weight:700; }}
  .topbar .sub {{ color:#9fb0c8; font-size:13px; }}
  .wrap {{ max-width:1440px; margin:20px auto; padding:0 24px; }}
  .page-head {{ display:flex; align-items:flex-end; justify-content:space-between; gap:12px; border-bottom:1px solid var(--border); padding-bottom:16px; margin-bottom:16px; }}
  .page-head h1 {{ margin:0; font-size:26px; }}
  .page-kicker {{ color:var(--muted); font-size:11px; letter-spacing:.12em; text-transform:uppercase; margin:0 0 4px; }}
  .note {{ background:#eff6ff; border:1px solid #bfdbfe; color:#1e40af; border-radius:10px; padding:12px 16px; font-size:13px; margin-bottom:20px; }}
  .stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:24px; }}
  .stat {{ background:var(--panel); border:1px solid var(--border); border-radius:10px; padding:12px 16px; }}
  .stat .lbl {{ font-size:11px; font-weight:700; text-transform:uppercase; color:var(--muted); }}
  .stat .val {{ font-size:22px; font-weight:700; }}
  .dt-shell {{ background:var(--panel); border:1px solid var(--border); border-radius:12px; overflow:hidden; }}
  .dt-tabbar {{ display:flex; gap:2px; overflow-x:auto; background:#f8f9fb; border-bottom:1px solid var(--border); padding:8px 8px 0; }}
  .dt-tab {{ border:none; background:none; padding:10px 18px; cursor:pointer; font-size:14px; font-weight:600;
             color:var(--muted); border-bottom:3px solid transparent; white-space:nowrap; }}
  .dt-tab.active {{ color:var(--accent); border-bottom-color:var(--accent); }}
  .dt-tab:hover {{ color:var(--text); }}
  .tab-count, .section-count {{ display:inline-block; background:#e2e8f0; color:#475569; border-radius:999px;
              font-size:11px; font-weight:700; padding:0 8px; margin-left:6px; }}
  .dt-panel {{ display:none; padding:20px; }}
  .dt-panel.active {{ display:block; }}
  .dt-section {{ margin-bottom:24px; }}
  .dt-section-title {{ font-size:13px; font-weight:700; text-transform:uppercase; color:#475569;
             letter-spacing:.05em; border-bottom:1px solid var(--border); padding-bottom:8px; margin:0 0 12px; }}
  .dt-fields {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(340px,1fr)); gap:10px; }}
  .field-item {{ border:1px solid var(--border); border-radius:8px; padding:10px 12px; background:#fbfcfe; }}
  .field-item-head {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }}
  .ft-badge {{ font-size:10px; font-weight:700; text-transform:uppercase; padding:2px 8px; border-radius:999px; }}
  .ft-layout {{ background:#ede9fe; color:var(--violet); }}
  .ft-relation {{ background:#dbeafe; color:var(--blue); }}
  .ft-value {{ background:#d1fae5; color:var(--green); }}
  .field-name code {{ background:#f1f5f9; padding:1px 5px; border-radius:4px; font-size:12px; color:#475569; }}
  .field-label {{ font-size:14px; font-weight:600; }}
  .reqd-dot {{ color:#dc2626; }}
  .field-options {{ display:flex; flex-wrap:wrap; gap:4px; margin-top:6px; align-items:center; }}
  .opt-chip {{ font-size:11px; background:#eef2ff; color:#4338ca; border:1px solid #c7d2fe; border-radius:4px; padding:1px 6px; }}
  .field-meta {{ font-size:11px; color:var(--muted); }}
  .field-meta code {{ background:#f1f5f9; padding:0 4px; border-radius:3px; }}
  .field-desc {{ font-size:12px; color:var(--muted); margin:4px 0 0; }}
  @media (max-width:700px) {{ .stats {{ grid-template-columns:repeat(2,1fr); }} .dt-fields {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
  <div class="topbar"><span class="brand">Galaxy · Design Reference</span><span class="sub">Frappe DocType form layout — tabs, sections, fields &amp; options</span></div>
  <div class="wrap">
    <div class="page-head">
      <div><p class="page-kicker">Reference source</p><h1>DocType Layout Preview (Frappe v16)</h1></div>
      <span class="stat" style="margin:0"><span class="lbl">Tabs</span><span class="val">{len(tabs)}</span></span>
    </div>
    <div class="note">This static page reproduces Frappe&rsquo;s actual DocType form structure so we can design each Galaxy builder tab one by one. Click a tab to inspect its sections, fields and options. It is a design reference, not the runtime builder.</div>
    <div class="stats">
      <div class="stat"><span class="lbl">DocType</span><span class="val">Module Def</span></div>
      <div class="stat"><span class="lbl">Fields</span><span class="val">{len(defs)}</span></div>
      <div class="stat"><span class="lbl">Field Order</span><span class="val">{len(order)}</span></div>
      <div class="stat"><span class="lbl">Engine</span><span class="val">{_esc(data.get("engine") or "InnoDB")}</span></div>
    </div>
    <div class="dt-shell">
      <div class="dt-tabbar" role="tablist">{tabs_html}</div>
      {panels_html}
    </div>
  </div>
  <script>
    (function () {{
      "use strict";
      var tabs = Array.from(document.querySelectorAll(".dt-tab"));
      var panels = Array.from(document.querySelectorAll(".dt-panel"));
      tabs.forEach(function (tab) {{
        tab.addEventListener("click", function () {{
          tabs.forEach(function (t) {{
            var on = t === tab;
            t.classList.toggle("active", on);
            t.setAttribute("aria-selected", on ? "true" : "false");
          }});
          panels.forEach(function (p) {{
            p.classList.toggle("active", p.dataset.panel === tab.dataset.tab);
          }});
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def main() -> None:
    html = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"wrote {OUT} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
