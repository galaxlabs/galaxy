/** Galaxy progressive list-view: search, column picker, bulk select, saved filters. */
(() => {
  "use strict";

  const normalize = value => (value || "").toLocaleLowerCase().trim();

  document.querySelectorAll("[data-list-view]").forEach(view => {
    const search = view.querySelector("[data-list-search]");
    const rows = [...view.querySelectorAll("[data-list-row]")];
    const count = view.querySelector("[data-list-count]");
    const noResults = view.querySelector("[data-list-no-results]");
    const storageKey = `gx_list_${window.location.pathname}`;

    const filterRows = () => {
      const query = search ? normalize(search.value) : "";
      let visible = 0;
      rows.forEach(row => {
        const matches = !query || normalize(row.dataset.searchValue || row.textContent).includes(query);
        row.hidden = !matches;
        if (matches) visible += 1;
      });
      if (count) count.textContent = String(visible);
      if (noResults) noResults.hidden = visible !== 0 || rows.length === 0;
    };

    if (search) {
      search.addEventListener("input", filterRows);
      document.addEventListener("keydown", event => {
        if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
        const target = event.target;
        if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) return;
        event.preventDefault();
        search.focus();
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

    // 2. Bulk Select + Action Bar
    const selectAll = view.querySelector("[data-bulk-select-all]");
    const rowChecks = [...view.querySelectorAll("[data-bulk-row-check]")];
    const bulkBar = view.querySelector("[data-bulk-bar]");
    const bulkCount = view.querySelector("[data-bulk-count]");
    const bulkClear = view.querySelector("[data-bulk-clear]");
    const updateBulk = () => {
      const selected = rowChecks.filter(cb => cb.checked).length;
      if (bulkCount) bulkCount.textContent = String(selected);
      if (bulkBar) bulkBar.hidden = selected === 0;
      if (selectAll) selectAll.checked = rowChecks.length > 0 && selected === rowChecks.length;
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
          chip.className = "rounded-full border border-slate-300 bg-white px-2.5 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-100";
          chip.textContent = term;
          chip.title = "Apply saved filter (double-click to remove)";
          chip.addEventListener("click", () => {
            search.value = term;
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
  });
})();
