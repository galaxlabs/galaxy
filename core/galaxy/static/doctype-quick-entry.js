(() => {
  "use strict";
  const form = document.querySelector("[data-doctype-quick-entry]");
  if (!form) return;
  const application = form.elements.application;
  const module = form.elements.module;
  const error = form.querySelector("[data-quick-entry-error]");
  const submit = form.querySelector('button[type="submit"]');
  const modeHint = form.querySelector("[data-quick-entry-mode]");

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

  function setOptionVisible(name, visible) {
    const wrap = form.querySelector(`[data-option-wrap="${name}"]`);
    const input = form.elements[name];
    if (wrap) wrap.hidden = !visible;
    if (!visible && input && input.type === "checkbox") {
      input.checked = false;
    }
  }

  function syncTypeOptions() {
    const isChild = form.elements.is_child?.checked;
    const isSingle = form.elements.is_single?.checked;
    const isVirtual = form.elements.is_virtual?.checked;
    const isSubmittable = form.elements.is_submittable?.checked;

    // Mutual exclusions & Frappe-style type-dependent visibility
    setOptionVisible("is_single", !isChild);
    setOptionVisible("is_child", !isSingle);
    setOptionVisible("is_tree", !isChild && !isSingle);
    setOptionVisible("is_submittable", !isChild && !isSingle && !isVirtual);
    setOptionVisible("allow_amend", !isChild && !isSingle && !isVirtual && isSubmittable);
    setOptionVisible("allow_import", !isChild && !isSingle && !isVirtual);
    setOptionVisible("allow_export", !isChild && !isSingle);
    setOptionVisible("quick_entry", !isChild && !isSingle);
    setOptionVisible("track_changes", !isVirtual);

    const titleWrap = form.querySelector("[data-title-field-wrap]");
    if (titleWrap) {
      const hideTitle = Boolean(isChild || isSingle);
      titleWrap.hidden = hideTitle;
      if (hideTitle && form.elements.title_field) {
        form.elements.title_field.value = "";
      }
    }

    if (modeHint) {
      if (isVirtual) {
        modeHint.textContent = "Mode: Virtual DocType (backed by Python provider, no physical table)";
      } else if (isChild) {
        modeHint.textContent = "Mode: Child Table (rows edited inline inside a parent DocType)";
      } else if (isSingle) {
        modeHint.textContent = "Mode: Single DocType (stores one global settings record)";
      } else {
        modeHint.textContent = "Mode: Standard Master Table (list view, forms, permissions & REST API)";
      }
    }
  }

  ["is_child", "is_single", "is_virtual", "is_submittable"].forEach((name) => {
    form.elements[name]?.addEventListener("change", syncTypeOptions);
  });

  application.addEventListener("change", filterModules);
  filterModules();
  syncTypeOptions();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    error.hidden = true;
    submit.disabled = true;
    submit.textContent = "Creating...";
    const checked = (name) => Boolean(form.elements[name]?.checked);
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
      allow_amend: checked("allow_amend"),
      allow_import: checked("allow_import"),
      allow_export: checked("allow_export"),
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
