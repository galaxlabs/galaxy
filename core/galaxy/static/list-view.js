/** Galaxy progressive list-view: search, column picker, bulk actions, saved filters, pagination. */
(() => {
  "use strict";

  const normalize = value => (value || "").toLocaleLowerCase().trim();

  function initListViews(scope) {
    (scope || document).querySelectorAll("[data-list-view]").forEach(view => {
      if (view.dataset.gxListInit === "1") return;
      view.dataset.gxListInit = "1";
    const search = view.querySelector("[data-list-search]");
    const rows = [...view.querySelectorAll("[data-list-row]")];
    const count = view.querySelector("[data-list-count]");
    const noResults = view.querySelector("[data-list-no-results]");
    const storageKey = `gx_list_${window.location.pathname}`;

    let pageSize = 20;
    let visibleLimit = pageSize;
    const pageButtons = [...view.querySelectorAll("[data-page-size]")];
    const loadMoreBtn = view.querySelector("[data-load-more]");

    const filterRows = () => {
      const query = search ? normalize(search.value) : "";
      let matched = 0;
      let shown = 0;
      rows.forEach(row => {
        const matches = !query || normalize(row.dataset.searchValue || row.textContent).includes(query);
        if (matches) {
          matched += 1;
          const withinLimit = matched <= visibleLimit;
          row.hidden = !withinLimit;
          if (withinLimit) shown += 1;
        } else {
          row.hidden = true;
        }
      });
      if (count) count.textContent = String(shown);
      if (noResults) noResults.hidden = matched !== 0 || rows.length === 0;
      if (loadMoreBtn) {
        const remaining = matched - shown;
        loadMoreBtn.hidden = remaining <= 0;
        if (remaining > 0) loadMoreBtn.textContent = `Load More (${remaining} left)`;
      }
      pageButtons.forEach(btn => {
        btn.classList.toggle("is-active", Number(btn.dataset.pageSize) === pageSize);
      });
    };

    if (search) {
      search.addEventListener("input", () => {
        visibleLimit = pageSize;
        filterRows();
      });
      document.addEventListener("keydown", event => {
        if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
        const target = event.target;
        if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) return;
        event.preventDefault();
        search.focus();
      });
    }

    pageButtons.forEach(btn => {
      btn.addEventListener("click", () => {
        pageSize = Number(btn.dataset.pageSize) || 20;
        visibleLimit = pageSize;
        filterRows();
      });
    });
    if (loadMoreBtn) {
      loadMoreBtn.addEventListener("click", () => {
        visibleLimit += pageSize;
        filterRows();
      });
    }

    // 1. Column Picker (persisted per DocType route)
    const colToggles = [...view.querySelectorAll("[data-col-toggle]")];
    if (colToggles.length > 0) {
      const colPrefKey = `${storageKey}_hidden_cols`;
      const loadHidden = () => {
        try { return new Set(JSON.parse(localStorage.getItem(colPrefKey) || "[]")); }
        catch { return new Set(); }
      };
      const saveHidden = set => {
        try { localStorage.setItem(colPrefKey, JSON.stringify([...set])); } catch {}
      };
      const applyHidden = hidden => {
        view.querySelectorAll("[data-col-key]").forEach(cell => {
          cell.hidden = hidden.has(cell.dataset.colKey);
        });
        colToggles.forEach(cb => { cb.checked = !hidden.has(cb.dataset.colToggle); });
      };
      const hidden = loadHidden();
      applyHidden(hidden);
      colToggles.forEach(cb => {
        cb.addEventListener("change", () => {
          if (cb.checked) hidden.delete(cb.dataset.colToggle);
          else hidden.add(cb.dataset.colToggle);
          saveHidden(hidden);
          applyHidden(hidden);
        });
      });
    }

    // 2. Bulk Select + Actions Menu
    const selectAll = view.querySelector("[data-bulk-select-all]");
    const rowChecks = [...view.querySelectorAll("[data-bulk-row-check]")];
    const bulkBar = view.querySelector("[data-bulk-bar]");
    const bulkCount = view.querySelector("[data-bulk-count]");
    const bulkClear = view.querySelector("[data-bulk-clear]");
    const copyIdsBtn = view.querySelector("[data-bulk-copy-ids]");
    const exportCsvBtn = view.querySelector("[data-bulk-export-csv]");

    const getSelectedChecks = () => rowChecks.filter(cb => cb.checked);
    const updateBulk = () => {
      const selected = getSelectedChecks().length;
      if (bulkCount) bulkCount.textContent = String(selected);
      if (bulkBar) bulkBar.hidden = selected === 0;
      if (selectAll) {
        const visibleChecks = rowChecks.filter(cb => !cb.closest("[data-list-row]")?.hidden);
        selectAll.checked = visibleChecks.length > 0 && visibleChecks.every(cb => cb.checked);
      }
    };
    if (selectAll) {
      selectAll.addEventListener("change", () => {
        rowChecks.forEach(cb => {
          const row = cb.closest("[data-list-row]");
          if (row && !row.hidden) cb.checked = selectAll.checked;
        });
        updateBulk();
      });
    }
    rowChecks.forEach(cb => cb.addEventListener("change", updateBulk));
    if (bulkClear) {
      bulkClear.addEventListener("click", () => {
        rowChecks.forEach(cb => { cb.checked = false; });
        updateBulk();
      });
    }
    if (copyIdsBtn) {
      copyIdsBtn.addEventListener("click", () => {
        const ids = getSelectedChecks().map(cb => cb.value).join("\n");
        if (ids && navigator.clipboard) navigator.clipboard.writeText(ids).catch(() => {});
        copyIdsBtn.closest("details")?.removeAttribute("open");
      });
    }
    if (exportCsvBtn) {
      exportCsvBtn.addEventListener("click", () => {
        const selectedRows = getSelectedChecks().map(cb => cb.closest("tr")).filter(Boolean);
        const headers = [...view.querySelectorAll("thead th[data-col-key]")].map(th => th.textContent.trim());
        const lines = [headers.map(h => `"${h.replace(/"/g, '""')}"`).join(",")];
        selectedRows.forEach(tr => {
          const vals = [...tr.querySelectorAll("td[data-col-key]")].map(td => `"${td.textContent.replace(/\s+/g, " ").trim().replace(/"/g, '""')}"`);
          lines.push(vals.join(","));
        });
        const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "galaxy-export.csv";
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        exportCsvBtn.closest("details")?.removeAttribute("open");
      });
    }

    // 3. Saved Filters (localStorage chips)
    const saveFilterBtn = view.querySelector("[data-save-filter]");
    const filterList = view.querySelector("[data-saved-filters]");
    if (saveFilterBtn && filterList && search) {
      const filterPrefKey = `${storageKey}_saved_filters`;
      const loadFilters = () => {
        try { return JSON.parse(localStorage.getItem(filterPrefKey) || "[]"); }
        catch { return []; }
      };
      const saveFilters = items => {
        try { localStorage.setItem(filterPrefKey, JSON.stringify(items.slice(0, 8))); } catch {}
      };
      const renderChips = () => {
        const items = loadFilters();
        filterList.innerHTML = "";
        items.forEach((term, idx) => {
          const chip = document.createElement("button");
          chip.type = "button";
          chip.className = "gx-filter-chip";
          chip.textContent = term;
          chip.title = "Apply saved filter (double-click to remove)";
          chip.addEventListener("click", () => {
            search.value = term;
            visibleLimit = pageSize;
            filterRows();
          });
          chip.addEventListener("dblclick", () => {
            const next = loadFilters().filter((_, i) => i !== idx);
            saveFilters(next);
            renderChips();
          });
          filterList.appendChild(chip);
        });
      };
      saveFilterBtn.addEventListener("click", () => {
        const term = search.value.trim();
        if (!term) return;
        const items = loadFilters().filter(t => t !== term);
        items.unshift(term);
        saveFilters(items);
        renderChips();
      });
      renderChips();
    }

    filterRows();

    // 4. Column Resize & Drag-and-Drop Reorder (persisted per DocType route, RTL-safe)
    const table = view.querySelector("table.gx-interactive-table, table.record-list-table");
    if (table) {
      const widthPrefKey = `${storageKey}_col_widths`;
      const orderPrefKey = `${storageKey}_col_order`;
      const headerRow = table.querySelector("thead tr");
      const tbodyRows = () => [...table.querySelectorAll("tbody tr")];
      const getHeaderCells = () => (headerRow ? [...headerRow.querySelectorAll("th[data-col-key]")] : []);

      const loadJson = (key, fallback) => {
        try { return JSON.parse(localStorage.getItem(key) || "null") ?? fallback; }
        catch { return fallback; }
      };
      const saveJson = (key, val) => {
        try { localStorage.setItem(key, JSON.stringify(val)); } catch {}
      };

      const applyWidths = widths => {
        getHeaderCells().forEach(th => {
          const w = widths[th.dataset.colKey];
          if (w && Number.isFinite(Number(w))) {
            th.style.width = `${Math.max(80, Math.min(640, Number(w)))}px`;
            th.style.minWidth = `${Math.max(80, Math.min(640, Number(w)))}px`;
          }
        });
      };

      const moveColumnBefore = (srcKey, targetKey) => {
        if (!headerRow || !srcKey || !targetKey || srcKey === targetKey) return;
        const srcTh = headerRow.querySelector(`th[data-col-key="${CSS.escape(srcKey)}"]`);
        const targetTh = headerRow.querySelector(`th[data-col-key="${CSS.escape(targetKey)}"]`);
        if (!srcTh || !targetTh) return;
        headerRow.insertBefore(srcTh, targetTh);
        tbodyRows().forEach(tr => {
          const srcTd = tr.querySelector(`td[data-col-key="${CSS.escape(srcKey)}"]`);
          const targetTd = tr.querySelector(`td[data-col-key="${CSS.escape(targetKey)}"]`);
          if (srcTd && targetTd) tr.insertBefore(srcTd, targetTd);
        });
      };

      const applyOrder = order => {
        if (!Array.isArray(order) || order.length === 0 || !headerRow) return;
        const existing = getHeaderCells().map(th => th.dataset.colKey);
        const tail = existing.filter(k => !order.includes(k));
        const finalOrder = [...order.filter(k => existing.includes(k)), ...tail];
        const anchor = headerRow.querySelector("th.list-actions, th:last-child:not([data-col-key])");
        finalOrder.forEach(key => {
          const th = headerRow.querySelector(`th[data-col-key="${CSS.escape(key)}"]`);
          if (th) headerRow.insertBefore(th, anchor || null);
        });
        tbodyRows().forEach(tr => {
          const rowAnchor = tr.querySelector("td.list-actions, td:last-child:not([data-col-key])");
          finalOrder.forEach(key => {
            const td = tr.querySelector(`td[data-col-key="${CSS.escape(key)}"]`);
            if (td) tr.insertBefore(td, rowAnchor || null);
          });
        });
      };

      const widths = loadJson(widthPrefKey, {});
      applyOrder(loadJson(orderPrefKey, []));
      applyWidths(widths);

      let draggedKey = null;
      getHeaderCells().forEach(th => {
        const key = th.dataset.colKey;
        th.classList.add("gx-col-draggable");
        th.setAttribute("draggable", "true");
        th.title = "Drag header to reorder column · Drag edge to resize";

        // Drag-to-reorder
        th.addEventListener("dragstart", event => {
          if (event.target && event.target.classList && event.target.classList.contains("gx-col-resizer")) {
            event.preventDefault();
            return;
          }
          draggedKey = key;
          th.classList.add("is-col-dragging");
          if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
            event.dataTransfer.setData("text/plain", key);
          }
        });
        th.addEventListener("dragover", event => {
          if (!draggedKey || draggedKey === key) return;
          event.preventDefault();
          th.classList.add("is-col-drop-target");
        });
        th.addEventListener("dragleave", () => th.classList.remove("is-col-drop-target"));
        th.addEventListener("drop", event => {
          event.preventDefault();
          th.classList.remove("is-col-drop-target");
          const srcKey = draggedKey || (event.dataTransfer ? event.dataTransfer.getData("text/plain") : "");
          if (srcKey && srcKey !== key) {
            moveColumnBefore(srcKey, key);
            saveJson(orderPrefKey, getHeaderCells().map(el => el.dataset.colKey));
          }
        });
        th.addEventListener("dragend", () => {
          draggedKey = null;
          getHeaderCells().forEach(el => {
            el.classList.remove("is-col-dragging", "is-col-drop-target");
          });
        });

        // Drag edge to resize (RTL-aware delta)
        if (!th.querySelector(".gx-col-resizer")) {
          const handle = document.createElement("span");
          handle.className = "gx-col-resizer";
          handle.setAttribute("aria-hidden", "true");
          handle.addEventListener("pointerdown", event => {
            event.preventDefault();
            event.stopPropagation();
            const isRtl = document.documentElement.getAttribute("dir") === "rtl";
            const startX = event.clientX;
            const startWidth = th.getBoundingClientRect().width;
            const onMove = moveEvent => {
              const delta = isRtl ? (startX - moveEvent.clientX) : (moveEvent.clientX - startX);
              const next = Math.max(80, Math.min(640, Math.round(startWidth + delta)));
              th.style.width = `${next}px`;
              th.style.minWidth = `${next}px`;
              widths[key] = next;
            };
            const onUp = () => {
              document.removeEventListener("pointermove", onMove);
              document.removeEventListener("pointerup", onUp);
              saveJson(widthPrefKey, widths);
            };
            document.addEventListener("pointermove", onMove);
            document.addEventListener("pointerup", onUp);
          });
          th.appendChild(handle);
        }
      });

      view.querySelectorAll("[data-reset-cols]").forEach(btn => {
        btn.addEventListener("click", () => {
          try {
            localStorage.removeItem(widthPrefKey);
            localStorage.removeItem(orderPrefKey);
            localStorage.removeItem(`${storageKey}_hidden_cols`);
          } catch {}
          window.location.reload();
        });
      });
    }
  });
  }

  initListViews(document);
  document.addEventListener("htmx:afterSwap", event => {
    const target = (event && event.detail && event.detail.target) || document;
    initListViews(target.parentElement || document);
  });
  document.addEventListener("htmx:load", event => {
    const elt = (event && event.detail && event.detail.elt) || document;
    initListViews(elt.parentElement || document);
  });

  // CSP-safe list actions (moved from inline script blocked by strict CSP)
  document.querySelectorAll("[data-print-page]").forEach(btn => {
    btn.addEventListener("click", () => {
      btn.closest("details")?.removeAttribute("open");
      window.print();
    });
  });
  document.querySelectorAll("[data-reload-page]").forEach(btn => {
    btn.addEventListener("click", () => window.location.reload());
  });
  const kanbanDlg = document.getElementById("gx-kanban-dialog");
  if (kanbanDlg) {
    document.querySelectorAll("[data-open-kanban-dialog]").forEach(btn => {
      btn.addEventListener("click", () => {
        btn.closest("details")?.removeAttribute("open");
        if (typeof kanbanDlg.showModal === "function") kanbanDlg.showModal();
        else kanbanDlg.setAttribute("open", "");
      });
    });
    kanbanDlg.querySelectorAll("[data-close-kanban-dialog]").forEach(btn => {
      btn.addEventListener("click", () => {
        if (typeof kanbanDlg.close === "function") kanbanDlg.close();
        else kanbanDlg.removeAttribute("open");
      });
    });
    kanbanDlg.addEventListener("click", e => {
      if (e.target === kanbanDlg && typeof kanbanDlg.close === "function") kanbanDlg.close();
    });
  }
})();
