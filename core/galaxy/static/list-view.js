/** Galaxy progressive list-view: search, column picker, bulk actions, saved filters, pagination. */
(() => {
  "use strict";

  const normalize = value => (value || "").toLocaleLowerCase().trim();

  document.querySelectorAll("[data-list-view]").forEach(view => {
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
