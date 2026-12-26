/** Galaxy progressive list-view filtering. */
(() => {
  "use strict";

  const normalize = value => (value || "").toLocaleLowerCase().trim();

  document.querySelectorAll("[data-list-view]").forEach(view => {
    const search = view.querySelector("[data-list-search]");
    const rows = [...view.querySelectorAll("[data-list-row]")];
    const count = view.querySelector("[data-list-count]");
    const noResults = view.querySelector("[data-list-no-results]");
    if (!search) return;

    const filterRows = () => {
      const query = normalize(search.value);
      let visible = 0;
      rows.forEach(row => {
        const matches = !query || normalize(row.dataset.searchValue || row.textContent).includes(query);
        row.hidden = !matches;
        if (matches) visible += 1;
      });
      if (count) count.textContent = String(visible);
      if (noResults) noResults.hidden = visible !== 0 || rows.length === 0;
    };

    search.addEventListener("input", filterRows);
    document.addEventListener("keydown", event => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target;
      if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement || target instanceof HTMLSelectElement) return;
      event.preventDefault();
      search.focus();
    });
  });
})();
