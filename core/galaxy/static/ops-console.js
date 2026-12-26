(() => {
  "use strict";

  const root = document.querySelector("[data-ops-console]");
  if (!root) return;
  const csrf = root.dataset.csrfToken || "";
  const statusEl = document.querySelector("[data-ops-status]");
  const chainEl = root.querySelector("[data-ops-chain-result]");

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

  function shortHash(h) {
    const s = String(h || "");
    return s.length > 14 ? `${s.slice(0, 12)}…` : s;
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

  function render(d) {
    document.querySelector("[data-ops-stat-sessions]").textContent = String(d.sessions.length);
    document.querySelector("[data-ops-stat-audit]").textContent = String(d.audit.length);
    document.querySelector("[data-ops-stat-events]").textContent = String(d.events.length);
    document.querySelector("[data-ops-stat-jobs]").textContent = String(d.jobs.length);

    root.querySelector("[data-ops-sessions-body]").innerHTML = d.sessions.length
      ? d.sessions.map((s) => `
        <tr>
          <td><strong>${esc(s.user_name)}</strong></td>
          <td><code>${esc(s.ip_address || "—")}</code></td>
          <td>${esc(s.last_seen_at || "—")}</td>
          <td>${esc(s.expires_at || "—")}</td>
          <td><button type="button" class="pm-act-btn pm-act-del" data-ops-revoke="${esc(s.id)}">Revoke</button></td>
        </tr>`).join("")
      : `<tr><td colspan="5" class="pm-empty">No active persistent sessions recorded yet.</td></tr>`;

    root.querySelector("[data-ops-audit-body]").innerHTML = d.audit.length
      ? d.audit.map((a) => `
        <tr>
          <td>${esc(a.id)}</td>
          <td><strong>${esc(a.actor)}</strong></td>
          <td><span class="pm-role-pill">${esc(a.action)}</span></td>
          <td>${esc(a.doctype || "—")}</td>
          <td><code title="${esc(a.entry_hash)}">${esc(shortHash(a.entry_hash))}</code></td>
          <td><code title="${esc(a.previous_hash)}">${esc(shortHash(a.previous_hash))}</code></td>
          <td>${esc(a.created_at || "—")}</td>
        </tr>`).join("")
      : `<tr><td colspan="7" class="pm-empty">No audit chain entries yet.</td></tr>`;

    root.querySelector("[data-ops-events-body]").innerHTML = d.events.length
      ? d.events.map((e) => `
        <tr>
          <td><strong>${esc(e.event_type)}</strong></td>
          <td>${esc(e.aggregate_doctype || "—")} ${esc(e.aggregate_id || "")}</td>
          <td>${esc(e.actor)}</td>
          <td><span class="pm-lvl-pill">${esc(e.status)}</span></td>
          <td>${esc(e.attempts)}</td>
          <td>${esc(e.created_at || "—")}</td>
        </tr>`).join("")
      : `<tr><td colspan="6" class="pm-empty">No outbox events queued yet.</td></tr>`;

    root.querySelector("[data-ops-jobs-body]").innerHTML = d.jobs.length
      ? d.jobs.map((j) => `
        <tr>
          <td><strong>${esc(j.job_type)}</strong></td>
          <td><code>${esc(j.idempotency_key || "—")}</code></td>
          <td>${esc(j.actor)}</td>
          <td><span class="pm-lvl-pill">${esc(j.status)}</span></td>
          <td>${esc(j.attempts)}/${esc(j.max_attempts)}</td>
          <td>${esc(j.created_at || "—")}</td>
        </tr>`).join("")
      : `<tr><td colspan="6" class="pm-empty">No background jobs queued yet.</td></tr>`;
  }

  async function load() {
    setStatus("Loading...", "working");
    try {
      const data = await api("/api/v1/studio/ops");
      render(data);
      setStatus("Synced", "saved");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  }

  root.addEventListener("click", async (event) => {
    const tabBtn = event.target.closest("[data-ops-tab]");
    if (tabBtn) {
      const target = tabBtn.dataset.opsTab;
      root.querySelectorAll("[data-ops-tab]").forEach((b) => b.classList.toggle("is-active", b === tabBtn));
      root.querySelectorAll("[data-ops-panel]").forEach((p) => { p.hidden = p.dataset.opsPanel !== target; });
      return;
    }

    const rev = event.target.closest("[data-ops-revoke]");
    if (rev) {
      try {
        await api("/api/v1/studio/ops", {
          method: "POST",
          body: JSON.stringify({ action: "revoke_session", id: rev.dataset.opsRevoke }),
        });
        await load();
      } catch (err) {
        setStatus(`Error: ${err.message}`, "error");
      }
      return;
    }

    if (event.target.closest("[data-ops-reload]")) {
      await load();
    }
  });

  document.querySelector("[data-ops-verify]")?.addEventListener("click", async () => {
    setStatus("Verifying chain...", "working");
    try {
      const res = await api("/api/v1/studio/ops", {
        method: "POST",
        body: JSON.stringify({ action: "verify_chain" }),
      });
      if (chainEl) {
        chainEl.textContent = res.ok
          ? `Chain VALID (${res.checked} entries verified)`
          : `CHAIN BROKEN at #${res.broken_id} (${res.reason})`;
      }
      setStatus(res.ok ? "Chain Valid" : "Chain Broken!", res.ok ? "saved" : "error");
    } catch (err) {
      setStatus(`Error: ${err.message}`, "error");
    }
  });

  load();
})();
