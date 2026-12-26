/** galaxy-list.js — Client-side metadata-driven list renderer (Phase 1).
 *
 * Philosophical equivalent of Frappe's list view rendering.
 * Builds a data table from metadata + records JSON.
 */
(() => {
  "use strict";

  const galaxy = window.galaxy || {};

  class ListRenderer {
    constructor(container, meta, records, options = {}) {
      this.container = typeof container === "string"
        ? document.querySelector(container)
        : container;
      this.meta = meta;
      this.records = records || [];
      this.options = {
        identityField: options.identityField || "name",
        ...options,
      };
    }

    render() {
      this.container.innerHTML = "";
      this.container.dataset.listRendered = "true";
      this.container.dataset.doctype = this.meta.doctype;

      const fields = this.getListFields();
      if (!fields.length) return;

      const table = document.createElement("table");
      table.className = "galaxy-list-table";

      const thead = document.createElement("thead");
      const headerRow = document.createElement("tr");
      fields.forEach(field => {
        const th = document.createElement("th");
        th.textContent = field.label;
        th.dataset.fieldname = field.fieldname;
        headerRow.appendChild(th);
      });
      thead.appendChild(headerRow);
      table.appendChild(thead);

      const tbody = document.createElement("tbody");
      this.records.forEach(record => {
        const row = document.createElement("tr");
        row.dataset.docname = record[this.options.identityField] || record.name;
        fields.forEach(field => {
          const td = document.createElement("td");
          td.dataset.fieldname = field.fieldname;
          const value = record[field.fieldname];
          td.textContent = value ?? "";
          if (field.fieldname === this.options.identityField || field.fieldname === "name") {
            const link = document.createElement("a");
            link.href = `/records/${this.meta.doctype}/${record.name}`;
            link.textContent = value || record.name;
            td.innerHTML = "";
            td.appendChild(link);
          }
          row.appendChild(td);
        });
        tbody.appendChild(row);
      });
      table.appendChild(tbody);

      this.container.appendChild(table);
    }

    getListFields() {
      const fields = this.meta.fields || [];
      const visible = fields.filter(f =>
        f.in_list_view && !f.hidden && !f.is_layout && !f.is_child_table && !f.sensitive
      );

      // Always include identity field
      const identityField = this.meta.title_field || "name";
      if (!visible.find(f => f.fieldname === identityField)) {
        const identity = fields.find(f => f.fieldname === identityField)
          || { fieldname: identityField, label: identityField, fieldtype: "Data" };
        visible.unshift(identity);
      }

      return visible.slice(0, 6); // Limit to 6 columns
    }
  }

  galaxy.ListRenderer = ListRenderer;

  /** Auto-render lists marked with data-galaxy-list. */
  function autoRender() {
    document.querySelectorAll("[data-galaxy-list]").forEach(container => {
      const doctype = container.dataset.doctype;
      const recordsJson = container.dataset.records;
      const records = recordsJson ? JSON.parse(recordsJson) : [];

      galaxy.model.withDoctype(doctype).then(meta => {
        const renderer = new ListRenderer(container, meta, records, {
          identityField: container.dataset.identityField || "name",
        });
        renderer.render();
        container.dispatchEvent(new CustomEvent("galaxy-list-ready", { detail: { renderer } }));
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
