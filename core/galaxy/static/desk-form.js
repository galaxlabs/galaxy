(() => {
  "use strict";

  const form = document.querySelector("[data-record-form]");
  if (!form) return;

  const encode = encodeURIComponent;
  const controls = () => Array.from(form.querySelectorAll("[data-field]"));

  function deepFreeze(value) {
    if (value && typeof value === "object" && !Object.isFrozen(value)) {
      Object.values(value).forEach(deepFreeze);
      Object.freeze(value);
    }
    return value;
  }

  function inspectionValue(control) {
    try {
      return value(control);
    } catch {
      return rawValue(control);
    }
  }

  function inspectionDocument() {
    const doc = {...serverDoc, doctype: form.dataset.doctype};
    form.querySelectorAll("[data-field-shell] [data-field]").forEach((control) => {
      if (!control.closest("[data-child-grid]")) {
        doc[control.dataset.field] = inspectionValue(control);
      }
    });
    form.querySelectorAll("[data-child-grid]").forEach((grid) => {
      const baseRows = Array.isArray(serverDoc[grid.dataset.childGrid])
        ? serverDoc[grid.dataset.childGrid]
        : [];
      doc[grid.dataset.childGrid] = Array.from(
        grid.querySelectorAll("[data-grid-body] > [data-child-row]"),
        (row, index) => {
          const identity = Object.fromEntries(
            Array.from(row.querySelectorAll("[data-child-system]"), (control) => (
              [control.dataset.childSystem, control.value]
            )),
          );
          const base = baseRows.find((candidate) => (
            (identity.id && candidate.id === identity.id)
            || (identity.name && candidate.name === identity.name)
          )) || baseRows[index] || {};
          const item = {...base};
          row.querySelectorAll("[data-field]").forEach((control) => {
            item[control.dataset.field] = inspectionValue(control);
          });
          Object.assign(item, identity);
          return item;
        },
      );
    });
    if (!doc.name && form.dataset.docname) doc.name = form.dataset.docname;
    return deepFreeze(doc);
  }

  const contextNode = document.getElementById("galaxy-form-context");
  let serverDoc = {};
  if (contextNode) {
    const context = JSON.parse(contextNode.textContent);
    const meta = deepFreeze(context.meta);
    const childMeta = deepFreeze(context.child_meta);
    serverDoc = deepFreeze(context.doc);
    const allFields = Object.fromEntries(
      [...meta.fields, ...meta.standard_fields].map(
        (field) => [field.fieldname, field],
      ),
    );
    const fields = deepFreeze(Object.fromEntries(
      [...meta.fields, ...meta.standard_fields.filter((field) => (
        field.fieldname === "name"
      ))].map((field) => [field.fieldname, field]),
    ));
    const curForm = {};
    Object.defineProperties(curForm, {
      doctype: {enumerable: true, value: meta.name},
      docname: {enumerable: true, get: () => form.dataset.docname || null},
      mode: {enumerable: true, value: form.dataset.mode},
      meta: {enumerable: true, value: meta},
      child_meta: {enumerable: true, value: childMeta},
      fields_dict: {enumerable: true, value: fields},
      doc: {enumerable: true, get: inspectionDocument},
      get_value: {
        enumerable: true,
        value: (fieldname) => inspectionDocument()[fieldname],
      },
      get_field: {
        enumerable: true,
        value: (fieldname) => allFields[fieldname] || null,
      },
      get_meta: {
        enumerable: true,
        value: (doctype) => (
          doctype === meta.name ? meta : childMeta[doctype] || null
        ),
      },
    });
    Object.freeze(curForm);
    const galaxy = window.galaxy && typeof window.galaxy === "object"
      ? window.galaxy
      : {};
    Object.defineProperty(galaxy, "cur_form", {
      configurable: true,
      enumerable: true,
      value: curForm,
      writable: false,
    });
    window.galaxy = galaxy;
  }

  function activateTab(tab) {
    const list = tab.closest('[role="tablist"]');
    list.querySelectorAll('[role="tab"]').forEach((item) => {
      const active = item === tab;
      item.setAttribute("aria-selected", String(active));
      item.tabIndex = active ? 0 : -1;
      document.getElementById(item.getAttribute("aria-controls")).hidden = !active;
    });
    tab.focus();
  }

  form.querySelectorAll('[role="tab"]').forEach((tab) => {
    tab.addEventListener("click", () => activateTab(tab));
    tab.addEventListener("keydown", (event) => {
      const tabs = Array.from(tab.parentElement.querySelectorAll('[role="tab"]'));
      let index = tabs.indexOf(tab);
      if (event.key === "ArrowRight") index = (index + 1) % tabs.length;
      else if (event.key === "ArrowLeft") index = (index - 1 + tabs.length) % tabs.length;
      else if (event.key === "Home") index = 0;
      else if (event.key === "End") index = tabs.length - 1;
      else return;
      event.preventDefault();
      activateTab(tabs[index]);
    });
  });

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
    activateTab(tab);
    if (target !== tab) requestAnimationFrame(() => target.scrollIntoView({block: "start"}));
  });

  function rawValue(control) {
    if (control.type === "checkbox") return control.checked;
    if (control.multiple) return Array.from(control.selectedOptions, (option) => option.value);
    return control.value;
  }

  function value(control) {
    const raw = rawValue(control);
    const type = control.dataset.fieldType;
    if (raw === "" && type !== "Data") return null;
    if (["Int", "BigInt", "Rating", "Duration"].includes(type)) return Number.parseInt(raw, 10);
    if (type === "Float") return Number.parseFloat(raw);
    if (type === "JSON") return raw === "" ? null : JSON.parse(raw);
    return raw;
  }

  function documentValues(scope = form) {
    const values = {};
    scope.querySelectorAll(":scope > .tabs [data-field-shell] [data-field]").forEach((control) => {
      if (!control.closest("[data-child-grid]")) values[control.dataset.field] = rawValue(control);
    });
    return values;
  }

  function evaluate(node, values) {
    if (Object.hasOwn(node, "field")) return values[node.field];
    if (Object.hasOwn(node, "literal")) return node.literal;
    const args = node.args.map((arg) => evaluate(arg, values));
    const empty = (item) => item == null || item === "" || (Array.isArray(item) && !item.length);
    switch (node.op) {
      case "and": return args.every(Boolean);
      case "or": return args.some(Boolean);
      case "not": return !args[0];
      case "present": return !empty(args[0]);
      case "empty": return empty(args[0]);
      case "==": return args[0] === args[1];
      case "!=": return args[0] !== args[1];
      case "<": return args[0] < args[1];
      case "<=": return args[0] <= args[1];
      case ">": return args[0] > args[1];
      case ">=": return args[0] >= args[1];
      case "in": return args[1].includes(args[0]);
      case "not-in": return !args[1].includes(args[0]);
      default: return false;
    }
  }

  function condition(shell, key, values) {
    if (!shell.dataset[key]) return null;
    return evaluate(JSON.parse(shell.dataset[key]).expression, values);
  }

  function applyConditions() {
    const values = documentValues();
    form.querySelectorAll("[data-field-shell]").forEach((shell) => {
      const depends = condition(shell, "dependsOn", values);
      const visibleWhen = condition(shell, "visibleWhen", values);
      if (depends !== null || visibleWhen !== null) {
        shell.hidden = !((depends ?? true) && (visibleWhen ?? true));
      }
      const required = condition(shell, "requiredWhen", values);
      const readOnly = condition(shell, "readOnlyWhen", values);
      shell.querySelectorAll("[data-field]").forEach((control) => {
        if (required !== null) control.required = required;
        if (readOnly !== null) control.disabled = readOnly;
      });
    });
    form.querySelectorAll("[data-child-row]").forEach((row) => {
      const rowValues = {};
      row.querySelectorAll("[data-field]").forEach((control) => {
        rowValues[control.dataset.field] = rawValue(control);
      });
      row.querySelectorAll("[data-child-field-shell]").forEach((shell) => {
        const depends = condition(shell, "dependsOn", rowValues);
        const visibleWhen = condition(shell, "visibleWhen", rowValues);
        if (depends !== null || visibleWhen !== null) {
          shell.hidden = !((depends ?? true) && (visibleWhen ?? true));
        }
        const required = condition(shell, "requiredWhen", rowValues);
        const readOnly = condition(shell, "readOnlyWhen", rowValues);
        shell.querySelectorAll("[data-field]").forEach((control) => {
          if (required !== null) control.required = required;
          if (readOnly !== null) control.disabled = readOnly;
        });
      });
    });
  }

  function reindex(grid) {
    const rows = grid.querySelectorAll("[data-grid-body] > [data-child-row]");
    rows.forEach((row, index) => {
      row.querySelectorAll("[name]").forEach((control) => {
        control.name = control.name.replace(/\[(?:__INDEX__|\d+)\]/, `[${index}]`);
      });
    });
    const counter = grid.querySelector(".child-grid-head p");
    if (counter) {
      const sel = grid.dataset.selectionOnly === "true";
      const n = rows.length;
      counter.textContent = `${n} ${sel ? (n === 1 ? "selection" : "selections") : (n === 1 ? "entry" : "entries")}`;
    }
  }

  function openRowEditor(grid, row, body) {
    let dlg = document.getElementById("gx-row-editor-dialog");
    if (dlg) dlg.remove();
    dlg = document.createElement("dialog");
    dlg.id = "gx-row-editor-dialog";
    dlg.className = "gx-dialog";
    dlg.style.width = "min(560px, 94vw)";

    const head = document.createElement("div");
    head.className = "gx-dialog-head";
    const rowIdx = Array.from(body.querySelectorAll("[data-child-row]")).indexOf(row) + 1;
    const h3 = document.createElement("h3");
    h3.textContent = `Editing Row #${rowIdx}`;
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.className = "gx-icon-btn";
    closeBtn.textContent = "×";
    closeBtn.addEventListener("click", () => dlg.close());
    head.append(h3, closeBtn);

    const content = document.createElement("div");
    content.className = "gx-dialog-body";
    content.style.maxHeight = "65vh";
    content.style.overflowY = "auto";
    row.querySelectorAll("td[data-child-field-shell]").forEach((td) => {
      const ctrl = td.querySelector("[data-field]");
      if (!ctrl) return;
      const wrap = document.createElement("label");
      wrap.style.cssText = "display:grid;gap:4px;font-size:12.5px;font-weight:600;";
      wrap.textContent = td.dataset.label || ctrl.dataset.field;
      const clone = ctrl.cloneNode(true);
      clone.removeAttribute("id");
      clone.removeAttribute("name");
      if (ctrl.type === "checkbox") clone.checked = ctrl.checked;
      else clone.value = ctrl.value;
      const sync = () => {
        if (ctrl.type === "checkbox") ctrl.checked = clone.checked;
        else ctrl.value = clone.value;
        ctrl.dispatchEvent(new Event("input", {bubbles: true}));
        ctrl.dispatchEvent(new Event("change", {bubbles: true}));
      };
      clone.addEventListener("input", sync);
      clone.addEventListener("change", sync);
      wrap.append(clone);
      content.append(wrap);
    });

    const foot = document.createElement("div");
    foot.className = "gx-dialog-foot";
    const dupBtn = document.createElement("button");
    dupBtn.type = "button";
    dupBtn.className = "btn btn-secondary";
    dupBtn.textContent = "Duplicate";
    dupBtn.addEventListener("click", () => {
      const copy = row.cloneNode(true);
      copy.querySelectorAll("[data-child-system]").forEach((el) => el.remove());
      row.after(copy);
      reindex(grid);
      applyConditions();
      dlg.close();
    });
    const doneBtn = document.createElement("button");
    doneBtn.type = "button";
    doneBtn.className = "btn";
    doneBtn.textContent = "Done";
    doneBtn.addEventListener("click", () => dlg.close());
    foot.append(dupBtn, doneBtn);

    dlg.append(head, content, foot);
    dlg.addEventListener("click", (e) => { if (e.target === dlg) dlg.close(); });
    document.body.append(dlg);
    if (typeof dlg.showModal === "function") dlg.showModal();
    else dlg.setAttribute("open", "");
  }

  document.querySelectorAll("[data-toggle-metadata]").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.closest("details")?.removeAttribute("open");
      const meta = document.querySelector("[data-meta-toggle]");
      if (meta) { meta.open = !meta.open; meta.scrollIntoView({behavior: "smooth", block: "nearest"}); }
    });
  });
  document.querySelectorAll("[data-reload-page]").forEach((btn) => {
    btn.addEventListener("click", () => window.location.reload());
  });

  form.querySelectorAll("[data-child-grid]").forEach((grid) => {
    grid.addEventListener("click", (event) => {
      const button = event.target.closest("button");
      if (!button) return;
      const body = grid.querySelector("[data-grid-body]");
      const row = button.closest("[data-child-row]");
      if (button.matches("[data-add-row]")) {
        body.append(grid.querySelector("template").content.cloneNode(true));
      } else if (button.matches("[data-expand-row]") && row) {
        openRowEditor(grid, row, body);
        return;
      } else if (button.matches("[data-insert-below]") && row) {
        const frag = grid.querySelector("template").content.cloneNode(true);
        row.after(frag);
      } else if (button.matches("[data-duplicate-row]") && row) {
        const copy = row.cloneNode(true);
        const srcControls = row.querySelectorAll("input, select, textarea");
        const dstControls = copy.querySelectorAll("input, select, textarea");
        srcControls.forEach((src, i) => {
          const dst = dstControls[i];
          if (!dst) return;
          if (src.tagName === "SELECT") {
            if (src.multiple) {
              Array.from(dst.options).forEach((opt, oi) => { opt.selected = src.options[oi]?.selected || false; });
            } else {
              dst.selectedIndex = src.selectedIndex;
            }
          } else if (src.type === "checkbox" || src.type === "radio") {
            dst.checked = src.checked;
          } else {
            dst.value = src.value;
          }
        });
        copy.querySelectorAll("[data-child-system]").forEach((el) => el.remove());
        row.after(copy);
      } else if (button.matches("[data-remove-row]")) {
        row.remove();
      } else if (button.matches("[data-move-up]") && row.previousElementSibling) {
        body.insertBefore(row, row.previousElementSibling);
      } else if (button.matches("[data-move-down]") && row.nextElementSibling) {
        body.insertBefore(row.nextElementSibling, row);
      } else return;
      reindex(grid);
      applyConditions();
    });
    reindex(grid);
  });

  function targetFor(widget) {
    if (!widget.dataset.dynamicSource) return widget.dataset.target;
    const row = widget.closest("[data-child-row]");
    const scope = row || form;
    return scope.querySelector(`[data-field="${CSS.escape(widget.dataset.dynamicSource)}"]`)?.value || "";
  }

  document.addEventListener("input", (event) => {
    const input = event.target.closest("[data-autocomplete] [role=combobox]");
    if (!input) return;
    const widget = input.closest("[data-autocomplete]");
    clearTimeout(widget.searchTimer);
    widget.searchTimer = setTimeout(async () => {
      const target = targetFor(widget);
      const results = widget.querySelector('[role="listbox"]');
      results.replaceChildren();
      if (!target) {
        results.hidden = true;
        input.setAttribute("aria-expanded", "false");
        return;
      }
      const params = new URLSearchParams({
        doctype: target, text: input.value.slice(0, 100), limit: "20",
        source_doctype: widget.dataset.sourceDoctype,
        fieldname: widget.dataset.fieldname,
      });
      if (widget.dataset.dynamicSource) params.set("dynamic_target", target);
      const response = await fetch(`/api/v1/search/link?${params}`, {headers: {Accept: "application/json"}});
      if (!response.ok) return;
      const payload = await response.json();
      payload.data.slice(0, 20).forEach((item) => {
        const option = document.createElement("button");
        option.type = "button";
        option.role = "option";
        option.dataset.value = item.value;
        option.textContent = item.label === item.value ? item.value : `${item.label} (${item.value})`;
        option.addEventListener("click", () => {
          input.value = item.value;
          results.hidden = true;
          input.setAttribute("aria-expanded", "false");
          input.dispatchEvent(new Event("change", {bubbles: true}));
        });
        results.append(option);
      });
      results.hidden = !results.childElementCount;
      input.setAttribute("aria-expanded", String(!results.hidden));
    }, 250);
  });

  form.addEventListener("input", applyConditions);
  form.addEventListener("change", applyConditions);
  applyConditions();

  function payload() {
    const data = {};
    form.querySelectorAll("[data-field-shell] [data-field]").forEach((control) => {
      if (!control.closest("[data-child-grid]") && !control.disabled) data[control.dataset.field] = value(control);
    });
    form.querySelectorAll("[data-child-grid]").forEach((grid) => {
      data[grid.dataset.childGrid] = Array.from(grid.querySelectorAll("[data-grid-body] > [data-child-row]"), (row) => {
        const item = {};
        row.querySelectorAll("[data-field]").forEach((control) => {
          if (!control.disabled) item[control.dataset.field] = value(control);
        });
        row.querySelectorAll("[data-child-system]").forEach((control) => {
          item[control.dataset.childSystem] = control.value;
        });
        return item;
      });
    });
    return data;
  }

  function showError(message) {
    const summary = form.parentElement.querySelector("[data-validation-summary]");
    summary.querySelector("ul").replaceChildren();
    const item = document.createElement("li");
    item.textContent = message;
    summary.querySelector("ul").append(item);
    summary.hidden = false;
    const match = message.match(/^[^.]+\.([A-Za-z][A-Za-z0-9_]*):\s*(.*)$/);
    if (match) {
      const fieldError = form.querySelector(`[data-field-error="${CSS.escape(match[1])}"]`);
      if (fieldError) fieldError.textContent = match[2];
    }
    summary.focus();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    form.querySelectorAll("[data-field-error]").forEach((item) => { item.textContent = ""; });
    try {
      const data = payload();
      const isNew = form.dataset.mode === "new";
      const url = `/api/v1/resource/${encode(form.dataset.doctype)}${isNew ? "" : `/${encode(form.dataset.docname)}`}`;
      const body = isNew ? {data} : {data, expected_revision: Number(form.dataset.revision)};
      const response = await fetch(url, {
        method: isNew ? "POST" : "PATCH",
        headers: {"Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrfToken},
        body: JSON.stringify(body),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error?.message || "The record could not be saved.");
      window.location.assign(`/records/${encode(form.dataset.doctype)}/${encode(result.data.name)}`);
    } catch (error) {
      showError(error instanceof SyntaxError ? "A JSON field contains invalid JSON." : error.message);
    }
  });

  document.querySelector("[data-delete-record]")?.addEventListener("click", async () => {
    if (!window.confirm("Delete this record? This action cannot be undone.")) return;
    const response = await fetch(
      `/api/v1/resource/${encode(form.dataset.doctype)}/${encode(form.dataset.docname)}`,
      {method: "DELETE", headers: {"X-CSRF-Token": form.dataset.csrfToken}},
    );
    if (response.ok) window.location.assign(`/records/${encode(form.dataset.doctype)}`);
    else {
      const result = await response.json();
      showError(result.error?.message || "The record could not be deleted.");
    }
  });

  document.querySelectorAll("[data-lifecycle-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const action = btn.dataset.lifecycleAction;
      if (!action) return;
      if (action === "cancel" && !window.confirm("Cancel this submitted document?")) return;
      try {
        const response = await fetch(
          `/api/v1/action/${encode(form.dataset.doctype)}/${encode(form.dataset.docname)}/${encode(action)}`,
          {method: "POST", headers: {"Content-Type": "application/json", "X-CSRF-Token": form.dataset.csrfToken}, body: "{}"},
        );
        const result = await response.json();
        if (!response.ok) throw new Error(result.error?.message || `Action ${action} failed.`);
        if (result.data?.redirect_url) {
          window.location.assign(result.data.redirect_url);
        } else {
          window.location.reload();
        }
      } catch (err) {
        showError(err.message);
      }
    });
  });

  // Unsaved-changes guard + Ctrl+S / Cmd+S shortcut + Saving... double-click lock
  let isDirty = false;
  if (form.dataset.mode !== "view") {
    form.addEventListener("input", () => { isDirty = true; });
    form.addEventListener("change", () => { isDirty = true; });
    window.addEventListener("beforeunload", (e) => {
      if (!isDirty) return;
      e.preventDefault();
      e.returnValue = "";
    });
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (typeof form.requestSubmit === "function") form.requestSubmit();
      }
    });
    form.addEventListener("submit", () => {
      isDirty = false;
      document.querySelectorAll(`button[type="submit"][form="${form.id}"], form button[type="submit"]`).forEach((btn) => {
        if (!btn.disabled) {
          btn.dataset.origLabel = btn.textContent;
          btn.textContent = "Saving...";
          btn.disabled = true;
          setTimeout(() => {
            if (btn.disabled) {
              btn.disabled = false;
              btn.textContent = btn.dataset.origLabel || "Save";
            }
          }, 5000);
        }
      });
    });
  }

  // Comments panel (Kernel v16 __Comment API, XSS-safe textContent rendering)
  const commentsPanel = document.querySelector("[data-comments-panel]");
  if (commentsPanel) {
    const cList = commentsPanel.querySelector("[data-comments-list]");
    const cCount = commentsPanel.querySelector("[data-comments-count]");
    const cInput = commentsPanel.querySelector("[data-comment-input]");
    const cSubmit = commentsPanel.querySelector("[data-comment-submit]");
    const cErr = commentsPanel.querySelector("[data-comment-error]");
    const cUrl = `/api/v1/comments/${encode(commentsPanel.dataset.doctype)}/${encode(commentsPanel.dataset.docname)}`;

    function renderComments(items) {
      if (!cList) return;
      cList.replaceChildren();
      if (cCount) cCount.textContent = `${items.length} comment${items.length === 1 ? "" : "s"}`;
      if (!items.length) {
        const empty = document.createElement("p");
        empty.textContent = "No comments yet.";
        empty.style.fontSize = "12.5px";
        empty.style.color = "#64748b";
        cList.append(empty);
        return;
      }
      items.forEach((item) => {
        const card = document.createElement("article");
        card.style.border = "1px solid #e2e8f0";
        card.style.borderRadius = "8px";
        card.style.padding = "8px 10px";
        card.style.background = "#f8fafc";
        const meta = document.createElement("div");
        meta.style.fontSize = "11.5px";
        meta.style.color = "#475569";
        meta.style.marginBlockEnd = "4px";
        const author = document.createElement("strong");
        author.textContent = item.owner || "user";
        const ts = document.createElement("span");
        ts.textContent = item.created_at ? ` · ${new Date(item.created_at).toLocaleString()}` : "";
        meta.append(author, ts);
        const body = document.createElement("div");
        body.style.fontSize = "13px";
        body.style.whiteSpace = "pre-wrap";
        body.textContent = item.content || "";
        card.append(meta, body);
        cList.append(card);
      });
    }

    async function loadComments() {
      try {
        const resp = await fetch(cUrl);
        if (!resp.ok) {
          if (cCount) cCount.textContent = "Unavailable";
          return;
        }
        const data = await resp.json();
        renderComments(data.data?.comments || []);
      } catch (_err) {
        if (cCount) cCount.textContent = "Unavailable";
      }
    }

    cSubmit?.addEventListener("click", async () => {
      const text = (cInput?.value || "").trim();
      if (!text) return;
      if (cErr) cErr.hidden = true;
      cSubmit.disabled = true;
      try {
        const resp = await fetch(cUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": commentsPanel.dataset.csrfToken,
          },
          body: JSON.stringify({content: text}),
        });
        const result = await resp.json();
        if (!resp.ok) throw new Error(result.error?.message || "Failed to post comment.");
        if (cInput) cInput.value = "";
        await loadComments();
      } catch (err) {
        if (cErr) {
          cErr.textContent = err.message;
          cErr.hidden = false;
        }
      } finally {
        cSubmit.disabled = false;
      }
    });

    loadComments();
  }

  // Inline File Uploader UI for Attach / Attach Image fields (DESK-11 / PUB-10)
  document.querySelectorAll("[data-file-uploader]").forEach((wrap) => {
    const fileInput = wrap.querySelector("[data-file-input]");
    const uploadBtn = wrap.querySelector("[data-file-upload-btn]");
    const statusEl = wrap.querySelector("[data-file-status]");
    const valueInput = wrap.querySelector("[data-field]");
    if (!fileInput || !uploadBtn || !valueInput) return;

    uploadBtn.addEventListener("click", async () => {
      const file = fileInput.files?.[0];
      if (!file) {
        if (statusEl) statusEl.textContent = "Select a file first.";
        return;
      }
      uploadBtn.disabled = true;
      if (statusEl) statusEl.textContent = "Uploading...";
      try {
        const fd = new FormData();
        fd.append("file", file);
        fd.append("visibility", "private");
        const resp = await fetch("/api/v1/files/upload", {
          method: "POST",
          headers: {"X-CSRF-Token": form.dataset.csrfToken},
          body: fd,
        });
        const result = await resp.json();
        if (!resp.ok) throw new Error(result.error?.message || "Upload failed.");
        const url = result.data?.url || result.data?.path || result.data?.filename || "";
        valueInput.value = url;
        valueInput.dispatchEvent(new Event("input", {bubbles: true}));
        if (statusEl) statusEl.textContent = `Uploaded: ${file.name}`;
      } catch (err) {
        if (statusEl) statusEl.textContent = err.message;
      } finally {
        uploadBtn.disabled = false;
      }
    });
  });
})();
