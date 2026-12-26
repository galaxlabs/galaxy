(() => {
  "use strict";
  const wrap = document.querySelector("[data-apps-console]");
  if (!wrap) return;
  const csrf = wrap.dataset.csrfToken;
  const statusEl = document.querySelector("[data-apps-status]");
  const appSelect = wrap.querySelector("[data-app-select]");
  const tbody = document.querySelector("[data-modules-tbody]");

  function setStatus(msg, isErr = false) {
    if (!statusEl) return;
    statusEl.hidden = false;
    statusEl.textContent = msg;
    statusEl.style.color = isErr ? "#b91c1c" : "#166534";
  }

  async function refresh() {
    const res = await fetch("/api/v1/studio/apps");
    const json = await res.json();
    if (!res.ok) return;
    const { applications = [], modules = [] } = json.data;
    if (appSelect) {
      appSelect.innerHTML = "";
      applications.forEach((a) => {
        const opt = document.createElement("option");
        opt.value = a.name;
        opt.textContent = a.label || a.name;
        appSelect.appendChild(opt);
      });
    }
    if (tbody) {
      tbody.innerHTML = "";
      modules.forEach((m) => {
        const tr = document.createElement("tr");
        const td1 = document.createElement("td");
        const st = document.createElement("strong");
        st.textContent = m.label || m.module_name;
        td1.appendChild(st);
        const td2 = document.createElement("td");
        const pill = document.createElement("span");
        pill.className = "pm-role-pill";
        pill.textContent = m.application;
        td2.appendChild(pill);
        const td3 = document.createElement("td");
        const tp = document.createElement("span");
        tp.className = "pm-lvl-pill";
        tp.textContent = m.is_core ? "Core" : "Site";
        td3.appendChild(tp);
        tr.append(td1, td2, td3);
        tbody.appendChild(tr);
      });
    }
  }

  async function post(body) {
    const res = await fetch("/api/v1/studio/apps", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify(body),
    });
    const json = await res.json();
    if (!res.ok) throw new Error(json.error?.message || "Request failed");
    return json.data;
  }

  wrap.querySelector("[data-create-app]")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    try {
      const data = await post({
        action: "create_app",
        label: f.elements.label.value.trim(),
        version: f.elements.version.value.trim(),
        publisher: f.elements.publisher.value.trim(),
        description: f.elements.description.value.trim(),
      });
      f.reset();
      f.elements.version.value = "0.1.0";
      setStatus(`Created app "${data.name}" and default module "${data.default_module}".`);
      await refresh();
    } catch (err) {
      setStatus(err.message, true);
    }
  });

  wrap.querySelector("[data-create-module]")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.currentTarget;
    try {
      const data = await post({
        action: "create_module",
        application: f.elements.application.value,
        module_name: f.elements.module_name.value.trim(),
        description: f.elements.description.value.trim(),
      });
      f.elements.module_name.value = "";
      f.elements.description.value = "";
      setStatus(`Created module "${data.name}" in "${data.application}".`);
      await refresh();
    } catch (err) {
      setStatus(err.message, true);
    }
  });
})();
