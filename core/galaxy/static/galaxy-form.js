/** galaxy-form.js — Client-side metadata-driven form renderer (Phase 1).
 *
 * Philosophical equivalent of Frappe's `form/layout.js` + `form/form.js`.
 * Builds tabs, sections, columns, and field controls from CompiledMetaBundle JSON.
 */
(() => {
  "use strict";

  const galaxy = window.galaxy || {};

  class FormRenderer {
    constructor(container, meta, doc, options = {}) {
      this.container = typeof container === "string"
        ? document.querySelector(container)
        : container;
      this.meta = meta;
      this.doc = doc || {};
      this.options = {
        editable: options.editable ?? false,
        showSystemFields: options.showSystemFields ?? false,
        csrfToken: options.csrfToken || "",
        ...options,
      };
      this.fieldsDict = {};
      this.sections = [];
      this.tabs = [];
    }

    /** Render the complete form into the container. */
    render() {
      this.container.innerHTML = "";
      this.container.dataset.formRendered = "true";
      this.container.dataset.doctype = this.meta.doctype;

      const form = document.createElement("form");
      form.className = "galaxy-form";
      form.dataset.doctype = this.meta.doctype;
      form.dataset.docname = this.doc.name || "";
      form.dataset.mode = this.doc.__new ? "new" : (this.options.editable ? "edit" : "view");
      if (this.options.csrfToken) form.dataset.csrfToken = this.options.csrfToken;

      this.renderTabs(form);
      if (this.options.editable) this.renderActions(form);

      this.container.appendChild(form);
      this.bindEvents(form);
      return this;
    }

    renderTabs(parent) {
      const tabs = this.meta.layout?.tabs || [];
      if (!tabs.length) return;

      const tabList = document.createElement("div");
      tabList.className = "galaxy-tab-list";
      tabList.setAttribute("role", "tablist");

      const panels = document.createElement("div");
      panels.className = "galaxy-tab-panels";

      tabs.forEach((tab, index) => {
        const button = document.createElement("button");
        button.className = "galaxy-tab" + (index === 0 ? " active" : "");
        button.setAttribute("role", "tab");
        button.setAttribute("aria-selected", index === 0 ? "true" : "false");
        button.setAttribute("aria-controls", `galaxy-panel-${tab.key}`);
        button.textContent = tab.label;
        button.dataset.tabKey = tab.key;
        tabList.appendChild(button);

        const panel = document.createElement("div");
        panel.className = "galaxy-tab-panel" + (index === 0 ? "" : " hidden");
        panel.setAttribute("role", "tabpanel");
        panel.id = `galaxy-panel-${tab.key}`;
        panel.setAttribute("aria-labelledby", button.id);

        tab.sections?.forEach(section => this.renderSection(panel, section));
        panels.appendChild(panel);

        this.tabs.push({ key: tab.key, button, panel });
      });

      parent.appendChild(tabList);
      parent.appendChild(panels);
    }

    renderSection(parent, section) {
      const sectionEl = document.createElement("section");
      sectionEl.className = "galaxy-section";
      sectionEl.dataset.sectionKey = section.key;

      if (section.label) {
        const heading = document.createElement("h3");
        heading.className = "galaxy-section-heading";
        heading.textContent = section.label;
        sectionEl.appendChild(heading);
      }

      const columns = section.columns || [];
      const grid = document.createElement("div");
      grid.className = `galaxy-columns galaxy-columns-${columns.length}`;

      columns.forEach(column => {
        const colEl = document.createElement("div");
        colEl.className = "galaxy-column";
        column.children?.forEach(item => this.renderField(colEl, item));
        grid.appendChild(colEl);
      });

      sectionEl.appendChild(grid);
      parent.appendChild(sectionEl);
      this.sections.push(sectionEl);
    }

    renderField(parent, item) {
      if (item.kind === "ChildGrid") {
        this.renderChildGrid(parent, item);
        return;
      }

      const field = this.findField(item.fieldname);
      if (!field || field.hidden || field.category === "layout") return;
      if (!this.options.showSystemFields && field.is_system && field.fieldname !== "name") return;

      const shell = document.createElement("div");
      shell.className = "galaxy-field";
      shell.dataset.fieldShell = field.fieldname;

      const label = document.createElement("label");
      label.className = "galaxy-field-label";
      label.textContent = field.label;
      label.setAttribute("for", `galaxy-input-${field.fieldname}`);
      if (field.required) {
        label.innerHTML += ' <span class="galaxy-required" aria-hidden="true">*</span>';
      }
      shell.appendChild(label);

      const control = this.createControl(field);
      control.id = `galaxy-input-${field.fieldname}`;
      control.dataset.field = field.fieldname;
      control.dataset.fieldType = field.fieldtype;

      if (!this.options.editable || field.read_only || field.immutable || field.sensitive) {
        control.disabled = true;
        shell.classList.add("galaxy-field-readonly");
      }
      if (field.required) control.required = true;

      shell.appendChild(control);
      this.fieldsDict[field.fieldname] = control;
      parent.appendChild(shell);
    }

    createControl(field) {
      const value = this.doc[field.fieldname];
      const ft = field.fieldtype;

      if (ft === "Check") {
        const input = document.createElement("input");
        input.type = "checkbox";
        input.checked = !!value;
        input.value = "true";
        return input;
      }

      if (ft === "Select") {
        const select = document.createElement("select");
        const empty = document.createElement("option");
        empty.value = "";
        empty.textContent = "Select...";
        select.appendChild(empty);
        (field.options || "").split("\n").filter(Boolean).forEach(opt => {
          const option = document.createElement("option");
          option.value = opt.trim();
          option.textContent = opt.trim();
          if (value === opt.trim()) option.selected = true;
          select.appendChild(option);
        });
        return select;
      }

      if (ft === "Multi Select") {
        const select = document.createElement("select");
        select.multiple = true;
        (field.options || "").split("\n").filter(Boolean).forEach(opt => {
          const option = document.createElement("option");
          option.value = opt.trim();
          option.textContent = opt.trim();
          if (value?.includes(opt.trim())) option.selected = true;
          select.appendChild(option);
        });
        return select;
      }

      if (ft === "Text" || ft === "Small Text" || ft === "Long Text" || ft === "Markdown") {
        const textarea = document.createElement("textarea");
        textarea.rows = ft === "Long Text" ? 7 : ft === "Markdown" ? 8 : 4;
        textarea.value = value || "";
        return textarea;
      }

      if (ft === "Code" || ft === "JSON") {
        const textarea = document.createElement("textarea");
        textarea.rows = 7;
        textarea.className = "galaxy-code";
        textarea.value = ft === "JSON" && value ? JSON.stringify(value, null, 2) : (value || "");
        return textarea;
      }

      if (ft === "Link" || ft === "Dynamic Link") {
        const input = document.createElement("input");
        input.type = "text";
        input.value = value || "";
        input.dataset.autocomplete = "true";
        input.dataset.target = field.relation_target || field.options || "";
        return input;
      }

      if (["Int", "BigInt", "Float", "Decimal", "Currency", "Percent", "Rating", "Duration"].includes(ft)) {
        const input = document.createElement("input");
        input.type = "number";
        input.value = value ?? "";
        if (["Float", "Decimal", "Currency", "Percent"].includes(ft)) input.step = "any";
        return input;
      }

      if (ft === "Date") {
        const input = document.createElement("input");
        input.type = "date";
        input.value = value || "";
        return input;
      }

      if (ft === "Time") {
        const input = document.createElement("input");
        input.type = "time";
        input.value = value || "";
        return input;
      }

      if (ft === "Datetime") {
        const input = document.createElement("input");
        input.type = "datetime-local";
        input.value = value || "";
        return input;
      }

      if (ft === "Email") {
        const input = document.createElement("input");
        input.type = "email";
        input.value = value || "";
        return input;
      }

      if (ft === "URL") {
        const input = document.createElement("input");
        input.type = "url";
        input.value = value || "";
        return input;
      }

      const input = document.createElement("input");
      input.type = "text";
      input.value = value || "";
      return input;
    }

    renderChildGrid(parent, item) {
      const field = this.findField(item.fieldname);
      if (!field) return;

      const grid = document.createElement("div");
      grid.className = "galaxy-child-grid";
      grid.dataset.childGrid = field.fieldname;

      const header = document.createElement("div");
      header.className = "galaxy-grid-header";
      const headerTitle = document.createElement("strong");
      headerTitle.textContent = String(field.label ?? field.fieldname ?? "");
      header.appendChild(headerTitle);
      grid.appendChild(header);

      const rows = this.doc[field.fieldname] || [];
      const body = document.createElement("div");
      body.className = "galaxy-grid-body";
      body.dataset.gridBody = "";

      rows.forEach((row, index) => {
        const rowEl = document.createElement("div");
        rowEl.className = "galaxy-grid-row";
        rowEl.dataset.childRow = "";
        rowEl.dataset.rowIndex = index;

        Object.entries(row).forEach(([key, val]) => {
          if (key.startsWith("_") || ["parent", "parenttype", "parentfield"].includes(key)) return;
          const cell = document.createElement("div");
          cell.className = "galaxy-grid-cell";
          cell.dataset.field = key;
          cell.textContent = val ?? "";
          rowEl.appendChild(cell);
        });

        body.appendChild(rowEl);
      });

      grid.appendChild(body);
      parent.appendChild(grid);
    }

    renderActions(form) {
      const actions = document.createElement("div");
      actions.className = "galaxy-form-actions";

      const saveBtn = document.createElement("button");
      saveBtn.type = "submit";
      saveBtn.className = "galaxy-btn-primary";
      saveBtn.textContent = this.doc.__new ? "Create" : "Save";
      actions.appendChild(saveBtn);

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "galaxy-btn-secondary";
      cancelBtn.textContent = "Cancel";
      cancelBtn.addEventListener("click", () => {
        window.location.href = `/records/${this.meta.doctype}`;
      });
      actions.appendChild(cancelBtn);

      form.appendChild(actions);
    }

    findField(fieldname) {
      return this.meta.fields?.find(f => f.fieldname === fieldname)
        || this.meta.standard_fields?.find(f => f.fieldname === fieldname)
        || null;
    }

    bindEvents(form) {
      form.querySelectorAll('[role="tab"]').forEach(tab => {
        tab.addEventListener("click", () => this.activateTab(tab));
      });

      if (this.options.editable) {
        form.addEventListener("submit", async (event) => {
          event.preventDefault();
          await this.save(form);
        });
      }
    }

    activateTab(tab) {
      const tabList = tab.closest('[role="tablist"]');
      tabList.querySelectorAll('[role="tab"]').forEach(t => {
        const active = t === tab;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", active ? "true" : "false");
        const panel = document.getElementById(t.getAttribute("aria-controls"));
        panel?.classList.toggle("hidden", !active);
      });
    }

    async save(form) {
      const data = this.collectFormData(form);
      const isNew = form.dataset.mode === "new";
      const doctype = form.dataset.doctype;
      const docname = form.dataset.docname;
      const url = `/api/v1/resource/${encodeURI(doctype)}${isNew ? "" : `/${encodeURI(docname)}`}`;
      const body = isNew ? { data } : { data, expected_revision: Number(form.dataset.revision || 0) };

      try {
        const response = await fetch(url, {
          method: isNew ? "POST" : "PATCH",
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": form.dataset.csrfToken || "",
          },
          body: JSON.stringify(body),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error?.message || "Save failed");

        // Update cache
        const byType = galaxy.model.locals.documents[doctype] || {};
        byType[result.data.name] = result.data;
        galaxy.model.locals.documents[doctype] = byType;

        window.location.href = `/records/${encodeURI(doctype)}/${encodeURI(result.data.name)}`;
      } catch (error) {
        this.showError(error.message);
      }
    }

    collectFormData(form) {
      const data = {};
      form.querySelectorAll("[data-field]").forEach(control => {
        const fieldname = control.dataset.field;
        const ft = control.dataset.fieldType;
        let value;

        if (control.type === "checkbox") value = control.checked;
        else if (control.multiple) value = Array.from(control.selectedOptions, o => o.value);
        else value = control.value;

        if (value === "" && ft !== "Data") value = null;
        if (["Int", "BigInt"].includes(ft) && value !== null) value = Number.parseInt(value, 10);
        if (["Float", "Decimal", "Currency", "Percent"].includes(ft) && value !== null) value = Number.parseFloat(value);
        if (ft === "JSON" && value !== null) value = JSON.parse(value);

        data[fieldname] = value;
      });

      // Collect child grid data
      form.querySelectorAll("[data-child-grid]").forEach(grid => {
        const fieldname = grid.dataset.childGrid;
        data[fieldname] = [];
        grid.querySelectorAll("[data-child-row]").forEach(row => {
          const item = {};
          row.querySelectorAll("[data-field]").forEach(cell => {
            item[cell.dataset.field] = cell.textContent;
          });
          data[fieldname].push(item);
        });
      });

      return data;
    }

    showError(message) {
      let alert = this.container.querySelector(".galaxy-alert");
      if (!alert) {
        alert = document.createElement("div");
        alert.className = "galaxy-alert galaxy-alert-error";
        this.container.prepend(alert);
      }
      alert.textContent = message;
      alert.hidden = false;
      setTimeout(() => { alert.hidden = true; }, 5000);
    }
  }

  galaxy.FormRenderer = FormRenderer;

  /** Auto-render forms marked with data-galaxy-form. */
  function autoRender() {
    document.querySelectorAll("[data-galaxy-form]").forEach(container => {
      const doctype = container.dataset.doctype;
      const docname = container.dataset.docname || null;
      const editable = container.dataset.editable === "true";
      const csrfToken = container.dataset.csrfToken || "";

      galaxy.model.withDoctype(doctype).then(async meta => {
        let doc;
        if (docname) {
          doc = await galaxy.model.withDoc(doctype, docname);
        } else {
          doc = galaxy.model.getNewDoc(doctype);
        }

        const renderer = new FormRenderer(container, meta, doc, {
          editable,
          csrfToken,
          showSystemFields: container.dataset.showSystem === "true",
        });
        renderer.render();
        container.dispatchEvent(new CustomEvent("galaxy-form-ready", { detail: { renderer } }));
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", autoRender);
  } else {
    autoRender();
  }

  window.galaxy = galaxy;
})();
