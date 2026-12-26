(() => {
  "use strict";
  const catalog = document.querySelector("[data-draft-catalog]");
  if (!catalog) return;
  catalog.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-delete-draft]");
    if (!button) return;
    if (!window.confirm(`Delete the unactivated draft for ${button.dataset.draftName}?`)) return;
    button.disabled = true;
    try {
      const response = await fetch(
        `/api/v1/studio/doctypes/drafts/${encodeURIComponent(button.dataset.deleteDraft)}`,
        {method: "DELETE", headers: {"X-CSRF-Token": catalog.dataset.csrfToken}},
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Draft deletion failed");
      button.closest("[data-draft-row]")?.remove();
      if (!catalog.querySelector("[data-draft-row]")) catalog.remove();
    } catch (cause) {
      button.disabled = false;
      window.alert(cause.message);
    }
  });
})();
