(() => {
  "use strict";

  const shell = document.querySelector("[data-galaxy-shell]");
  const toggleBtn = document.querySelector("[data-sidebar-toggle]");

  // Highlight active sidebar link based on current pathname
  const path = window.location.pathname;
  const links = Array.from(document.querySelectorAll(".gx-sidebar-nav a[data-nav-link]"));
  let best = null;
  let bestLen = -1;
  for (const link of links) {
    const key = link.getAttribute("data-nav-link") || "";
    if (!key) continue;
    const match = key === "/" ? path === "/" : path === key || path.startsWith(key);
    if (match && key.length > bestLen) {
      best = link;
      bestLen = key.length;
    }
  }
  if (best) {
    best.classList.add("is-active");
    best.setAttribute("aria-current", "page");
  }

  if (!shell || !toggleBtn) return;

  const KEY = "galaxy.sidebar.collapsed";
  function apply(collapsed) {
    shell.classList.toggle("is-sidebar-collapsed", collapsed);
    toggleBtn.setAttribute("aria-expanded", String(!collapsed));
    toggleBtn.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  }

  try {
    apply(localStorage.getItem(KEY) === "1");
  } catch {
    apply(false);
  }

  toggleBtn.addEventListener("click", () => {
    const next = !shell.classList.contains("is-sidebar-collapsed");
    apply(next);
    try {
      localStorage.setItem(KEY, next ? "1" : "0");
    } catch {}
  });
})();
