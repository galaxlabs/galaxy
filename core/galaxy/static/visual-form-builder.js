(() => {
  "use strict";

  const root = document.querySelector("[data-visual-form-builder]");
  const builderForm = document.querySelector("[data-doctype-builder]");
  if (!root || !builderForm) return;

  const FIELD_GROUPS = [
    {
      name: "Layout",
      items: [
        { type: "Tab Break", label: "Tab", icon: "▤" },
        { type: "Section Break", label: "Section", icon: "▬" },
        { type: "Column Break", label: "Column", icon: "▮" },
      ],
    },
    {
      name: "Basic",
      items: [
        { type: "BigInt", label: "BigInt", icon: "##" },
        { type: "Check", label: "Check", icon: "☑" },
        { type: "Currency", label: "Currency", icon: "$" },
        { type: "Data", label: "Data", icon: "Aa" },
        { type: "Date", label: "Date", icon: "◷" },
        { type: "Datetime", label: "Datetime", icon: "◴" },
        { type: "Decimal", label: "Decimal", icon: "1.0" },
        { type: "Duration", label: "Duration", icon: "⌛" },
        { type: "Email", label: "Email", icon: "@" },
        { type: "Float", label: "Float", icon: "1.5" },
        { type: "Int", label: "Int", icon: "#" },
        { type: "Long Text", label: "Long Text", icon: "¶¶" },
        { type: "Markdown", label: "Markdown", icon: "M↓" },
        { type: "Percent", label: "Percent", icon: "%" },
        { type: "Phone", label: "Phone", icon: "☎" },
        { type: "Select", label: "Select", icon: "▾" },
        { type: "Small Text", label: "Small Text", icon: "≡" },
        { type: "Text", label: "Text", icon: "¶" },
        { type: "Time", label: "Time", icon: "⏱" },
        { type: "URL", label: "URL", icon: "🔗" },
      ],
    },
    {
      name: "Relation & Advanced",
      items: [
        { type: "Attach", label: "Attach", icon: "📎" },
        { type: "Attach Image", label: "Image", icon: "▣" },
        { type: "Button", label: "Button", icon: "▢" },
        { type: "Code", label: "Code", icon: "</>" },
        { type: "Color", label: "Color", icon: "◉" },
        { type: "Dynamic Link", label: "Dynamic Link", icon: "⇄" },
        { type: "Fold", label: "Fold", icon: "⌄" },
        { type: "Heading", label: "Heading", icon: "H" },
        { type: "HTML", label: "HTML", icon: "⟨⟩" },
        { type: "Image Display", label: "Image Display", icon: "🖼" },
        { type: "JSON", label: "JSON", icon: "{}" },
        { type: "Link", label: "Link", icon: "↗" },
        { type: "Multi Select", label: "Multi Select", icon: "☑+" },
        { type: "Rating", label: "Rating", icon: "★" },
        { type: "Secret", label: "Secret", icon: "••" },
        { type: "Spacer", label: "Spacer", icon: "↔" },
        { type: "Table", label: "Table", icon: "⊞" },
        { type: "Table MultiSelect", label: "MultiSelect Table", icon: "⊟" },
      ],
    },
  ];

  const LAYOUT_TYPES = new Set(["Tab Break", "Section Break", "Column Break"]);
  const ALL_FIELD_TYPES = FIELD_GROUPS
    .flatMap((g) => g.items.map((i) => i.type))
    .sort((a, b) => a.localeCompare(b));
  const DATA_FIELD_TYPES = ALL_FIELD_TYPES.filter((t) => !LAYOUT_TYPES.has(t));
  const OPTIONS_TYPES = new Set(["Select", "Multi Select", "Link"]);
  const CHILD_TYPES = new Set(["Table", "Table MultiSelect"]);

  let state = {
    fields: [],
    activeTabIdx: 0,
    selectedUid: null,
    search: "",
    dragSource: null, // { kind: 'palette', fieldtype } | { kind: 'field', uid }
  };
  let undoStack = [];
  let redoStack = [];
  let uidCounter = 1;

  function nextUid() {
    uidCounter += 1;
    return `vfb_${uidCounter}`;
  }

  function slugify(text) {
    return (text || "field")
      .toLowerCase()
      .trim()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .replace(/^(\d)/, "f_$1") || "field";
  }

  function uniqueFieldname(base) {
    const clean = slugify(base);
    const used = new Set(state.fields.map((f) => f.fieldname));
    if (!used.has(clean)) return clean;
    let n = 2;
    while (used.has(`${clean}_${n}`)) n += 1;
    return `${clean}_${n}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function pushUndo() {
    undoStack.push(JSON.stringify(state.fields));
    if (undoStack.length > 25) undoStack.shift();
    redoStack = [];
    updateUndoButton();
  }

  function updateUndoButton() {
    const undoBtn = root.querySelector("[data-vfb-undo]");
    if (undoBtn) undoBtn.disabled = undoStack.length === 0;
    const redoBtn = root.querySelector("[data-vfb-redo]");
    if (redoBtn) redoBtn.disabled = redoStack.length === 0;
  }

  function performUndo() {
    if (undoStack.length === 0) return;
    redoStack.push(JSON.stringify(state.fields));
    if (redoStack.length > 25) redoStack.shift();
    state.fields = JSON.parse(undoStack.pop());
    syncToGrid();
    render();
    updateUndoButton();
  }

  function performRedo() {
    if (redoStack.length === 0) return;
    undoStack.push(JSON.stringify(state.fields));
    if (undoStack.length > 25) undoStack.shift();
    state.fields = JSON.parse(redoStack.pop());
    syncToGrid();
    render();
    updateUndoButton();
  }

  function loadFromGrid() {
    const api = window.GalaxyBuilder;
    const rows = api ? api.getFieldRows() : [];
    if (rows.length > 0) {
      state.fields = rows.map((r) => ({ ...r, _uid: r._uid || nextUid() }));
    } else {
      const def = JSON.parse(
        document.getElementById("galaxy-builder-definition")?.textContent || "{}",
      );
      state.fields = (def.fields || []).map((f) => ({ ...f, _uid: nextUid() }));
    }
    state.activeTabIdx = 0;
    state.selectedUid = null;
  }

  function syncToGrid() {
    const api = window.GalaxyBuilder;
    if (!api) return;
    api.setFieldRows(state.fields);
    api.markDirty();
    const countBadge = root.querySelector("[data-vfb-field-count]");
    if (countBadge) {
      const nonLayout = state.fields.filter(
        (f) => !["Tab Break", "Section Break", "Column Break"].includes(f.fieldtype),
      ).length;
      countBadge.textContent = `${nonLayout} fields`;
    }
  }

  /**
   * Parse flat ordered field list into Frappe-style tree:
   * Tabs -> Sections -> Columns -> Fields
   */
  function buildTree() {
    const tabs = [];
    let currentTab = {
      uid: "__implicit_tab",
      label: "Main",
      field: null,
      sections: [],
    };
    let currentSection = {
      uid: "__implicit_section",
      label: "General",
      field: null,
      columns: [{ uid: "__implicit_col", field: null, items: [] }],
    };

    const ensureSection = () => {
      if (currentTab.sections.length === 0) {
        currentTab.sections.push(currentSection);
      }
    };

    state.fields.forEach((field, index) => {
      if (field.fieldtype === "Tab Break") {
        if (currentTab.sections.length > 0 || currentTab.field !== null) {
          tabs.push(currentTab);
        }
        currentTab = {
          uid: field._uid,
          label: field.label || "New Tab",
          field,
          index,
          sections: [],
        };
        currentSection = {
          uid: `__auto_sec_${field._uid}`,
          label: "Details",
          field: null,
          columns: [{ uid: `__auto_col_${field._uid}`, field: null, items: [] }],
        };
        return;
      }
      if (field.fieldtype === "Section Break") {
        currentSection = {
          uid: field._uid,
          label: field.label || "Section",
          field,
          index,
          columns: [{ uid: `__col0_${field._uid}`, field: null, items: [] }],
        };
        currentTab.sections.push(currentSection);
        return;
      }
      if (field.fieldtype === "Column Break") {
        ensureSection();
        currentSection.columns.push({
          uid: field._uid,
          field,
          index,
          items: [],
        });
        return;
      }
      ensureSection();
      currentSection.columns[currentSection.columns.length - 1].items.push({
        uid: field._uid,
        field,
        index,
      });
    });

    if (currentTab.sections.length > 0 || currentTab.field !== null || tabs.length === 0) {
      if (currentTab.sections.length === 0) {
        currentTab.sections.push(currentSection);
      }
      tabs.push(currentTab);
    }
    return tabs;
  }

  function createFieldObject(fieldtype) {
    const labelMap = {
      "Tab Break": "New Tab",
      "Section Break": "New Section",
      "Column Break": "Column",
    };
    const label = labelMap[fieldtype] || `New ${fieldtype}`;
    return {
      _uid: nextUid(),
      fieldname: uniqueFieldname(label),
      label,
      fieldtype,
      options: "",
      default: "",
      description: "",
      child_doctype: "",
      relation_target: "",
      required: false,
      nullable: true,
      unique: false,
      read_only: false,
      hidden: false,
      in_list_view: false,
      filterable: false,
      searchable: false,
      sortable: false,
      api_get: true,
      api_list: true,
      api_post: true,
      api_patch: true,
      api_export: true,
      api_import: true,
    };
  }

  function insertFieldAt(newField, targetIndex) {
    pushUndo();
    const clamped = Math.max(0, Math.min(state.fields.length, targetIndex));
    state.fields.splice(clamped, 0, newField);
    state.selectedUid = newField._uid;
    syncToGrid();
    render();
  }

  function moveFieldTo(uid, targetIndex) {
    const fromIdx = state.fields.findIndex((f) => f._uid === uid);
    if (fromIdx === -1) return;
    pushUndo();
    const [moved] = state.fields.splice(fromIdx, 1);
    const adjusted = fromIdx < targetIndex ? targetIndex - 1 : targetIndex;
    const clamped = Math.max(0, Math.min(state.fields.length, adjusted));
    state.fields.splice(clamped, 0, moved);
    state.selectedUid = moved._uid;
    syncToGrid();
    render();
  }

  function deleteField(uid) {
    const idx = state.fields.findIndex((f) => f._uid === uid);
    if (idx === -1) return;
    pushUndo();
    state.fields.splice(idx, 1);
    if (state.selectedUid === uid) state.selectedUid = null;
    syncToGrid();
    render();
  }

  function duplicateField(uid) {
    const idx = state.fields.findIndex((f) => f._uid === uid);
    if (idx === -1) return;
    const src = state.fields[idx];
    const copy = {
      ...src,
      _uid: nextUid(),
      fieldname: uniqueFieldname(`${src.fieldname}_copy`),
      label: `${src.label || src.fieldname} Copy`,
    };
    insertFieldAt(copy, idx + 1);
  }

  function renderPalette() {
    const q = state.search.trim().toLowerCase();
    const groupsHtml = FIELD_GROUPS.map((group) => {
      const items = [...group.items]
        .sort((a, b) => group.name === "Layout" ? 0 : a.label.localeCompare(b.label))
        .filter(
          (item) =>
            !q ||
            item.label.toLowerCase().includes(q) ||
            item.type.toLowerCase().includes(q),
        );
      if (items.length === 0) return "";
      return `
        <div class="vfb-palette-group">
          <div class="vfb-palette-heading">${escapeHtml(group.name)}</div>
          <div class="vfb-palette-items">
            ${items
              .map(
                (item) => `
              <button type="button" class="vfb-palette-item" draggable="true" data-vfb-palette-type="${escapeHtml(item.type)}" title="Drag or click to add ${escapeHtml(item.type)}">
                <span class="vfb-palette-icon" aria-hidden="true">${escapeHtml(item.icon)}</span>
                <span class="vfb-palette-label">${escapeHtml(item.label)}</span>
                <span class="vfb-palette-add" aria-hidden="true">+</span>
              </button>
            `,
              )
              .join("")}
          </div>
        </div>
      `;
    }).join("");
    return groupsHtml || `<p class="vfb-empty">No matching field types.</p>`;
  }

  const childColumnCache = new Map();
  const childColumnInFlight = new Set();

  function fetchChildColumns(target) {
    const key = (target || "").trim();
    if (!key || childColumnCache.has(key) || childColumnInFlight.has(key)) return;
    childColumnInFlight.add(key);
    fetch(`/api/v1/studio/doctypes/${encodeURIComponent(key)}`, { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : null))
      .then((payload) => {
        const fields = payload?.data?.definition?.fields || payload?.data?.schema?.fields || [];
        const nonLayout = fields.filter(
          (f) => !["Tab Break", "Section Break", "Column Break", "Heading", "HTML", "Button", "Fold", "Spacer", "Image Display"].includes(f.fieldtype),
        );
        const listCols = nonLayout.filter((f) => f.in_list_view);
        const chosen = (listCols.length > 0 ? listCols : nonLayout).slice(0, 6);
        childColumnCache.set(key, chosen.map((f) => f.label || f.fieldname));
        render();
      })
      .catch(() => {
        childColumnCache.set(key, []);
      })
      .finally(() => {
        childColumnInFlight.delete(key);
      });
  }

  function renderChildTablePreview(field) {
    const target = (field.child_doctype || field.relation_target || field.options || "").trim();
    if (!target) {
      return `<div class="vfb-child-preview"><div class="vfb-child-preview-head"><span>No.</span><span>Target DocType not set</span></div><div class="vfb-child-preview-empty">Select a target in Options</div></div>`;
    }
    if (!childColumnCache.has(target)) {
      fetchChildColumns(target);
      return `<div class="vfb-child-preview"><div class="vfb-child-preview-head"><span>No.</span><span>${escapeHtml(target)}</span></div><div class="vfb-child-preview-empty">Loading columns from ${escapeHtml(target)}...</div></div>`;
    }
    const cols = childColumnCache.get(target);
    if (!cols || cols.length === 0) {
      return `<div class="vfb-child-preview"><div class="vfb-child-preview-head"><span>No.</span><span>${escapeHtml(target)}</span></div><div class="vfb-child-preview-empty">No columns found on ${escapeHtml(target)}</div></div>`;
    }
    return `<div class="vfb-child-preview"><div class="vfb-child-preview-head"><span class="vfb-cp-no">No.</span>${cols.map((c) => `<span>${escapeHtml(c)}</span>`).join("")}</div><div class="vfb-child-preview-empty">No Data · ${escapeHtml(target)} (${cols.length} cols)</div></div>`;
  }

  function renderCanvas(tabs) {
    if (state.activeTabIdx >= tabs.length) state.activeTabIdx = Math.max(0, tabs.length - 1);
    const activeTab = tabs[state.activeTabIdx] || tabs[0];

    const tabStripHtml = `
      <div class="vfb-tab-strip" role="tablist" aria-label="Form layout tabs">
        ${tabs
          .map(
            (tab, idx) => `
          <button type="button" class="vfb-tab ${idx === state.activeTabIdx ? "is-active" : ""}" data-vfb-tab-idx="${idx}" data-vfb-select-uid="${tab.field ? tab.field._uid : ""}">
            <span class="vfb-editable-label" ${tab.field ? `data-vfb-inline-edit="${tab.field._uid}"` : ""}>${escapeHtml(tab.label)}</span>
            ${tab.field ? `<span class="vfb-tab-del" data-vfb-delete="${tab.field._uid}" title="Remove tab">×</span>` : ""}
          </button>
        `,
          )
          .join("")}
      </div>
    `;

    const sectionsHtml = activeTab.sections
      .map((sec) => {
        const colCount = Math.max(1, sec.columns.length);
        const lastSecEnd = (() => {
          const lastCol = sec.columns[sec.columns.length - 1];
          if (lastCol && lastCol.items.length > 0) {
            return lastCol.items[lastCol.items.length - 1].index + 1;
          }
          if (lastCol && typeof lastCol.index === "number") return lastCol.index + 1;
          if (typeof sec.index === "number") return sec.index + 1;
          return state.fields.length;
        })();

        const colsHtml = sec.columns
          .map((col, colIdx) => {
            const colInsertIdx =
              col.items.length > 0
                ? col.items[col.items.length - 1].index + 1
                : typeof col.index === "number"
                  ? col.index + 1
                  : typeof sec.index === "number"
                    ? sec.index + 1
                    : state.fields.length;

            const itemsHtml = col.items
              .map(({ field, index }) => {
                const isSelected = field._uid === state.selectedUid;
                const badges = [];
                if (field.required) badges.push('<span class="vfb-badge vfb-badge-req" title="Required">*</span>');
                if (field.read_only) badges.push('<span class="vfb-badge">RO</span>');
                if (field.hidden) badges.push('<span class="vfb-badge">Hidden</span>');
                if (field.in_list_view) badges.push('<span class="vfb-badge vfb-badge-list">List</span>');
                return `
                  <div class="vfb-field-card ${isSelected ? "is-selected" : ""}" draggable="true" data-vfb-field-uid="${field._uid}" data-vfb-field-index="${index}">
                    <div class="vfb-field-head">
                      <span class="vfb-drag-handle" aria-hidden="true">⋮⋮</span>
                      <span class="vfb-field-label" data-vfb-inline-edit="${field._uid}">${escapeHtml(field.label || field.fieldname)}</span>
                      <div class="vfb-field-actions">
                        <button type="button" data-vfb-dup="${field._uid}" title="Duplicate field">⧉</button>
                        <button type="button" data-vfb-delete="${field._uid}" title="Remove field">×</button>
                      </div>
                    </div>
                    <div class="vfb-field-meta">
                      <code>${escapeHtml(field.fieldname)}</code>
                      <span class="vfb-type-pill">${escapeHtml(field.fieldtype)}</span>
                      ${badges.join("")}
                    </div>
                    ${
                      field.fieldtype === "Table" || field.fieldtype === "Table MultiSelect"
                        ? renderChildTablePreview(field)
                        : field.fieldtype === "Check"
                        ? `<div class="vfb-mini-check" aria-hidden="true"><span>☐</span> ${escapeHtml(field.label || field.fieldname)}</div>`
                        : ["Text", "Small Text", "Long Text", "Markdown", "Code", "JSON"].includes(field.fieldtype)
                        ? `<div class="vfb-mini-input vfb-mini-textarea" aria-hidden="true">${escapeHtml(field.placeholder || `${field.fieldtype} input...`)}</div>`
                        : field.fieldtype === "Select"
                        ? `<div class="vfb-mini-input vfb-mini-select" aria-hidden="true"><span>${escapeHtml((field.options || "Select option...").split("\n")[0])}</span><span>▾</span></div>`
                        : field.fieldtype === "Link" || field.fieldtype === "Dynamic Link"
                        ? `<div class="vfb-mini-input vfb-mini-select" aria-hidden="true"><span>${escapeHtml(field.options || "Linked record...")}</span><span>↗</span></div>`
                        : !["Tab Break", "Section Break", "Column Break", "Heading", "HTML", "Button", "Fold", "Spacer", "Image Display"].includes(field.fieldtype)
                        ? `<div class="vfb-mini-input" aria-hidden="true">${escapeHtml(field.placeholder || field.default || "")}</div>`
                        : ""
                    }
                  </div>
                `;
              })
              .join("");

            return `
              <div class="vfb-column" data-vfb-drop-index="${colInsertIdx}">
                <div class="vfb-column-head">
                  <span>Col ${colIdx + 1}</span>
                  ${col.field ? `<button type="button" data-vfb-delete="${col.field._uid}" title="Remove column">×</button>` : ""}
                </div>
                <div class="vfb-column-body">
                  ${itemsHtml || `<div class="vfb-drop-placeholder">Choose a field below or drop here</div>`}
                  <div class="vfb-quick-add">
                    <select data-vfb-quick-add="${colInsertIdx}" aria-label="Add field to column ${colIdx + 1}">
                      <option value="">+ Add field...</option>
                      ${DATA_FIELD_TYPES.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("")}
                    </select>
                  </div>
                </div>
              </div>
            `;
          })
          .join("");

        return `
          <section class="vfb-section ${sec.field && sec.field._uid === state.selectedUid ? "is-selected" : ""}">
            <header class="vfb-section-head">
              <div class="vfb-section-title" ${sec.field ? `data-vfb-select-uid="${sec.field._uid}"` : ""}>
                <span class="vfb-dot" aria-hidden="true"></span>
                <strong ${sec.field ? `data-vfb-inline-edit="${sec.field._uid}"` : ""}>${escapeHtml(sec.label)}</strong>
              </div>
              <div class="vfb-section-actions">
                <button type="button" data-vfb-add-col="${lastSecEnd}" title="Add column">+ Col</button>
                ${sec.field ? `<button type="button" data-vfb-delete="${sec.field._uid}" title="Remove section">×</button>` : ""}
              </div>
            </header>
            <div class="vfb-columns-grid" style="grid-template-columns: repeat(${Math.min(colCount, 4)}, minmax(0, 1fr));">
              ${colsHtml}
            </div>
          </section>
        `;
      })
      .join("");

    return `
      ${tabStripHtml}
      <div class="vfb-canvas-sections">
        ${sectionsHtml}
        <button type="button" class="vfb-add-section-btn" data-vfb-add-section>+ Add section</button>
      </div>
    `;
  }

  const RESERVED_FIELDNAMES = new Set([
    "id", "owner", "created_at", "created_by", "modified_at",
    "modified_by", "revision", "lifecycle_state", "docstatus", "is_archived",
    "parent_id", "parent_doctype", "parent_field", "idx",
  ]);
  const AUTO_FIELDNAME_RE = /^new_[a-z0-9_]+$/;
  const slugifyFieldname = (label) =>
    String(label || "")
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "_")
      .replace(/^_+|_+$/g, "")
      .replace(/^(\d)/, "f_$1");

  function renderInspector() {
    const sidebarActions = `
      <div class="vfb-sidebar-actions" style="display:flex;gap:6px;padding:8px 12px;border-block-end:1px solid var(--gx-border,#e5e7eb);background:var(--gx-surface-alt,#f8fafc);">
        <button type="button" class="btn btn-secondary vfb-btn-sm" data-vfb-add-tab style="flex:1;justify-content:center;">+ Add Tab</button>
        <button type="button" class="btn btn-secondary vfb-btn-sm" data-vfb-add-section style="flex:1;justify-content:center;">+ Section</button>
      </div>
    `;
    const field = state.fields.find((f) => f._uid === state.selectedUid);
    if (!field) {
      return `
        ${sidebarActions}
        <div class="vfb-inspector-empty">
          <strong>Field inspector</strong>
          <p>Click any Tab, Section, or Field on the canvas to edit its properties live.</p>
          <p class="vfb-tip">Tip: Use <strong>+ Add Tab</strong> above or click <strong>+ Add field...</strong> inside any column.</p>
        </div>
      `;
    }
    const isLayout = ["Tab Break", "Section Break", "Column Break"].includes(field.fieldtype);
    const ft = field.fieldtype;
    const fnameLower = (field.fieldname || "").trim().toLowerCase();
    const isReserved = !isLayout && RESERVED_FIELDNAMES.has(fnameLower);
    const isBusinessName = !isLayout && fnameLower === "name";
    const nameTypeInvalid = isBusinessName && ft !== "Data";
    const showLength = ["Data", "Link", "Dynamic Link", "Password", "Select", "Read Only", "Attach", "Attach Image", "Int", "Float", "Currency", "Percent"].includes(ft);
    const showPrecision = ["Float", "Currency", "Percent"].includes(ft);
    const showTranslatable = ["Data", "Select", "Text", "Small Text", "Text Editor"].includes(ft);
    const showIgnoreUserPerms = ["Link", "Dynamic Link", "Table MultiSelect"].includes(ft);
    const showLinkFilters = ["Link", "Dynamic Link"].includes(ft);
    const showBulkEdit = ft === "Table";
    const showGlobalSearch = ["Data", "Select", "Table", "Text", "Text Editor", "Link", "Small Text", "Long Text", "Read Only"].includes(ft);
    const showQuickEntry = !["Tab Break", "Table"].includes(ft);
    return `
      ${sidebarActions}
      <div class="vfb-inspector-head">
        <div>
          <span class="vfb-eyebrow">${escapeHtml(field.fieldtype)}</span>
          <strong>${escapeHtml(field.label || field.fieldname)}</strong>
        </div>
        <button type="button" class="vfb-insp-del" data-vfb-delete="${field._uid}" title="Remove">Delete</button>
      </div>
      <div class="vfb-inspector-search-wrap">
        <input type="search" class="vfb-search" data-vfb-insp-search placeholder="Search properties..." autocomplete="off" />
      </div>
      <div class="vfb-inspector-body">
        <label class="vfb-prop">
          <span>Label</span>
          <input type="text" data-vfb-prop="label" value="${escapeHtml(field.label)}" />
        </label>
        <label class="vfb-prop">
          <span>Fieldname</span>
          <input type="text" data-vfb-prop="fieldname" value="${escapeHtml(field.fieldname)}" />
          <small data-vfb-reserved-warn style="color:#b91c1c;font-weight:600;${isReserved ? "" : "display:none;"}">⚠ Reserved system name — choose a different fieldname.</small>
          <small data-vfb-name-note style="color:${nameTypeInvalid ? "#b91c1c;font-weight:600" : "#1d4ed8;font-weight:500"};${isBusinessName ? "" : "display:none;"}">${nameTypeInvalid ? "⚠ Business identity field 'name' must have fieldtype Data (non-sensitive)." : "ℹ Business identity field (must stay Data and non-sensitive)."}</small>
        </label>
        <label class="vfb-prop">
          <span>Field type</span>
          <select data-vfb-prop="fieldtype">
            ${ALL_FIELD_TYPES.map((t) => `<option value="${escapeHtml(t)}" ${t === field.fieldtype ? "selected" : ""}>${escapeHtml(t)}</option>`).join("")}
          </select>
        </label>
        ${
          !isLayout
            ? `
          ${
            OPTIONS_TYPES.has(ft)
              ? `<label class="vfb-prop"><span>Options ${ft === "Link" ? "(Target DocType)" : "(one per line)"}</span><textarea rows="3" data-vfb-prop="options">${escapeHtml(field.options)}</textarea></label>`
              : ""
          }
          ${
            showLinkFilters
              ? `<label class="vfb-prop"><span>Link Filters (JSON)</span><input type="text" data-vfb-prop="link_filters" value="${escapeHtml(field.link_filters)}" placeholder='e.g. {"enabled": 1}' /></label>`
              : ""
          }
          ${
            ft === "Link" || ft === "Dynamic Link"
              ? `<label class="vfb-prop"><span>Relation Target (DocType)</span><input type="text" data-vfb-prop="relation_target" value="${escapeHtml(field.relation_target)}" placeholder="Target DocType" /></label>`
              : ""
          }
          ${
            ft === "Dynamic Link"
              ? `<label class="vfb-prop"><span>Dynamic Link Source Field</span><input type="text" data-vfb-prop="dynamic_link_source" value="${escapeHtml(field.dynamic_link_source)}" placeholder="e.g. ref_doctype" /></label>`
              : ""
          }
          ${
            CHILD_TYPES.has(ft)
              ? `<label class="vfb-prop"><span>Child DocType</span><input type="text" data-vfb-prop="child_doctype" value="${escapeHtml(field.child_doctype)}" /></label>`
              : ""
          }
          ${
            showLength
              ? `<label class="vfb-prop"><span>Length</span><input type="number" min="0" data-vfb-prop="length" value="${escapeHtml(field.length)}" placeholder="Max characters / width" /></label>`
              : ""
          }
          ${
            showPrecision
              ? `<label class="vfb-prop"><span>Precision</span><input type="number" min="0" max="18" data-vfb-prop="precision" value="${escapeHtml(field.precision)}" placeholder="Total digits" /></label>
                 <label class="vfb-prop"><span>Scale</span><input type="number" min="0" max="9" data-vfb-prop="scale" value="${escapeHtml(field.scale)}" placeholder="Decimal places" /></label>`
              : ""
          }
          <label class="vfb-prop">
            <span>Default value</span>
            <input type="text" data-vfb-prop="default" value="${escapeHtml(field.default)}" />
          </label>
          <label class="vfb-prop">
            <span>Description</span>
            <textarea rows="2" data-vfb-prop="description">${escapeHtml(field.description)}</textarea>
          </label>
          <label class="vfb-prop">
            <span>Help Text</span>
            <input type="text" data-vfb-prop="help_text" value="${escapeHtml(field.help_text)}" placeholder="Extended guidance text" />
          </label>
          <div class="vfb-prop-checks">
            <label><input type="checkbox" data-vfb-prop="required" ${field.required ? "checked" : ""} /> Required</label>
            <label><input type="checkbox" data-vfb-prop="nullable" ${field.nullable !== false ? "checked" : ""} /> Nullable</label>
            <label><input type="checkbox" data-vfb-prop="unique" ${field.unique ? "checked" : ""} /> Unique</label>
            <label><input type="checkbox" data-vfb-prop="indexed" ${field.indexed ? "checked" : ""} /> Indexed</label>
            <label><input type="checkbox" data-vfb-prop="immutable" ${field.immutable ? "checked" : ""} /> Immutable</label>
            <label><input type="checkbox" data-vfb-prop="read_only" ${field.read_only ? "checked" : ""} /> Read Only</label>
            <label><input type="checkbox" data-vfb-prop="hidden" ${field.hidden ? "checked" : ""} /> Hidden</label>
            <label><input type="checkbox" data-vfb-prop="bold" ${field.bold ? "checked" : ""} /> Bold</label>
            <label><input type="checkbox" data-vfb-prop="in_list_view" ${field.in_list_view ? "checked" : ""} /> In List View</label>
            <label><input type="checkbox" data-vfb-prop="in_standard_filter" ${field.in_standard_filter ? "checked" : ""} /> Standard Filter</label>
            <label><input type="checkbox" data-vfb-prop="filterable" ${field.filterable ? "checked" : ""} /> Filterable</label>
            <label><input type="checkbox" data-vfb-prop="searchable" ${field.searchable ? "checked" : ""} /> Searchable</label>
            <label><input type="checkbox" data-vfb-prop="sortable" ${field.sortable ? "checked" : ""} /> Sortable</label>
            ${showGlobalSearch ? `<label><input type="checkbox" data-vfb-prop="in_global_search" ${field.in_global_search ? "checked" : ""} /> Global Search</label>` : ""}
            ${showQuickEntry ? `<label><input type="checkbox" data-vfb-prop="allow_in_quick_entry" ${field.allow_in_quick_entry ? "checked" : ""} /> Quick Entry</label>` : ""}
            ${showTranslatable ? `<label><input type="checkbox" data-vfb-prop="translatable" ${field.translatable ? "checked" : ""} /> Translatable</label>` : ""}
            ${showIgnoreUserPerms ? `<label><input type="checkbox" data-vfb-prop="ignore_user_permissions" ${field.ignore_user_permissions ? "checked" : ""} /> Ignore User Perms</label>` : ""}
            ${showBulkEdit ? `<label><input type="checkbox" data-vfb-prop="allow_bulk_edit" ${field.allow_bulk_edit ? "checked" : ""} /> Allow Bulk Edit</label>` : ""}
            <label><input type="checkbox" data-vfb-prop="set_only_once" ${field.set_only_once ? "checked" : ""} /> Set Only Once</label>
            <label><input type="checkbox" data-vfb-prop="no_copy" ${field.no_copy ? "checked" : ""} /> No Copy</label>
            <label><input type="checkbox" data-vfb-prop="print_hide" ${field.print_hide ? "checked" : ""} /> Print Hide</label>
            <label><input type="checkbox" data-vfb-prop="report_hide" ${field.report_hide ? "checked" : ""} /> Report Hide</label>
            <label><input type="checkbox" data-vfb-prop="allow_on_submit" ${field.allow_on_submit ? "checked" : ""} /> Allow on Submit</label>
          </div>
          <details class="gx-df-group" style="margin-block:6px;" open>
            <summary style="cursor:pointer;font-size:11.5px;font-weight:700;">API Exposure (Per-Field)</summary>
            <div class="vfb-prop-checks" style="padding-block-start:6px;">
              <label><input type="checkbox" data-vfb-prop="api_get" ${field.api_get !== false ? "checked" : ""} /> GET</label>
              <label><input type="checkbox" data-vfb-prop="api_list" ${field.api_list !== false ? "checked" : ""} /> LIST</label>
              <label><input type="checkbox" data-vfb-prop="api_post" ${field.api_post !== false ? "checked" : ""} /> POST</label>
              <label><input type="checkbox" data-vfb-prop="api_patch" ${field.api_patch !== false ? "checked" : ""} /> PATCH/PUT</label>
              <label><input type="checkbox" data-vfb-prop="api_export" ${field.api_export !== false ? "checked" : ""} /> EXPORT</label>
              <label><input type="checkbox" data-vfb-prop="api_import" ${field.api_import !== false ? "checked" : ""} /> IMPORT</label>
            </div>
          </details>
          <details class="gx-df-group" style="margin-block:6px;">
            <summary style="cursor:pointer;font-size:11.5px;font-weight:700;">Security &amp; Permissions</summary>
            <div style="display:grid;gap:6px;padding-block-start:6px;">
              <label><input type="checkbox" data-vfb-prop="sensitive" ${field.sensitive ? "checked" : ""} /> Sensitive (hide from API/export)</label>
              <label class="vfb-prop"><span>Permission Level</span>
                <select data-vfb-prop="permission_level">
                  <option value="read" ${field.permission_level === "read" || !field.permission_level ? "selected" : ""}>read</option>
                  <option value="write" ${field.permission_level === "write" ? "selected" : ""}>write</option>
                  <option value="admin" ${field.permission_level === "admin" ? "selected" : ""}>admin</option>
                </select>
              </label>
              <label class="vfb-prop"><span>Masking Policy</span><input type="text" data-vfb-prop="masking_policy" value="${escapeHtml(field.masking_policy)}" placeholder="partial / email / phone / full" /></label>
            </div>
          </details>
          <details class="gx-df-group" style="margin-block:6px;">
            <summary style="cursor:pointer;font-size:11.5px;font-weight:700;">Layout &amp; Conditions</summary>
            <div style="display:grid;gap:6px;padding-block-start:6px;">
              <label class="vfb-prop"><span>Width</span><input type="text" data-vfb-prop="width" value="${escapeHtml(field.width)}" placeholder="e.g. 120px / 50%" /></label>
              <label class="vfb-prop"><span>Columns</span><input type="number" min="1" max="12" data-vfb-prop="columns" value="${escapeHtml(field.columns)}" /></label>
              <label class="vfb-prop"><span>Visible When</span><input type="text" data-vfb-prop="visible_when" value="${escapeHtml(field.visible_when)}" /></label>
              <label class="vfb-prop"><span>Required When</span><input type="text" data-vfb-prop="required_when" value="${escapeHtml(field.required_when)}" /></label>
              <label class="vfb-prop"><span>Read Only When</span><input type="text" data-vfb-prop="read_only_when" value="${escapeHtml(field.read_only_when)}" /></label>
            </div>
          </details>
          <label class="vfb-prop">
            <span>Placeholder</span>
            <input type="text" data-vfb-prop="placeholder" value="${escapeHtml(field.placeholder)}" placeholder="Hint text shown in input" />
          </label>
          <label class="vfb-prop">
            <span>Fetch From (link.field)</span>
            <input type="text" data-vfb-prop="fetch_from" value="${escapeHtml(field.fetch_from)}" placeholder="e.g. customer.email" />
          </label>
          <div class="vfb-prop-checks">
            <label><input type="checkbox" data-vfb-prop="fetch_if_empty" ${field.fetch_if_empty ? "checked" : ""} /> Fetch if Empty</label>
          </div>
          <label class="vfb-prop">
            <span>Depends On (display)</span>
            <input type="text" data-vfb-prop="depends_on" value="${escapeHtml(field.depends_on)}" placeholder="e.g. status == 'Approved'" />
          </label>
          <label class="vfb-prop">
            <span>Mandatory Depends On</span>
            <input type="text" data-vfb-prop="mandatory_depends_on" value="${escapeHtml(field.mandatory_depends_on)}" placeholder="e.g. type == 'Credit'" />
          </label>
          <label class="vfb-prop">
            <span>Read Only Depends On</span>
            <input type="text" data-vfb-prop="read_only_depends_on" value="${escapeHtml(field.read_only_depends_on)}" placeholder="e.g. docstatus == '1'" />
          </label>
        `
            : `<p class="vfb-tip">Layout controls shape tabs, sections, and columns without creating database columns.</p>`
        }
      </div>
    `;
  }

  function render() {
    const paletteBody = root.querySelector("[data-vfb-palette-body]");
    const canvasBody = root.querySelector("[data-vfb-canvas-body]");
    const inspectorBody = root.querySelector("[data-vfb-inspector-body]");
    if (!paletteBody || !canvasBody || !inspectorBody) return;
    const tabs = buildTree();
    paletteBody.innerHTML = renderPalette();
    canvasBody.innerHTML = renderCanvas(tabs);
    inspectorBody.innerHTML = renderInspector();
    updateUndoButton();
    const countBadge = root.querySelector("[data-vfb-field-count]");
    if (countBadge) {
      const nonLayout = state.fields.filter(
        (f) => !["Tab Break", "Section Break", "Column Break"].includes(f.fieldtype),
      ).length;
      countBadge.textContent = `${nonLayout} fields`;
    }
  }

  // Event wiring
  root.querySelector("[data-vfb-search]")?.addEventListener("input", (event) => {
    state.search = event.target.value;
    const paletteBody = root.querySelector("[data-vfb-palette-body]");
    if (paletteBody) paletteBody.innerHTML = renderPalette();
  });

  // Inline canvas "+ Add field..." dropdown (no dragging needed)
  root.addEventListener("change", (event) => {
    const sel = event.target.closest("[data-vfb-quick-add]");
    if (!sel || !sel.value) return;
    const idx = Number.parseInt(sel.dataset.vfbQuickAdd, 10);
    const newField = createFieldObject(sel.value);
    insertFieldAt(newField, Number.isFinite(idx) ? idx : state.fields.length);
  });

  // Inspector "Search properties..." live filter
  root.addEventListener("input", (event) => {
    const inspSearch = event.target.closest("[data-vfb-insp-search]");
    if (!inspSearch) return;
    const q = (inspSearch.value || "").toLowerCase().trim();
    const body = root.querySelector(".vfb-inspector-body");
    if (!body) return;
    body.querySelectorAll("label.vfb-prop, .vfb-prop-checks label").forEach((el) => {
      const txt = (el.textContent || "").toLowerCase();
      el.style.display = !q || txt.includes(q) ? "" : "none";
    });
  });

  root.querySelector("[data-vfb-undo]")?.addEventListener("click", performUndo);
  root.querySelector("[data-vfb-redo]")?.addEventListener("click", performRedo);

  document.addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    const target = event.target;
    if (target && /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName)) return;
    const formPanel = document.getElementById("builder-panel-form");
    if (!formPanel || formPanel.hidden) return;
    const key = event.key.toLowerCase();
    if (key === "z" && event.shiftKey) {
      event.preventDefault();
      performRedo();
    } else if (key === "z") {
      event.preventDefault();
      performUndo();
    } else if (key === "y") {
      event.preventDefault();
      performRedo();
    }
  });

  root.querySelector("[data-vfb-sync]")?.addEventListener("click", () => {
    loadFromGrid();
    render();
  });

  root.addEventListener("click", (event) => {
    const delBtn = event.target.closest("[data-vfb-delete]");
    if (delBtn) {
      event.stopPropagation();
      deleteField(delBtn.dataset.vfbDelete);
      return;
    }
    const dupBtn = event.target.closest("[data-vfb-dup]");
    if (dupBtn) {
      event.stopPropagation();
      duplicateField(dupBtn.dataset.vfbDup);
      return;
    }
    const palItem = event.target.closest("[data-vfb-palette-type]");
    if (palItem) {
      const newField = createFieldObject(palItem.dataset.vfbPaletteType);
      insertFieldAt(newField, state.fields.length);
      return;
    }
    const tabBtn = event.target.closest("[data-vfb-tab-idx]");
    if (tabBtn) {
      state.activeTabIdx = Number.parseInt(tabBtn.dataset.vfbTabIdx, 10) || 0;
      if (tabBtn.dataset.vfbSelectUid) state.selectedUid = tabBtn.dataset.vfbSelectUid;
      render();
      return;
    }
    if (event.target.closest("[data-vfb-add-tab]")) {
      const f = createFieldObject("Tab Break");
      insertFieldAt(f, state.fields.length);
      state.activeTabIdx = buildTree().length - 1;
      render();
      return;
    }
    if (event.target.closest("[data-vfb-add-section]")) {
      const f = createFieldObject("Section Break");
      insertFieldAt(f, state.fields.length);
      return;
    }
    const addColBtn = event.target.closest("[data-vfb-add-col]");
    if (addColBtn) {
      const idx = Number.parseInt(addColBtn.dataset.vfbAddCol, 10);
      insertFieldAt(createFieldObject("Column Break"), Number.isFinite(idx) ? idx : state.fields.length);
      return;
    }
    const fieldCard = event.target.closest("[data-vfb-field-uid]");
    if (fieldCard) {
      state.selectedUid = fieldCard.dataset.vfbFieldUid;
      render();
      return;
    }
    const selEl = event.target.closest("[data-vfb-select-uid]");
    if (selEl && selEl.dataset.vfbSelectUid) {
      state.selectedUid = selEl.dataset.vfbSelectUid;
      render();
    }
  });

  // Inline label editing (double-click)
  root.addEventListener("dblclick", (event) => {
    const editable = event.target.closest("[data-vfb-inline-edit]");
    if (!editable) return;
    const uid = editable.dataset.vfbInlineEdit;
    const field = state.fields.find((f) => f._uid === uid);
    if (!field) return;
    event.stopPropagation();
    const input = document.createElement("input");
    input.type = "text";
    input.value = field.label || "";
    input.className = "vfb-inline-input";
    editable.replaceWith(input);
    input.focus();
    input.select();
    const commit = () => {
      const next = input.value.trim();
      if (next && next !== field.label) {
        pushUndo();
        const prevLabel = field.label;
        field.label = next;
        const curFn = String(field.fieldname || "");
        if (!["Tab Break", "Section Break", "Column Break"].includes(field.fieldtype)
            && (!curFn || AUTO_FIELDNAME_RE.test(curFn) || curFn === slugifyFieldname(prevLabel))) {
          const nextFn = slugifyFieldname(next);
          if (nextFn) field.fieldname = nextFn;
        }
        syncToGrid();
      }
      render();
    };
    input.addEventListener("blur", commit, { once: true });
    input.addEventListener("keydown", (ke) => {
      if (ke.key === "Enter") {
        ke.preventDefault();
        input.blur();
      } else if (ke.key === "Escape") {
        render();
      }
    });
  });

  // Inspector live editing
  root.addEventListener("input", (event) => {
    const propEl = event.target.closest("[data-vfb-prop]");
    if (!propEl) return;
    const field = state.fields.find((f) => f._uid === state.selectedUid);
    if (!field) return;
    const key = propEl.dataset.vfbProp;
    const prevValue = field[key];
    field[key] = propEl.type === "checkbox" ? propEl.checked : propEl.value;
    if (key === "label" && !["Tab Break", "Section Break", "Column Break"].includes(field.fieldtype)) {
      const curFn = String(field.fieldname || "");
      if (!curFn || AUTO_FIELDNAME_RE.test(curFn) || curFn === slugifyFieldname(prevValue)) {
        const nextFn = slugifyFieldname(field.label);
        if (nextFn) {
          field.fieldname = nextFn;
          const fnInput = root.querySelector('[data-vfb-prop="fieldname"]');
          if (fnInput) fnInput.value = nextFn;
        }
      }
    }
    syncToGrid();
    // Re-render canvas only on label/checkbox/type change so input keeps focus
    if (propEl.type === "checkbox" || key === "fieldtype") {
      const focusKey = key;
      render();
      const restored = root.querySelector(`[data-vfb-prop="${focusKey}"]`);
      if (restored) restored.focus();
    } else {
      const canvasBody = root.querySelector("[data-vfb-canvas-body]");
      if (canvasBody) canvasBody.innerHTML = renderCanvas(buildTree());
      const inspTitle = root.querySelector(".vfb-inspector-head strong");
      if (inspTitle && key === "label") inspTitle.textContent = field.label || field.fieldname;
      const fnLower = (field.fieldname || "").trim().toLowerCase();
      const isLayout = ["Tab Break", "Section Break", "Column Break"].includes(field.fieldtype);
      const warnEl = root.querySelector("[data-vfb-reserved-warn]");
      if (warnEl) warnEl.style.display = (!isLayout && RESERVED_FIELDNAMES.has(fnLower)) ? "" : "none";
      const noteEl = root.querySelector("[data-vfb-name-note]");
      if (noteEl) {
        const isName = !isLayout && fnLower === "name";
        const badType = isName && field.fieldtype !== "Data";
        noteEl.style.display = isName ? "" : "none";
        noteEl.style.color = badType ? "#b91c1c" : "#1d4ed8";
        noteEl.style.fontWeight = badType ? "600" : "500";
        noteEl.textContent = badType
          ? "⚠ Business identity field 'name' must have fieldtype Data (non-sensitive)."
          : "ℹ Business identity field (must stay Data and non-sensitive).";
      }
    }
  });

  // HTML5 Drag & Drop
  root.addEventListener("dragstart", (event) => {
    const palItem = event.target.closest("[data-vfb-palette-type]");
    if (palItem) {
      state.dragSource = { kind: "palette", fieldtype: palItem.dataset.vfbPaletteType };
      event.dataTransfer.effectAllowed = "copy";
      event.dataTransfer.setData("text/plain", palItem.dataset.vfbPaletteType);
      return;
    }
    const card = event.target.closest("[data-vfb-field-uid]");
    if (card) {
      state.dragSource = { kind: "field", uid: card.dataset.vfbFieldUid };
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", card.dataset.vfbFieldUid);
      card.classList.add("is-dragging");
    }
  });

  root.addEventListener("dragend", () => {
    state.dragSource = null;
    root.querySelectorAll(".is-dragging, .is-drop-over").forEach((el) => {
      el.classList.remove("is-dragging", "is-drop-over");
    });
  });

  root.addEventListener("dragover", (event) => {
    const card = event.target.closest("[data-vfb-field-uid]");
    const col = event.target.closest("[data-vfb-drop-index]");
    if (!card && !col) return;
    event.preventDefault();
    root.querySelectorAll(".is-drop-over").forEach((el) => el.classList.remove("is-drop-over"));
    (card || col).classList.add("is-drop-over");
  });

  root.addEventListener("drop", (event) => {
    const card = event.target.closest("[data-vfb-field-uid]");
    const col = event.target.closest("[data-vfb-drop-index]");
    if (!state.dragSource || (!card && !col)) return;
    event.preventDefault();
    const targetIndex = card
      ? Number.parseInt(card.dataset.vfbFieldIndex, 10)
      : Number.parseInt(col.dataset.vfbDropIndex, 10);
    if (state.dragSource.kind === "palette") {
      insertFieldAt(createFieldObject(state.dragSource.fieldtype), targetIndex);
    } else if (state.dragSource.kind === "field") {
      moveFieldTo(state.dragSource.uid, targetIndex);
    }
    state.dragSource = null;
  });

  // Sync automatically whenever user opens the Form tab
  document.getElementById("builder-tab-form")?.addEventListener("click", () => {
    loadFromGrid();
    render();
  });

  // Initial load
  loadFromGrid();
  render();
})();
