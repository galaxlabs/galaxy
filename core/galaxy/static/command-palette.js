/** Galaxy Framework Ctrl+K Global Command Palette (Awesomebar) — zero dependencies, CSP-safe. */
(() => {
  "use strict";

  const commands = [
    { label: "Home / Dashboard", group: "Workspace", href: "/" },
    { label: "Records (DocType Catalog)", group: "Workspace", href: "/records" },
    { label: "DocTypes List", group: "Workspace", href: "/records/DocType" },
    { label: "Console", group: "Workspace", href: "/console" },
    { label: "Setup Wizard (Language / Region)", group: "Workspace", href: "/setup" },
    { label: "Apps & Modules", group: "Studio", href: "/studio/apps" },
    { label: "New DocType", group: "Studio", href: "/studio/doctypes/new" },
    { label: "Form Builder", group: "Studio", href: "/studio/doctypes/Module%20Def" },
    { label: "Permissions Matrix", group: "Studio", href: "/studio/permissions" },
    { label: "Users & Roles", group: "Studio", href: "/studio/users" },
    { label: "Workflows", group: "Studio", href: "/studio/workflows" },
    { label: "Print Formats", group: "Studio", href: "/studio/print-formats" },
    { label: "Parts Registry", group: "Studio", href: "/studio/registry" },
    { label: "Ops & Audit", group: "Studio", href: "/studio/ops" },
  ];

  // Dynamically harvest any sidebar links not already listed
  const seen = new Set(commands.map(c => c.href));
  document.querySelectorAll(".gx-sidebar-nav a[href]").forEach(a => {
    const href = a.getAttribute("href");
    const label = (a.querySelector(".gx-text")?.textContent || a.textContent || "").trim();
    if (href && label && !seen.has(href)) {
      seen.add(href);
      commands.push({ label, group: "Navigation", href });
    }
  });

  const modal = document.querySelector("[data-cmd-modal]");
  if (!modal) return;
  const input = modal.querySelector("[data-cmd-input]");
  const list = modal.querySelector("[data-cmd-list]");
  const triggers = [...document.querySelectorAll("[data-cmd-open]")];
  let activeIdx = 0;
  let filtered = [...commands];

  const render = () => {
    const q = (input.value || "").toLowerCase().trim();
    filtered = commands.filter(c => !q || `${c.label} ${c.group} ${c.href}`.toLowerCase().includes(q));
    if (activeIdx >= filtered.length) activeIdx = Math.max(0, filtered.length - 1);
    list.innerHTML = "";
    if (!filtered.length) {
      const empty = document.createElement("div");
      empty.className = "gx-cmd-empty";
      empty.textContent = "No matching pages or commands.";
      list.appendChild(empty);
      return;
    }
    filtered.forEach((cmd, idx) => {
      const item = document.createElement("a");
      item.href = cmd.href;
      item.setAttribute("role", "option");
      item.setAttribute("aria-selected", String(idx === activeIdx));
      item.className = idx === activeIdx ? "gx-cmd-item is-active" : "gx-cmd-item";
      const labelEl = document.createElement("span");
      labelEl.textContent = String(cmd.label ?? "");
      const groupEl = document.createElement("small");
      groupEl.textContent = String(cmd.group ?? "");
      item.append(labelEl, groupEl);
      item.addEventListener("mouseenter", () => {
        activeIdx = idx;
        [...list.children].forEach((el, i) => {
          el.classList.toggle("is-active", i === idx);
          el.setAttribute("aria-selected", String(i === idx));
        });
      });
      list.appendChild(item);
    });
  };

  const open = () => {
    modal.hidden = false;
    input.value = "";
    activeIdx = 0;
    render();
    setTimeout(() => input.focus(), 10);
  };
  const close = () => {
    modal.hidden = true;
  };

  triggers.forEach(btn => btn.addEventListener("click", open));
  modal.addEventListener("click", e => {
    if (e.target === modal || e.target.closest("[data-cmd-close]")) close();
  });
  input.addEventListener("input", () => {
    activeIdx = 0;
    render();
  });
  input.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      activeIdx = Math.min(filtered.length - 1, activeIdx + 1);
      render();
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeIdx = Math.max(0, activeIdx - 1);
      render();
    } else if (e.key === "Enter" && filtered[activeIdx]) {
      e.preventDefault();
      window.location.href = filtered[activeIdx].href;
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
    }
  });

  document.addEventListener("keydown", e => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (modal.hidden) open();
      else close();
    } else if (e.key === "Escape" && !modal.hidden) {
      close();
    }
  });
})();
