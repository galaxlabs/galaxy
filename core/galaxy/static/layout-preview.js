(() => {
  "use strict";
  const tabs = Array.from(document.querySelectorAll(".dt-tab"));
  const panels = Array.from(document.querySelectorAll(".dt-panel"));
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      tabs.forEach((t) => {
        const on = t === tab;
        t.classList.toggle("active", on);
        t.setAttribute("aria-selected", on ? "true" : "false");
      });
      panels.forEach((p) => {
        p.classList.toggle("active", p.dataset.panel === tab.dataset.tab);
      });
    });
  });
})();
