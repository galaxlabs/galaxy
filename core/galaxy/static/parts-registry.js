(() => {
  "use strict";

  const root = document.querySelector("[data-parts-registry]");
  if (!root) return;
  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-reg-status]");
  const tbody = root.querySelector("[data-reg-tbody]");
  const form = root.querySelector("[data-reg-form]");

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

  function render(parts) {
    document.querySelector("[data-reg-stat-total]").textContent = String(parts.length);
    document.querySelector("[data-reg-stat-cert]").textContent = String(parts.filter((p) => p.status === "certified").length);
    document.querySelector("[data-reg-stat-enabled]").textContent = String(parts.filter((p) => p.enabled).length);

    tbody.innerHTML = parts.length
      ? parts.map((p) => `
        <tr data-part-id="${esc(p.part_id)}">
          <td><code>${esc(p.part_id)}</code></td>
          <td><span class="pm-lvl-pill">${esc(p.kind)}</span></td>
          <td><strong>${esc(p.title)}</strong></td>
          <td><code>${esc(p.version)}</code></td>
          <td>${esc(p.license)}</td>
          <td>${esc(p.test_pass_rate)}%</td>
          <td><span class="pm-role-pill">${esc(p.status)}</span></td>
          <td>
            <button type="button" class="pm-act-btn" data-reg-enable="${p.enabled ? "0" : "1"}">${p.enabled ? "On" : "Off"}</button>
          </td>
          <td class="pm-actions-cell">
            ${p.status !== "certified" && p.status !== "retired" ? '<button type="button" class="pm-act-btn" data-reg-certify>Certify</button>' : ""}
            ${p.status !== "retired" ? '<button type="button" class="pm-act-btn pm-act-del" data-reg-retire>Retire</button>' : '<span class="pm-lvl-pill">Retired</span>'}
          </td>
        </tr>`).join("")
      : `<tr><td colspan="9" class="pm-empty">No parts registered yet. Click <strong>+ Register Part</strong> to add an app, connector, adapter, or skill.</td></tr>`;
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      const data = await api("/api/v1/studio/registry");
      render(data.parts || []);
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  }

  document.querySelector("[data-reg-toggle]")?.addEventListener("click", () => {
    form.hidden = !form.hidden;
  });

  root.addEventListener("click", async (event) => {
    try {
      if (event.target.closest("[data-reg-create]")) {
        await api("/api/v1/studio/registry", {
          method: "POST",
          body: JSON.stringify({
            action: "register",
            part_id: root.querySelector("[data-reg-id]").value.trim(),
            kind: root.querySelector("[data-reg-kind]").value,
            title: root.querySelector("[data-reg-title]").value.trim(),
            version: root.querySelector("[data-reg-ver]").value.trim(),
            license: root.querySelector("[data-reg-lic]").value.trim(),
            test_pass_rate: Number.parseInt(root.querySelector("[data-reg-pass]").value, 10) || 0,
          }),
        });
        root.querySelector("[data-reg-id]").value = "";
        root.querySelector("[data-reg-title]").value = "";
        form.hidden = true;
        await load();
        setStatus("Registered", "saved");
        return;
      }

      const tr = event.target.closest("[data-part-id]");
      if (!tr) return;
      const partId = tr.dataset.partId;

      const en = event.target.closest("[data-reg-enable]");
      if (en) {
        await api("/api/v1/studio/registry", {
          method: "POST",
          body: JSON.stringify({ action: "toggle", part_id: partId, enabled: en.dataset.regEnable === "1" }),
        });
        await load();
        return;
      }
      if (event.target.closest("[data-reg-certify]")) {
        await api("/api/v1/studio/registry", {
          method: "POST",
          body: JSON.stringify({ action: "certify", part_id: partId }),
        });
        await load();
        setStatus("Certified", "saved");
        return;
      }
      if (event.target.closest("[data-reg-retire]")) {
        await api("/api/v1/studio/registry", {
          method: "POST",
          body: JSON.stringify({ action: "retire", part_id: partId }),
        });
        await load();
        setStatus("Retired", "saved");
      }
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  load();
})();
