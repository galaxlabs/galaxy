(() => {
  "use strict";

  const shell = document.querySelector("[data-galaxy-shell]");
  const toggleBtn = document.querySelector("[data-sidebar-toggle]");
  if (!shell || !toggleBtn) return;

  const KEY = "galaxy.sidebar.collapsed";
  function apply(collapsed) {
    shell.classList.toggle("is-sidebar-collapsed", collapsed);
    toggleBtn.setAttribute("aria-expanded", String(!collapsed));
    toggleBtn.textContent = collapsed ? "»" : "«";
    toggleBtn.title = collapsed ? "Expand sidebar" : "Collapse sidebar";
  }

  try {
    apply(localStorage.getItem(KEY) === "1");
  } catch {
    apply(false);
  }

  toggleBtn.addEventListener("click", () => {
    if (window.matchMedia("(max-width: 900px)").matches) {
      const expanded = shell.classList.toggle("is-sidebar-expanded");
      toggleBtn.setAttribute("aria-expanded", String(expanded));
      toggleBtn.textContent = expanded ? "«" : "»";
      return;
    }
    const next = !shell.classList.contains("is-sidebar-collapsed");
    apply(next);
    try {
      localStorage.setItem(KEY, next ? "1" : "0");
    } catch {}
  });
})();
