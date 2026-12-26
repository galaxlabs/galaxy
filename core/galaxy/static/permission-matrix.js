(() => {
  "use strict";

  const root = document.querySelector("[data-permission-matrix]");
  if (!root) return;

  const FLAGS = [
    "read", "write", "create", "delete",
    "submit", "cancel", "amend",
    "export", "import", "share", "print", "if_owner",
  ];

  const BUILTIN_ROLES = [
    "Administrator", "System Manager", "All", "Guest", "Portal User",
  ];

  let data = { doctypes: [], roles: [], rules: [] };
  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-pm-status]");
  const tbody = root.querySelector("[data-pm-tbody]");
  const searchEl = root.querySelector("[data-pm-search]");
  const roleFilterEl = root.querySelector("[data-pm-role-filter]");
  const dtFilterEl = root.querySelector("[data-pm-doctype-filter]");
  const addBar = root.querySelector("[data-pm-add-bar]");
  const newDtEl = root.querySelector("[data-pm-new-doctype]");
  const newRoleEl = root.querySelector("[data-pm-new-role]");
  const newLevelEl = root.querySelector("[data-pm-new-level]");
  const roleListEl = root.querySelector("#pm-role-suggestions");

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

  function populateFilters() {
    const allRoles = Array.from(new Set([...BUILTIN_ROLES, ...data.roles])).sort();
    const curRole = roleFilterEl.value;
    const curDt = dtFilterEl.value;

    roleFilterEl.innerHTML =
      '<option value="">All Roles</option>' +
      allRoles.map((r) => `<option value="${escapeHtml(r)}">${escapeHtml(r)}</option>`).join("");
    roleFilterEl.value = curRole;

    dtFilterEl.innerHTML =
      '<option value="">All DocTypes</option>' +
      data.doctypes.map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`).join("");
    dtFilterEl.value = curDt;

    newDtEl.innerHTML = data.doctypes
      .map((d) => `<option value="${escapeHtml(d)}">${escapeHtml(d)}</option>`)
      .join("");
    roleListEl.innerHTML = allRoles
      .map((r) => `<option value="${escapeHtml(r)}"></option>`)
      .join("");
  }

  function updateStats() {
    const set = (sel, val) => {
      const el = document.querySelector(sel);
      if (el) el.textContent = String(val);
    };
    set("[data-pm-stat-doctypes]", data.doctypes.length);
    set("[data-pm-stat-roles]", new Set(data.rules.map((r) => r.role)).size);
    set("[data-pm-stat-rules]", data.rules.length);
  }

  function render() {
    const q = (searchEl.value || "").trim().toLowerCase();
    const rf = roleFilterEl.value;
    const df = dtFilterEl.value;

    const filtered = data.rules.filter((rule) => {
      if (rf && rule.role !== rf) return false;
      if (df && rule.parent_doctype !== df) return false;
      if (q) {
        const hay = `${rule.parent_doctype} ${rule.role} ${rule.permission_level}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="16" class="pm-empty">No permission rules match your filter. Click <strong>+ Add Rule</strong> to create one.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (rule) => `
      <tr data-pm-row-id="${escapeHtml(rule.id)}">
        <td class="pm-sticky-col"><a class="pm-dt-link" href="/studio/doctypes/${encodeURIComponent(rule.parent_doctype)}">${escapeHtml(rule.parent_doctype)}</a></td>
        <td><span class="pm-role-pill">${escapeHtml(rule.role)}</span></td>
        <td><span class="pm-lvl-pill">${escapeHtml(rule.permission_level || "read")}</span></td>
        ${FLAGS.map(
          (flag) => `
          <td class="pm-check-cell">
            <input type="checkbox" data-pm-flag="${flag}" ${rule[flag] ? "checked" : ""} aria-label="${escapeHtml(rule.parent_doctype)} ${escapeHtml(rule.role)} ${flag}" />
          </td>`,
        ).join("")}
        <td class="pm-actions-cell">
          <button type="button" class="pm-act-btn" data-pm-all-on title="Allow all core">All</button>
          <button type="button" class="pm-act-btn pm-act-del" data-pm-delete title="Delete rule">×</button>
        </td>
      </tr>`,
      )
      .join("");
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      data = await api("/api/v1/studio/permissions");
      populateFilters();
      updateStats();
      render();
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus("Load failed", "error");
      tbody.innerHTML = `<tr><td colspan="16" class="pm-empty">${escapeHtml(err.message)}</td></tr>`;
    }
  }

  tbody.addEventListener("change", async (event) => {
    const cb = event.target.closest("[data-pm-flag]");
    if (!cb) return;
    const tr = cb.closest("[data-pm-row-id]");
    const rule = data.rules.find((r) => r.id === tr.dataset.pmRowId);
    if (!rule) return;
    const flag = cb.dataset.pmFlag;
    const prev = Boolean(rule[flag]);
    rule[flag] = cb.checked;
    setStatus("Saving...", "working");
    try {
      const updated = await api("/api/v1/studio/permissions", {
        method: "POST",
        body: JSON.stringify({
          action: "update",
          id: rule.id,
          flags: { [flag]: cb.checked },
        }),
      });
      Object.assign(rule, updated);
      setStatus("Saved", "saved");
    } catch (err) {
      rule[flag] = prev;
      cb.checked = prev;
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  tbody.addEventListener("click", async (event) => {
    const tr = event.target.closest("[data-pm-row-id]");
    if (!tr) return;
    const rule = data.rules.find((r) => r.id === tr.dataset.pmRowId);
    if (!rule) return;

    if (event.target.closest("[data-pm-all-on]")) {
      const flags = { read: true, write: true, create: true, delete: true, export: true, print: true };
      setStatus("Saving...", "working");
      try {
        const updated = await api("/api/v1/studio/permissions", {
          method: "POST",
          body: JSON.stringify({ action: "update", id: rule.id, flags }),
        });
        Object.assign(rule, updated);
        render();
        setStatus("Saved", "saved");
      } catch (err) {
        setStatus(`Error: ${err.message}`, "error");
      }
      return;
    }

    if (event.target.closest("[data-pm-delete]")) {
      setStatus("Deleting...", "working");
      try {
        await api("/api/v1/studio/permissions", {
          method: "POST",
          body: JSON.stringify({ action: "delete", id: rule.id }),
        });
        data.rules = data.rules.filter((r) => r.id !== rule.id);
        updateStats();
        render();
        setStatus("Deleted", "saved");
      } catch (err) {
        setStatus(`Error: ${err.message}`, "error");
      }
    }
  });

  root.querySelector("[data-pm-open-add]")?.addEventListener("click", () => {
    addBar.hidden = false;
    newRoleEl.focus();
  });
  root.querySelector("[data-pm-cancel-add]")?.addEventListener("click", () => {
    addBar.hidden = true;
  });
  root.querySelector("[data-pm-confirm-add]")?.addEventListener("click", async () => {
    const doctype = newDtEl.value;
    const role = (newRoleEl.value || "").trim();
    const level = newLevelEl.value || "read";
    if (!doctype || !role) {
      setStatus("Select DocType and Role", "error");
      return;
    }
    setStatus("Creating...", "working");
    try {
      const created = await api("/api/v1/studio/permissions", {
        method: "POST",
        body: JSON.stringify({
          action: "create",
          doctype,
          role,
          permission_level: level,
        }),
      });
      data.rules.unshift(created);
      if (!data.roles.includes(role)) data.roles.push(role);
      populateFilters();
      updateStats();
      render();
      newRoleEl.value = "";
      addBar.hidden = true;
      setStatus("Rule added", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  searchEl?.addEventListener("input", render);
  roleFilterEl?.addEventListener("change", render);
  dtFilterEl?.addEventListener("change", render);

  load();
})();
