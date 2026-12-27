/* CSP-safe Alpine.js component registrations for Galaxy Desk & Studio (UI-02).
 * Uses @alpinejs/csp ONLY — never regular Alpine, never unsafe-eval.
 */
(() => {
  "use strict";

  document.addEventListener("alpine:init", () => {
    if (!window.Alpine || typeof window.Alpine.data !== "function") return;

    window.Alpine.data("gxDisclosure", (initialOpen = false) => ({
      open: Boolean(initialOpen),
      toggle() {
        this.open = !this.open;
      },
      close() {
        this.open = false;
      },
    }));
  });
})();
