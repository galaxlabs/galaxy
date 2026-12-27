/* Shared Galaxy UI helpers inspired by Frappe 16 public/js/frappe/ui/ (PUB-06, PUB-07, DESK-13).
 * Strict CSP-safe: no inline handlers, no eval, no unsafe HTML injection.
 */
(() => {
  "use strict";

  const THEME_KEY = "gx-theme";
  const VALID_THEMES = new Set(["light", "dark"]);

  function getSavedTheme() {
    try {
      const saved = window.localStorage.getItem(THEME_KEY);
      if (saved && VALID_THEMES.has(saved)) return saved;
    } catch (_err) {
      // Ignore storage errors in private/restricted contexts
    }
    return "light";
  }

  function applyTheme(theme) {
    const next = VALID_THEMES.has(theme) ? theme : "light";
    document.documentElement.setAttribute("data-theme", next);
    try {
      window.localStorage.setItem(THEME_KEY, next);
    } catch (_err) {
      // Ignore storage errors
    }
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      const isDark = next === "dark";
      btn.setAttribute("aria-pressed", String(isDark));
      btn.setAttribute("title", isDark ? "Switch to light theme" : "Switch to dark theme");
      const label = btn.querySelector("[data-theme-label]");
      if (label) label.textContent = isDark ? "☀" : "☾";
    });
    return next;
  }

  function toggleTheme() {
    const current = document.documentElement.getAttribute("data-theme") || getSavedTheme();
    return applyTheme(current === "dark" ? "light" : "dark");
  }

  function ensureToastStack() {
    let stack = document.querySelector(".gx-toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "gx-toast-stack";
      stack.setAttribute("role", "status");
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    return stack;
  }

  function toast(message, kind = "info", duration = 3500) {
    const stack = ensureToastStack();
    const item = document.createElement("div");
    item.className = `gx-toast gx-toast-${kind}`;
    const text = document.createElement("span");
    text.textContent = String(message ?? "");
    const close = document.createElement("button");
    close.type = "button";
    close.className = "gx-toast-close";
    close.setAttribute("aria-label", "Dismiss notification");
    close.textContent = "×";
    close.addEventListener("click", () => item.remove());
    item.append(text, close);
    stack.appendChild(item);
    if (duration > 0) {
      window.setTimeout(() => item.remove(), duration);
    }
    return item;
  }

  function openDialog(options = {}) {
    const {
      title = "Galaxy",
      message = "",
      contentNode = null,
      primaryLabel = "OK",
      cancelLabel = "Cancel",
      showCancel = true,
      onPrimary = null,
    } = options;

    const dialog = document.createElement("dialog");
    dialog.className = "gx-ui-dialog";

    const head = document.createElement("header");
    head.className = "gx-ui-dialog-head";
    const heading = document.createElement("h3");
    heading.textContent = String(title);
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "gx-icon-btn";
    closeBtn.setAttribute("aria-label", "Close dialog");
    closeBtn.textContent = "×";
    closeBtn.addEventListener("click", () => dialog.close("cancel"));
    head.append(heading, closeBtn);

    const body = document.createElement("div");
    body.className = "gx-ui-dialog-body";
    if (message) {
      const p = document.createElement("p");
      p.textContent = String(message);
      body.appendChild(p);
    }
    if (contentNode instanceof Node) {
      body.appendChild(contentNode);
    }

    const foot = document.createElement("footer");
    foot.className = "gx-ui-dialog-foot";
    if (showCancel) {
      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn btn-secondary";
      cancelBtn.textContent = String(cancelLabel);
      cancelBtn.addEventListener("click", () => dialog.close("cancel"));
      foot.appendChild(cancelBtn);
    }
    const primaryBtn = document.createElement("button");
    primaryBtn.type = "button";
    primaryBtn.className = "btn";
    primaryBtn.textContent = String(primaryLabel);
    primaryBtn.addEventListener("click", () => {
      if (typeof onPrimary === "function") onPrimary(dialog);
      dialog.close("ok");
    });
    foot.appendChild(primaryBtn);

    dialog.append(head, body, foot);
    dialog.addEventListener("close", () => {
      window.setTimeout(() => dialog.remove(), 0);
    });
    document.body.appendChild(dialog);
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
    return dialog;
  }

  function confirmDialog(message, options = {}) {
    return new Promise((resolve) => {
      let resolved = false;
      const dlg = openDialog({
        title: options.title || "Confirm",
        message,
        primaryLabel: options.confirmLabel || "Confirm",
        cancelLabel: options.cancelLabel || "Cancel",
        showCancel: true,
        onPrimary: () => {
          resolved = true;
          resolve(true);
        },
      });
      dlg.addEventListener("close", () => {
        if (!resolved) resolve(false);
      });
    });
  }

  function wireHeaderControls() {
    applyTheme(getSavedTheme());

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const next = toggleTheme();
        toast(next === "dark" ? "Dark theme enabled" : "Light theme enabled", "info", 1800);
      });
    });

    const notifToggle = document.querySelector("[data-notif-toggle]");
    const notifPanel = document.querySelector("[data-notif-panel]");
    if (notifToggle && notifPanel) {
      const closeNotif = () => {
        notifPanel.hidden = true;
        notifToggle.setAttribute("aria-expanded", "false");
      };
      notifToggle.addEventListener("click", (event) => {
        event.stopPropagation();
        const willOpen = notifPanel.hidden;
        notifPanel.hidden = !willOpen;
        notifToggle.setAttribute("aria-expanded", String(willOpen));
      });
      document.addEventListener("click", (event) => {
        if (!notifPanel.hidden && !notifPanel.contains(event.target) && event.target !== notifToggle) {
          closeNotif();
        }
      });
      document.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && !notifPanel.hidden) closeNotif();
      });
    }
  }

  // Expose shared namespace without overwriting existing hooks
  window.galaxy = window.galaxy || {};
  window.galaxy.ui = {
    toast,
    dialog: openDialog,
    confirm: confirmDialog,
    getTheme: getSavedTheme,
    applyTheme,
    toggleTheme,
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", wireHeaderControls);
  } else {
    wireHeaderControls();
  }
})();
