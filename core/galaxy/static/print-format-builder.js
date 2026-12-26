(() => {
  "use strict";

  const root = document.querySelector("[data-print-builder]");
  if (!root) return;
  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-pf-status]");
  const listEl = root.querySelector("[data-pf-list-items]");
  const previewEl = root.querySelector("[data-pf-preview]");
  const delBtn = root.querySelector("[data-pf-delete]");
  const dtSel = root.querySelector('[data-pf-input="doctype"]');

  let store = { doctypes: [], formats: [] };
  let activeId = null;

  function setStatus(msg, kind = "idle") {
    if (!statusEl) return;
    statusEl.textContent = msg;
    statusEl.dataset.state = kind;
  }

  function esc(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  async function api(url, options = {}) {
    const resp = await fetch(url, {
      ...options,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf, ...(options.headers || {}) },
    });
    const json = await resp.json();
    if (!resp.ok) throw new Error(json.error?.message || "Request failed");
    return json.data;
  }

  function currentPayload() {
    const csv = root.querySelector('[data-pf-input="fields_csv"]').value || "";
    const fields = csv.split(",").map((x) => x.trim()).filter(Boolean);
    return {
      name: root.querySelector('[data-pf-input="name"]').value.trim(),
      doctype: dtSel.value,
      page_size: root.querySelector('[data-pf-input="page_size"]').value,
      orientation: root.querySelector('[data-pf-input="orientation"]').value,
      header_html: root.querySelector('[data-pf-input="header_html"]').value,
      footer_html: root.querySelector('[data-pf-input="footer_html"]').value,
      layout_json: JSON.stringify(fields.map((fieldname) => ({ fieldname, label: fieldname }))),
      is_default: root.querySelector('[data-pf-input="is_default"]').checked,
    };
  }

  function renderPreview() {
    const p = currentPayload();
    const fields = JSON.parse(p.layout_json || "[]");
    previewEl.dataset.size = p.page_size;
    previewEl.innerHTML = `
      <div class="pf-sheet-head"><strong>${esc(p.header_html || p.name || "Untitled Print Format")}</strong><span>${esc(p.doctype)} · ${esc(p.page_size)} (${esc(p.orientation)})</span></div>
      <div class="pf-sheet-grid">
        ${fields.length ? fields.map((f) => `<div class="pf-sheet-cell"><small>${esc(f.label)}</small><span>{{ doc.${esc(f.fieldname)} }}</span></div>`).join("") : '<p class="pm-empty">Add comma-separated fieldnames above to preview blocks.</p>'}
      </div>
      <div class="pf-sheet-foot">${esc(p.footer_html || "Footer text")}</div>
    `;
  }

  function loadIntoForm(fmt) {
    activeId = fmt ? fmt.id : null;
    root.querySelector('[data-pf-input="name"]').value = fmt?.name || "";
    if (fmt?.doctype) dtSel.value = fmt.doctype;
    root.querySelector('[data-pf-input="page_size"]').value = fmt?.page_size || "A4";
    root.querySelector('[data-pf-input="orientation"]').value = fmt?.orientation || "portrait";
    root.querySelector('[data-pf-input="header_html"]').value = fmt?.header_html || "";
    root.querySelector('[data-pf-input="footer_html"]').value = fmt?.footer_html || "";
    root.querySelector('[data-pf-input="is_default"]').checked = Boolean(fmt?.is_default);
    let fields = [];
    try { fields = JSON.parse(fmt?.layout_json || "[]"); } catch {}
    root.querySelector('[data-pf-input="fields_csv"]').value = fields.map((f) => f.fieldname).join(", ");
    delBtn.hidden = !activeId;
    renderPreview();
    renderList();
  }

  function renderList() {
    listEl.innerHTML = store.formats.length
      ? store.formats.map((f) => `
        <button type="button" class="pf-item ${f.id === activeId ? "is-active" : ""}" data-pf-select="${esc(f.id)}">
          <strong>${esc(f.name)}</strong>
          <small>${esc(f.doctype)} · ${esc(f.page_size)}${f.is_default ? " · Default" : ""}</small>
        </button>`).join("")
      : '<p class="pm-empty">No print formats yet.</p>';
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      store = await api("/api/v1/studio/print-formats");
      dtSel.innerHTML = store.doctypes.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
      renderList();
      if (store.formats.length && !activeId) loadIntoForm(store.formats[0]);
      else renderPreview();
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  }

  root.addEventListener("input", renderPreview);
  root.addEventListener("change", renderPreview);

  root.addEventListener("click", async (event) => {
    const sel = event.target.closest("[data-pf-select]");
    if (sel) {
      const fmt = store.formats.find((f) => f.id === sel.dataset.pfSelect);
      if (fmt) loadIntoForm(fmt);
      return;
    }
    if (event.target.closest("[data-pf-save]")) {
      const p = currentPayload();
      if (!p.name) { setStatus("Format name required", "error"); return; }
      setStatus("Saving...", "working");
      try {
        const saved = await api("/api/v1/studio/print-formats", {
          method: "POST",
          body: JSON.stringify({ action: activeId ? "update" : "create", id: activeId, ...p }),
        });
        activeId = saved.id;
        await load();
        loadIntoForm(saved);
        setStatus("Saved", "saved");
      } catch (err) {
        setStatus(`Error: ${err.message}`, "error");
      }
      return;
    }
    if (event.target.closest("[data-pf-delete]") && activeId) {
      try {
        await api("/api/v1/studio/print-formats", {
          method: "POST",
          body: JSON.stringify({ action: "delete", id: activeId }),
        });
        activeId = null;
        await load();
        loadIntoForm(null);
        setStatus("Deleted", "saved");
      } catch (err) {
        setStatus(`Error: ${err.message}`, "error");
      }
    }
  });

  document.querySelector("[data-pf-new]")?.addEventListener("click", () => loadIntoForm(null));
  document.querySelector("[data-pf-print]")?.addEventListener("click", () => window.print());

  load();
})();
