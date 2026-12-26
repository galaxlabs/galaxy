(() => {
  "use strict";

  const root = document.querySelector("[data-user-permissions]");
  if (!root) return;
  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-up-status]");

  let store = { users: [], roles: [], user_roles: [], user_permissions: [], doctypes: [] };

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

  function updateStats() {
    const set = (s, v) => { const el = document.querySelector(s); if (el) el.textContent = String(v); };
    set("[data-up-stat-users]", store.users.length);
    set("[data-up-stat-roles]", store.roles.length);
    set("[data-up-stat-perms]", store.user_permissions.length);
  }

  function populateDropdowns() {
    const uSel = root.querySelector("[data-up-p-user]");
    const aSel = root.querySelector("[data-up-p-allow]");
    const fSel = root.querySelector("[data-up-p-for]");
    uSel.innerHTML = store.users.map((u) => `<option value="${esc(u.name)}">${esc(u.name)}</option>`).join("");
    const dtOpts = store.doctypes.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
    aSel.innerHTML = dtOpts;
    fSel.innerHTML = `<option value="">All DocTypes</option>${dtOpts}`;
  }

  function renderUsers() {
    const q = (root.querySelector("[data-up-search-users]")?.value || "").toLowerCase();
    const roleOpts = store.roles.map((r) => `<option value="${esc(r.name)}">${esc(r.name)}</option>`).join("");
    const body = root.querySelector("[data-up-users-body]");
    const rows = store.users.filter((u) => !q || `${u.name} ${u.full_name || ""} ${u.email || ""}`.toLowerCase().includes(q));
    body.innerHTML = rows.length
      ? rows.map((u) => {
          const assigned = store.user_roles.filter((ur) => ur.user_name === u.name).map((ur) => ur.role_name);
          return `
            <tr data-user="${esc(u.name)}">
              <td><strong>${esc(u.name)}</strong></td>
              <td>${esc(u.full_name || "—")}</td>
              <td>${esc(u.email || "—")}</td>
              <td>
                <button type="button" class="pm-act-btn" data-up-toggle-user="${esc(u.name)}" data-enabled="${u.enabled ? "1" : "0"}">
                  ${u.enabled ? "Enabled" : "Disabled"}
                </button>
              </td>
              <td>
                <div class="up-role-chips">
                  ${assigned.length ? assigned.map((r) => `<span class="pm-role-pill">${esc(r)} <button type="button" data-up-unassign-role="${esc(r)}" data-up-user="${esc(u.name)}" title="Remove">×</button></span>`).join("") : '<span class="pm-lvl-pill">All (default)</span>'}
                </div>
              </td>
              <td class="up-add-role-cell">
                <select class="pm-select up-select-sm" data-up-assign-select="${esc(u.name)}">${roleOpts}</select>
                <button type="button" class="pm-act-btn" data-up-assign-btn="${esc(u.name)}">Add</button>
              </td>
            </tr>`;
        }).join("")
      : `<tr><td colspan="6" class="pm-empty">No users found.</td></tr>`;
  }

  function renderRoles() {
    const q = (root.querySelector("[data-up-search-roles]")?.value || "").toLowerCase();
    const body = root.querySelector("[data-up-roles-body]");
    const rows = store.roles.filter((r) => !q || `${r.name} ${r.description || ""}`.toLowerCase().includes(q));
    body.innerHTML = rows.map((r) => `
      <tr>
        <td><span class="pm-role-pill">${esc(r.name)}</span></td>
        <td>${esc(r.description || "—")}</td>
        <td><span class="pm-lvl-pill">${r.is_builtin ? "Built-in" : "Custom"}</span></td>
        <td>${r.desk_access ? "Yes" : "No"}</td>
        <td>${r.is_builtin ? '<span class="pm-lvl-pill">Locked</span>' : `<button type="button" class="pm-act-btn pm-act-del" data-up-del-role="${esc(r.name)}">Delete</button>`}</td>
      </tr>`).join("");
  }

  function renderPerms() {
    const q = (root.querySelector("[data-up-search-perms]")?.value || "").toLowerCase();
    const body = root.querySelector("[data-up-perms-body]");
    const rows = store.user_permissions.filter((p) => !q || `${p.user_name} ${p.allow_doctype} ${p.for_value} ${p.applicable_for || ""}`.toLowerCase().includes(q));
    body.innerHTML = rows.length
      ? rows.map((p) => `
        <tr>
          <td><strong>${esc(p.user_name)}</strong></td>
          <td><span class="pm-role-pill">${esc(p.allow_doctype)}</span></td>
          <td><code>${esc(p.for_value)}</code></td>
          <td>${p.apply_to_all_doctypes || !p.applicable_for ? "All DocTypes" : esc(p.applicable_for)}</td>
          <td>${p.is_default ? "✓" : "—"}</td>
          <td>${p.enabled ? "Active" : "Off"}</td>
          <td><button type="button" class="pm-act-btn pm-act-del" data-up-del-perm="${esc(p.id)}">Delete</button></td>
        </tr>`).join("")
      : `<tr><td colspan="7" class="pm-empty">No user permission rules yet. Click <strong>+ Add User Permission</strong> to scope a user to a Company, Branch, Region, or Client.</td></tr>`;
  }

  function renderAll() {
    updateStats();
    populateDropdowns();
    renderUsers();
    renderRoles();
    renderPerms();
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      store = await api("/api/v1/studio/users");
      renderAll();
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  }

  root.addEventListener("click", async (event) => {
    const tabBtn = event.target.closest("[data-up-tab]");
    if (tabBtn) {
      const target = tabBtn.dataset.upTab;
      root.querySelectorAll("[data-up-tab]").forEach((b) => b.classList.toggle("is-active", b === tabBtn));
      root.querySelectorAll("[data-up-panel]").forEach((p) => { p.hidden = p.dataset.upPanel !== target; });
      return;
    }

    const tog = event.target.closest("[data-up-toggle-form]");
    if (tog) {
      const form = root.querySelector(`[data-up-form="${tog.dataset.upToggleForm}"]`);
      if (form) form.hidden = !form.hidden;
      return;
    }

    try {
      if (event.target.closest("[data-up-create-user]")) {
        setStatus("Creating user...", "working");
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({
            action: "create_user",
            name: root.querySelector("[data-up-u-name]").value.trim(),
            full_name: root.querySelector("[data-up-u-full]").value.trim(),
            email: root.querySelector("[data-up-u-email]").value.trim(),
            password: root.querySelector("[data-up-u-pass]").value,
          }),
        });
        root.querySelector("[data-up-u-name]").value = "";
        root.querySelector("[data-up-u-full]").value = "";
        root.querySelector("[data-up-u-email]").value = "";
        root.querySelector("[data-up-u-pass]").value = "";
        root.querySelector('[data-up-form="user"]').hidden = true;
        await load();
        return;
      }

      const togUser = event.target.closest("[data-up-toggle-user]");
      if (togUser) {
        const nextEnabled = togUser.dataset.enabled !== "1";
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({ action: "toggle_user", name: togUser.dataset.upToggleUser, enabled: nextEnabled }),
        });
        await load();
        return;
      }

      const assignBtn = event.target.closest("[data-up-assign-btn]");
      if (assignBtn) {
        const userName = assignBtn.dataset.upAssignBtn;
        const roleName = root.querySelector(`[data-up-assign-select="${CSS.escape(userName)}"]`)?.value;
        if (!roleName) return;
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({ action: "assign_role", user_name: userName, role_name: roleName }),
        });
        await load();
        return;
      }

      const unBtn = event.target.closest("[data-up-unassign-role]");
      if (unBtn) {
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({ action: "unassign_role", user_name: unBtn.dataset.upUser, role_name: unBtn.dataset.upUnassignRole }),
        });
        await load();
        return;
      }

      if (event.target.closest("[data-up-create-role]")) {
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({
            action: "create_role",
            name: root.querySelector("[data-up-r-name]").value.trim(),
            description: root.querySelector("[data-up-r-desc]").value.trim(),
            desk_access: root.querySelector("[data-up-r-desk]").checked,
          }),
        });
        root.querySelector("[data-up-r-name]").value = "";
        root.querySelector("[data-up-r-desc]").value = "";
        root.querySelector('[data-up-form="role"]').hidden = true;
        await load();
        return;
      }

      const delRole = event.target.closest("[data-up-del-role]");
      if (delRole) {
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({ action: "delete_role", name: delRole.dataset.upDelRole }),
        });
        await load();
        return;
      }

      if (event.target.closest("[data-up-create-perm]")) {
        const appFor = root.querySelector("[data-up-p-for]").value;
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({
            action: "create_user_permission",
            user_name: root.querySelector("[data-up-p-user]").value,
            allow_doctype: root.querySelector("[data-up-p-allow]").value,
            for_value: root.querySelector("[data-up-p-val]").value.trim(),
            applicable_for: appFor || null,
            apply_to_all_doctypes: !appFor,
            is_default: root.querySelector("[data-up-p-default]").checked,
          }),
        });
        root.querySelector("[data-up-p-val]").value = "";
        root.querySelector('[data-up-form="perm"]').hidden = true;
        await load();
        return;
      }

      const delPerm = event.target.closest("[data-up-del-perm]");
      if (delPerm) {
        await api("/api/v1/studio/users", {
          method: "POST",
          body: JSON.stringify({ action: "delete_user_permission", id: delPerm.dataset.upDelPerm }),
        });
        await load();
      }
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  root.querySelector("[data-up-search-users]")?.addEventListener("input", renderUsers);
  root.querySelector("[data-up-search-roles]")?.addEventListener("input", renderRoles);
  root.querySelector("[data-up-search-perms]")?.addEventListener("input", renderPerms);

  load();
})();
