(() => {
  "use strict";
  const form = document.querySelector("[data-doctype-quick-entry]");
  if (!form) return;
  const application = form.elements.application;
  const module = form.elements.module;
  const error = form.querySelector("[data-quick-entry-error]");
  const submit = form.querySelector('button[type="submit"]');

  function filterModules() {
    const options = Array.from(module.options);
    options.forEach((option) => {
      option.hidden = option.dataset.application !== application.value;
    });
    if (module.selectedOptions[0]?.hidden) {
      const first = options.find((option) => !option.hidden);
      if (first) module.value = first.value;
    }
  }

  application.addEventListener("change", filterModules);
  filterModules();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.hidden = true;
    submit.disabled = true;
    submit.textContent = "Creating...";
    const checked = (name) => form.elements[name].checked;
    const isChild = checked("is_child");
    const isSingle = checked("is_single");
    const isVirtual = checked("is_virtual");
    const titleField = (form.elements.title_field?.value || "").trim() || null;
    const initialFields = titleField
      ? [{
          fieldname: titleField,
          label: titleField.replaceAll("_", " ").replace(/\b\w/g, (c) => c.toUpperCase()),
          fieldtype: "Data",
          required: true,
          in_list_view: true,
        }]
      : [];
    const definition = {
      name: form.elements.name.value.trim(),
      label: form.elements.name.value.trim(),
      application: application.value,
      module: module.value,
      title_field: titleField,
      kind: isVirtual ? "virtual" : (isChild ? "child" : "master"),
      storage_mode: isVirtual ? "virtual" : (isSingle ? "single" : "table"),
      is_child: isChild,
      is_single: isSingle,
      is_tree: checked("is_tree"),
      is_submittable: checked("is_submittable"),
      track_changes: checked("track_changes"),
      quick_entry: checked("quick_entry"),
      fields: initialFields,
      permissions: [
        { role: "System Manager", permission_level: "admin", read: true, write: true, create: true, delete: true },
      ],
    };
    try {
      const response = await fetch("/api/v1/studio/doctypes/drafts", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": form.dataset.csrfToken,
        },
        body: JSON.stringify({definition}),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "DocType creation failed");
      window.location.assign(`/studio/doctypes/drafts/${encodeURIComponent(result.data.id)}`);
    } catch (cause) {
      error.textContent = cause.message;
      error.hidden = false;
      submit.disabled = false;
      submit.textContent = "Create and add fields";
    }
  });
})();
