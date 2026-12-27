(() => {
  "use strict";

  const builder = document.querySelector("[data-doctype-builder]");
  if (!builder) return;
  const initial = JSON.parse(document.getElementById("galaxy-builder-definition").textContent);
  const resultNode = builder.querySelector("[data-builder-result]");
  const resultWrap = builder.querySelector("[data-builder-result-wrap]");
  const resultTitle = builder.querySelector("[data-builder-result-title]");
  const stateNode = builder.querySelector("[data-builder-state]");
  let draftId = builder.dataset.draftId || null;
  let previewPlanHash = null;

  function setState(state, label) {
    if (!stateNode) return;
    stateNode.dataset.state = state;
    stateNode.querySelector("strong").textContent = label;
  }

  function markDirty() {
    draftId = null;
    previewPlanHash = null;
    const activate = builder.querySelector("[data-activate-draft]");
    if (activate) activate.disabled = true;
    setState("dirty", "Unsaved changes");
    syncFieldCounters();
  }

  function rawValue(control) {
    if (control.type === "checkbox") return control.checked;
    if (control.multiple) return Array.from(control.selectedOptions, (option) => option.value);
    return control.value;
  }

  function value(control) {
    const raw = rawValue(control);
    const type = control.dataset.fieldType;
    if (raw === "") return null;
    if (["Int", "BigInt", "Rating", "Duration"].includes(type)) return Number.parseInt(raw, 10);
    if (["Float", "Decimal", "Currency", "Percent"].includes(type)) return Number.parseFloat(raw);
    if (type === "JSON") return raw === "" ? null : JSON.parse(raw);
    return raw;
  }

  function payload() {
    const definition = structuredClone(initial);
    builder.querySelectorAll("[data-builder-property] [data-field]").forEach((control) => {
      if (!control.closest("[data-child-grid]")) {
        definition[control.dataset.field] = value(control);
      }
    });
    builder.querySelectorAll("[data-child-grid]").forEach((grid) => {
      definition[grid.dataset.childGrid] = Array.from(
        grid.querySelectorAll("[data-grid-body] > [data-child-row]"),
        (row) => {
          const item = {};
          row.querySelectorAll("[data-field]").forEach((control) => {
            item[control.dataset.field] = value(control);
          });
          row.querySelectorAll("[data-child-system]").forEach((control) => {
            item[control.dataset.childSystem] = control.value;
          });
          return item;
        },
      );
    });
    return definition;
  }

  function syncFieldCounters() {
    const count = builder.querySelectorAll('[data-child-grid="fields"] [data-grid-body] > [data-child-row]').length;
    const metric = document.querySelector("[data-metric-fields]");
    if (metric) metric.textContent = String(count);
    const tabBadge = builder.querySelector("#builder-tab-fields small");
    if (tabBadge) tabBadge.textContent = String(count);
    const pill = builder.querySelector("[data-vfb-field-count]");
    if (pill) pill.textContent = `${count} field${count === 1 ? "" : "s"}`;
  }

  function showResult(value, title = "Studio result", isError = false) {
    resultNode.textContent = JSON.stringify(value, null, 2);
    if (resultTitle) resultTitle.textContent = title;
    if (resultWrap) {
      resultWrap.dataset.status = isError ? "error" : "ok";
      const icon = resultWrap.querySelector(".result-status-icon");
      if (icon) icon.textContent = isError ? "!" : "✓";
      resultWrap.hidden = false;
    }
    resultWrap?.scrollIntoView({block: "nearest"});
  }

  async function request(path, body) {
    const response = await fetch(path, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": builder.dataset.csrfToken,
      },
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error?.message || "Studio request failed");
    return result.data;
  }

  async function saveDraft() {
    setState("working", "Saving draft...");
    const definition = payload();
    const isNew = builder.dataset.newDefinition === "true";
    const data = await request(
      isNew
        ? "/api/v1/studio/doctypes/drafts"
        : `/api/v1/studio/doctypes/${encodeURIComponent(builder.dataset.definition)}/drafts`,
      isNew
        ? {definition}
        : {definition, expected_metadata_hash: builder.dataset.baseHash},
    );
    if (isNew) {
      builder.dataset.definition = data.doctype;
      builder.dataset.draftId = data.id;
      const name = builder.querySelector('[data-builder-property="name"] [data-field="name"]');
      if (name) name.disabled = true;
    }
    draftId = data.id;
    if (window.location.pathname.startsWith("/studio/doctypes/drafts/")) {
      window.history.replaceState({}, "", `/studio/doctypes/drafts/${encodeURIComponent(data.id)}`);
    } else if (isNew) {
      window.history.replaceState({}, "", `/studio/doctypes/drafts/${encodeURIComponent(data.id)}`);
    }
    setState("saved", "Draft saved");
    showResult({draft: data}, "Draft saved");
    return data;
  }

  builder.querySelector("[data-save-draft]")?.addEventListener("click", async () => {
    try {
      await saveDraft();
    } catch (error) {
      setState("error", "Save failed");
      showResult({error: error.message}, "Draft failed", true);
    }
  });

  builder.querySelector("[data-preview-draft]")?.addEventListener("click", async () => {
    try {
      if (!draftId) await saveDraft();
      setState("working", "Building preview...");
      const data = await request(
        `/api/v1/studio/doctypes/${encodeURIComponent(builder.dataset.definition)}/preview`,
        {draft_id: draftId},
      );
      previewPlanHash = data.migration.plan_hash;
      const activate = builder.querySelector("[data-activate-draft]");
      if (activate) activate.disabled = !data.migration.can_activate;
      setState("previewed", "Preview ready");
      showResult(data, "Migration preview ready");
    } catch (error) {
      setState("error", "Preview failed");
      showResult({error: error.message}, "Preview failed", true);
    }
  });

  builder.querySelector("[data-activate-draft]")?.addEventListener("click", async () => {
    try {
      if (!draftId || !previewPlanHash) throw new Error("Save and preview the current draft first");
      setState("working", "Activating...");
      const data = await request(
        `/api/v1/studio/doctypes/${encodeURIComponent(builder.dataset.definition)}/activate`,
        {draft_id: draftId, plan_hash: previewPlanHash},
      );
      setState("saved", "Activated");
      showResult(data, "DocType activated");
      if (data.activation?.definition_url) window.location.assign(data.activation.definition_url);
    } catch (error) {
      setState("error", "Activation failed");
      showResult({error: error.message}, "Activation failed", true);
    }
  });

  builder.querySelector("[data-delete-doctype]")?.addEventListener("click", async () => {
    const dt = builder.dataset.definition;
    const typed = window.prompt(`To permanently delete "${dt}" and drop its table, type the exact DocType name:`);
    if (typed === null) return;
    try {
      setState("working", "Deleting...");
      const response = await fetch(`/api/v1/studio/doctypes/${encodeURIComponent(dt)}`, {
        method: "DELETE",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": builder.dataset.csrfToken,
        },
        body: JSON.stringify({confirm_name: typed}),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "Delete failed");
      window.location.assign("/records/DocType");
    } catch (error) {
      setState("error", "Delete failed");
      showResult({error: error.message}, "Delete blocked", true);
    }
  });

  function reindex(grid) {
    grid.querySelectorAll("[data-grid-body] > [data-child-row]").forEach((row, index) => {
      row.querySelectorAll("[name]").forEach((control) => {
        control.name = control.name.replace(/\[(?:__INDEX__|\d+)\]/, `[${index}]`);
      });
      const order = row.querySelector(".field-line td:first-child, [data-order]");
      if (order && row.matches(".field-line")) order.textContent = String(index + 1);
    });
  }

  function refreshRowSummary(row) {
    if (!row) return;
    const cells = row.querySelectorAll("td");
    const get = (fieldname) => {
      const control = row.querySelector(`[data-field="${CSS.escape(fieldname)}"]`);
      if (!control) return "";
      if (control.type === "checkbox") return control.checked ? "✓" : "";
      return control.value || "";
    };
    const fieldnameCell = cells[1];
    const labelCell = cells[2];
    const typeCell = cells[3]?.querySelector("span");
    const optionsCell = cells[4];
    if (fieldnameCell) {
      const code = fieldnameCell.querySelector("code");
      if (code) code.textContent = get("fieldname");
    }
    if (labelCell) labelCell.textContent = get("label");
    if (typeCell) typeCell.textContent = get("fieldtype");
    if (optionsCell) {
      optionsCell.textContent = get("options") || get("relation_target") || get("child_doctype") || get("dynamic_link_source") || "";
      optionsCell.title = optionsCell.textContent;
    }
    const reqdCell = cells[5];
    const listCell = cells[6];
    if (reqdCell) reqdCell.innerHTML = get("required") ? '<span class="inline-flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700" title="Required">✓</span>' : "";
    if (listCell) listCell.innerHTML = get("in_list_view") ? '<span class="inline-flex h-5 w-5 items-center justify-center rounded-full bg-cyan-100 text-cyan-700" title="In list view">✓</span>' : "";
  }

  const FIELD_GUIDANCE = {
    "Select": "Enter one option per line in Options. The first matching default is used on new records.",
    "Multi Select": "Enter allowed values one per line in Options. Values are stored as a scalar selection set.",
    "Link": "Set Options or Relation Target to an already activated DocType.",
    "Dynamic Link": "Set Dynamic Link Source to a field containing the target DocType name.",
    "Table": "Set Child DocType to an activated child definition. The relationship creates no parent column.",
    "Table MultiSelect": "Set Child DocType to a child definition with exactly one Link field.",
    "JSON": "Default and Presentation Options must contain valid JSON.",
  };

  const TABULAR_RESERVED = new Set([
    "id", "owner", "created_at", "created_by", "modified_at",
    "modified_by", "revision", "lifecycle_state", "docstatus", "is_archived",
  ]);

  function updateFieldGuidance(panel) {
    if (!panel) return;
    const type = panel.querySelector('[data-field="fieldtype"]')?.value || "Data";
    const fn = (panel.querySelector('[data-field="fieldname"]')?.value || "").trim().toLowerCase();
    const guidance = panel.querySelector("[data-field-type-guidance]");
    if (guidance) {
      guidance.replaceChildren();
      const titleEl = document.createElement("strong");
      const bodyEl = document.createElement("span");
      if (TABULAR_RESERVED.has(fn)) {
        titleEl.textContent = "⚠ Reserved fieldname";
        bodyEl.textContent = `"${fn}" collides with a kernel system field — choose a different fieldname.`;
      } else if (fn === "name" && type !== "Data") {
        titleEl.textContent = "⚠ Invalid type for 'name'";
        bodyEl.textContent = "Business identity field 'name' must have fieldtype 'Data' and cannot be sensitive.";
      } else {
        titleEl.textContent = type;
        bodyEl.textContent =
          FIELD_GUIDANCE[type] ||
          "Configure storage, validation, list, and presentation properties below.";
      }
      guidance.append(titleEl, bodyEl);
    }
  }

  builder.querySelectorAll("[data-child-grid]").forEach((grid) => {
    grid.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      const body = grid.querySelector("[data-grid-body]");
      const row = button.closest("[data-child-row]");
      if (button.matches("[data-expand-row]")) {
        if (!row) return;
        const expanded = row.classList.toggle("is-row-expanded");
        button.textContent = expanded ? "✓ Done" : "✎ Edit";
        return;
      }
      if (button.matches("[data-open-field-detail]")) {
        grid.querySelectorAll("[data-field-detail]").forEach((panel) => panel.classList.add("hidden"));
        const panel = row?.querySelector("[data-field-detail]");
        if (panel) {
          panel.classList.toggle("hidden");
          updateFieldGuidance(panel);
        }
        return;
      }
      if (button.matches("[data-close-field-detail]")) {
        const panel = row?.querySelector("[data-field-detail]");
        if (panel) panel.classList.add("hidden");
        return;
      }
      if (button.matches("[data-add-row]")) {
        const template = grid.querySelector("template");
        if (template) {
          body.append(template.content.cloneNode(true));
          const last = body.lastElementChild;
          const panel = last?.querySelector("[data-field-detail]");
          if (panel) panel.classList.remove("hidden");
          updateFieldGuidance(panel);
          const firstInput = last?.querySelector("[data-field]");
          firstInput?.focus();
        }
      }
      else if (button.matches("[data-remove-row]")) row.remove();
      else if (button.matches("[data-move-up]") && row.previousElementSibling) body.insertBefore(row, row.previousElementSibling);
      else if (button.matches("[data-move-down]") && row.nextElementSibling) body.insertBefore(row.nextElementSibling, row);
      else return;
      markDirty();
      reindex(grid);
      grid.querySelectorAll("[data-child-row]").forEach(refreshRowSummary);
    });
    grid.addEventListener("input", (event) => {
      const control = event.target.closest("[data-field]");
      if (control) {
        markDirty();
        if (control.dataset.field === "fieldtype" || control.dataset.field === "fieldname") {
          updateFieldGuidance(control.closest("[data-field-detail]"));
        }
        refreshRowSummary(control.closest("[data-child-row]"));
      }
    });
    grid.querySelectorAll("[data-child-row]").forEach(refreshRowSummary);
  });

  function activate(tab) {
    const tabs = Array.from(builder.querySelectorAll('[role="tab"]:not([hidden])'));
    tabs.forEach((item) => {
      const active = item === tab;
      item.setAttribute("aria-selected", String(active));
      item.tabIndex = active ? 0 : -1;
      document.getElementById(item.getAttribute("aria-controls")).hidden = !active;
    });
    tab.focus();
  }

  builder.querySelectorAll('[role="tab"]').forEach((tab) => {
    tab.addEventListener("click", () => activate(tab));
    tab.addEventListener("keydown", (event) => {
      const tabs = Array.from(builder.querySelectorAll('[role="tab"]:not([hidden])'));
      let index = tabs.indexOf(tab);
      if (event.key === "ArrowRight") index = (index + 1) % tabs.length;
      else if (event.key === "ArrowLeft") index = (index - 1 + tabs.length) % tabs.length;
      else if (event.key === "Home") index = 0;
      else if (event.key === "End") index = tabs.length - 1;
      else return;
      event.preventDefault();
      activate(tabs[index]);
    });
  });

  builder.querySelectorAll("[data-builder-property] [data-field]").forEach((control) => {
    control.addEventListener("input", markDirty);
    control.addEventListener("change", markDirty);
  });

  // Parity with New DocType quick entry: dynamically show/hide type-dependent properties
  const typeModeHint = builder.querySelector("[data-builder-type-mode]");
  const formTypeChips = builder.querySelector("[data-form-type-chips]");
  function builderPropWrap(name) {
    return builder.querySelector(`[data-builder-property="${CSS.escape(name)}"]`);
  }
  function builderPropControl(name) {
    return builder.querySelector(`[data-builder-property="${CSS.escape(name)}"] [data-field="${CSS.escape(name)}"]`);
  }
  function setPropVisible(name, visible) {
    const wrap = builderPropWrap(name);
    const control = builderPropControl(name);
    if (wrap) wrap.hidden = !visible;
    if (!visible && control && control.type === "checkbox") {
      control.checked = false;
    }
  }
  function syncTypeOptions(event) {
    const virtualCb = builderPropControl("is_virtual");
    const storageSelect = builderPropControl("storage_mode");
    const singleCb = builderPropControl("is_single");

    // Bidirectional sync between is_virtual checkbox and storage_mode select
    if (event?.target === virtualCb && storageSelect) {
      if (virtualCb.checked) storageSelect.value = "virtual";
      else if (storageSelect.value === "virtual") storageSelect.value = singleCb?.checked ? "single" : "table";
    } else if (event?.target === storageSelect && virtualCb) {
      virtualCb.checked = storageSelect.value === "virtual";
      if (storageSelect.value === "single" && singleCb) singleCb.checked = true;
    } else if (event?.target === singleCb && storageSelect && !virtualCb?.checked) {
      if (singleCb.checked) storageSelect.value = "single";
      else if (storageSelect.value === "single") storageSelect.value = "table";
    }

    const isChild = Boolean(builderPropControl("is_child")?.checked);
    const isSingle = Boolean(singleCb?.checked);
    const isSubmittable = Boolean(builderPropControl("is_submittable")?.checked);
    const storageMode = String(storageSelect?.value || initial.storage_mode || "table");
    const kind = String(builderPropControl("kind")?.value || initial.kind || "master");
    const isVirtual = Boolean(virtualCb?.checked) || storageMode === "virtual" || kind === "virtual";

    setPropVisible("is_single", !isChild);
    setPropVisible("is_child", !isSingle);
    setPropVisible("is_tree", !isChild && !isSingle);
    setPropVisible("is_submittable", !isChild && !isSingle && !isVirtual);
    setPropVisible("allow_amend", !isChild && !isSingle && !isVirtual && isSubmittable);
    setPropVisible("allow_import", !isChild && !isSingle && !isVirtual);
    setPropVisible("allow_export", !isChild && !isSingle);
    setPropVisible("user_cannot_create", !isChild && !isSingle);
    setPropVisible("allow_copy", !isChild && !isSingle);
    setPropVisible("allow_rename", !isChild && !isSingle && !isVirtual);
    setPropVisible("quick_entry", !isChild && !isSingle);
    setPropVisible("track_changes", !isVirtual);
    setPropVisible("title_field", !isChild && !isSingle);

    const badges = [];
    if (isVirtual) badges.push("Virtual DocType (Python provider, no physical table)");
    else if (isChild) badges.push("Child Table (rows edited inline inside a parent DocType)");
    else if (isSingle) badges.push("Single DocType (one global settings record)");
    else badges.push("Standard Master Table");
    if (isSubmittable && !isChild && !isSingle && !isVirtual) badges.push("Submittable");
    if (builderPropControl("is_tree")?.checked && !isChild && !isSingle) badges.push("Tree");
    if (typeModeHint) {
      typeModeHint.textContent = `Mode: ${badges.join(" · ")}`;
    }

    if (formTypeChips) {
      formTypeChips.replaceChildren();
      const addChip = (label, cls = "") => {
        const span = document.createElement("span");
        span.className = `studio-meta-pill${cls ? ` ${cls}` : ""}`;
        span.textContent = label;
        formTypeChips.append(span);
      };
      addChip(
        isVirtual ? "Virtual" : (isChild ? "Child Table" : (isSingle ? "Single" : "Standard Master")),
        "is-ok",
      );
      if (isSubmittable && !isChild && !isSingle && !isVirtual) addChip("Submittable");
      if (builderPropControl("is_tree")?.checked && !isChild && !isSingle) addChip("Tree");
      if (builderPropControl("allow_import")?.checked && !isChild && !isSingle && !isVirtual) addChip("Allow Import");
      if (builderPropControl("allow_export")?.checked && !isChild && !isSingle) addChip("Allow Export");
      if (builderPropControl("user_cannot_create")?.checked && !isChild && !isSingle) addChip("User Cannot Create", "is-warn");
      if (builderPropControl("allow_rename")?.checked && !isChild && !isSingle && !isVirtual) addChip("Allow Rename");
    }
  }
  [
    "is_child", "is_single", "is_virtual", "is_tree", "is_submittable",
    "allow_import", "allow_export", "user_cannot_create", "allow_rename",
    "storage_mode", "kind",
  ].forEach((name) => {
    builderPropControl(name)?.addEventListener("change", syncTypeOptions);
  });
  builder.querySelector("[data-jump-type-settings]")?.addEventListener("click", () => {
    const tab = document.getElementById("builder-tab-settings");
    if (tab) activate(tab);
    document.getElementById("builder-section-type_behavior")?.scrollIntoView({block: "start"});
  });
  syncTypeOptions();

  builder.querySelectorAll("[data-builder-tab-link]").forEach((link) => {
    link.addEventListener("click", (event) => {
      const tab = document.getElementById(`builder-tab-${link.dataset.builderTabLink}`);
      if (!tab) return;
      event.preventDefault();
      activate(tab);
      builder.querySelector(".studio-canvas")?.scrollIntoView({block: "start"});
    });
  });

  builder.querySelector("[data-close-builder-result]")?.addEventListener("click", () => {
    if (resultWrap) resultWrap.hidden = true;
  });

  // Expose minimal bidirectional sync hook for Visual Form Builder
  const fieldsGrid = builder.querySelector('[data-child-grid="fields"]');
  window.GalaxyBuilder = {
    markDirty,
    getFieldRows() {
      if (!fieldsGrid) return [];
      return Array.from(fieldsGrid.querySelectorAll("[data-grid-body] > [data-child-row]"), (row) => {
        const item = { _uid: row.dataset.vfbUid || "" };
        row.querySelectorAll("[data-field]").forEach((control) => {
          item[control.dataset.field] = rawValue(control);
        });
        row.querySelectorAll("[data-child-system]").forEach((control) => {
          item[control.dataset.childSystem] = control.value;
        });
        return item;
      });
    },
    setFieldRows(rows) {
      if (!fieldsGrid) return;
      const body = fieldsGrid.querySelector("[data-grid-body]");
      const template = fieldsGrid.querySelector("template");
      if (!body || !template) return;
      body.innerHTML = "";
      rows.forEach((item) => {
        body.append(template.content.cloneNode(true));
        const row = body.lastElementChild;
        if (item._uid) row.dataset.vfbUid = item._uid;
        row.querySelectorAll("[data-field]").forEach((control) => {
          const key = control.dataset.field;
          if (!(key in item)) return;
          const val = item[key];
          if (control.type === "checkbox") {
            control.checked = Boolean(val);
          } else {
            control.value = val == null ? "" : String(val);
          }
        });
        row.querySelectorAll("[data-child-system]").forEach((control) => {
          const key = control.dataset.childSystem;
          if (key in item && item[key] != null) control.value = String(item[key]);
        });
        refreshRowSummary(row);
      });
      reindex(fieldsGrid);
      syncFieldCounters();
    },
  };

  document.querySelector("[data-form-outline]")?.addEventListener("click", (event) => {
    const link = event.target.closest('a[href^="#"]');
    if (!link) return;
    const target = document.querySelector(link.getAttribute("href"));
    if (!target) return;
    const panel = target.closest('[role="tabpanel"]');
    const tab = target.matches('[role="tab"]')
      ? target
      : document.getElementById(panel?.getAttribute("aria-labelledby"));
    if (!tab) return;
    event.preventDefault();
    activate(tab);
    if (target !== tab) requestAnimationFrame(() => target.scrollIntoView({block: "start"}));
  });
})();
