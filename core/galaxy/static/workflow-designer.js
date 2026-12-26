(() => {
  "use strict";

  const root = document.querySelector("[data-workflow-designer]");
  if (!root) return;

  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-wf-status]");
  const dtSelect = root.querySelector("[data-wf-doctype]");
  const countEl = root.querySelector("[data-wf-count]");
  const canvas = root.querySelector("[data-wf-canvas]");
  const editor = root.querySelector("[data-wf-editor]");

  let store = { doctypes: [], states: [] };
  let activeDoctype = "";
  let selectedId = null;

  const DOCSTATUS_LABELS = { 0: "Draft", 1: "Submitted", 2: "Cancelled" };

  function setStatus(text, kind = "idle") {
    if (!statusEl) return;
    statusEl.textContent = text;
    statusEl.dataset.state = kind;
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  async function api(url, options = {}) {
    const resp = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrf,
        ...(options.headers || {}),
      },
    });
    const json = await resp.json();
    if (!resp.ok) throw new Error(json.error?.message || "Request failed");
    return json.data;
  }

  function currentStates() {
    return store.states.filter((s) => s.parent_doctype === activeDoctype);
  }

  function renderCanvas() {
    const states = currentStates();
    countEl.textContent = `${states.length} ${states.length === 1 ? "state" : "states"}`;
    if (states.length === 0) {
      canvas.innerHTML = `<p class="pm-empty">No workflow states defined for <strong>${escapeHtml(activeDoctype)}</strong> yet. Click <strong>+ Add State</strong> to start the lifecycle flow.</p>`;
      return;
    }
    canvas.innerHTML = `
      <div class="wf-pipeline">
        ${states
          .map(
            (st, idx) => `
          <button type="button" class="wf-node wf-color-${escapeHtml(st.color || "slate")} ${st.id === selectedId ? "is-selected" : ""}" data-wf-node-id="${escapeHtml(st.id)}">
            <div class="wf-node-badges">
              ${st.is_initial ? '<span class="wf-badge-init">START</span>' : ""}
              ${st.is_terminal ? '<span class="wf-badge-term">END</span>' : ""}
              <span class="wf-badge-ds">${escapeHtml(DOCSTATUS_LABELS[st.target_docstatus] ?? "Draft")}</span>
            </div>
            <strong>${escapeHtml(st.label || st.state)}</strong>
            <code>${escapeHtml(st.state)}</code>
          </button>
          ${idx < states.length - 1 ? '<span class="wf-arrow" aria-hidden="true">→</span>' : ""}
        `,
          )
          .join("")}
      </div>
    `;
  }

  function openEditor(st) {
    selectedId = st.id;
    editor.hidden = false;
    editor.querySelector('[data-wf-input="state"]').value = st.state || "";
    editor.querySelector('[data-wf-input="label"]').value = st.label || "";
    editor.querySelector('[data-wf-input="color"]').value = st.color || "slate";
    editor.querySelector('[data-wf-input="target_docstatus"]').value = String(st.target_docstatus ?? 0);
    editor.querySelector('[data-wf-input="is_initial"]').checked = Boolean(st.is_initial);
    editor.querySelector('[data-wf-input="is_terminal"]').checked = Boolean(st.is_terminal);
    renderCanvas();
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      store = await api("/api/v1/studio/workflows");
      dtSelect.innerHTML = store.doctypes
        .map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`)
        .join("");
      if (!activeDoctype && store.doctypes.length > 0) {
        activeDoctype = store.doctypes.includes("DocType") ? "DocType" : store.doctypes[0];
      }
      dtSelect.value = activeDoctype;
      renderCanvas();
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus("Load failed", "error");
      canvas.innerHTML = `<p class="pm-empty">${escapeHtml(err.message)}</p>`;
    }
  }

  dtSelect?.addEventListener("change", () => {
    activeDoctype = dtSelect.value;
    selectedId = null;
    editor.hidden = true;
    renderCanvas();
  });

  canvas?.addEventListener("click", (event) => {
    const node = event.target.closest("[data-wf-node-id]");
    if (!node) return;
    const st = store.states.find((s) => s.id === node.dataset.wfNodeId);
    if (st) openEditor(st);
  });

  root.querySelector("[data-wf-add]")?.addEventListener("click", async () => {
    if (!activeDoctype) return;
    const existing = currentStates();
    const num = existing.length + 1;
    setStatus("Adding...", "working");
    try {
      const created = await api("/api/v1/studio/workflows", {
        method: "POST",
        body: JSON.stringify({
          action: "create",
          doctype: activeDoctype,
          state: num === 1 ? "draft" : `stage_${num}`,
          label: num === 1 ? "Draft" : `Stage ${num}`,
          color: num === 1 ? "slate" : "indigo",
          target_docstatus: 0,
          is_initial: num === 1,
          is_terminal: false,
        }),
      });
      store.states.push(created);
      openEditor(created);
      setStatus("State added", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  root.querySelector("[data-wf-save]")?.addEventListener("click", async () => {
    if (!selectedId) return;
    const payload = {
      action: "update",
      id: selectedId,
      state: editor.querySelector('[data-wf-input="state"]').value.trim(),
      label: editor.querySelector('[data-wf-input="label"]').value.trim(),
      color: editor.querySelector('[data-wf-input="color"]').value,
      target_docstatus: Number.parseInt(editor.querySelector('[data-wf-input="target_docstatus"]').value, 10) || 0,
      is_initial: editor.querySelector('[data-wf-input="is_initial"]').checked,
      is_terminal: editor.querySelector('[data-wf-input="is_terminal"]').checked,
    };
    setStatus("Saving...", "working");
    try {
      const updated = await api("/api/v1/studio/workflows", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const idx = store.states.findIndex((s) => s.id === selectedId);
      if (idx !== -1) store.states[idx] = updated;
      renderCanvas();
      setStatus("Saved", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  root.querySelector("[data-wf-delete]")?.addEventListener("click", async () => {
    if (!selectedId) return;
    setStatus("Deleting...", "working");
    try {
      await api("/api/v1/studio/workflows", {
        method: "POST",
        body: JSON.stringify({ action: "delete", id: selectedId }),
      });
      store.states = store.states.filter((s) => s.id !== selectedId);
      selectedId = null;
      editor.hidden = true;
      renderCanvas();
      setStatus("Deleted", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  root.querySelector("[data-wf-cancel]")?.addEventListener("click", () => {
    editor.hidden = true;
    selectedId = null;
    renderCanvas();
  });

  load();
})();
