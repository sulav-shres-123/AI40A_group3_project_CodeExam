// Results table sorting by student name or total score. The server renders every row;
// this only reorders rows already in the DOM.
(function () {
  "use strict";

  const table = document.getElementById("resultsTable");
  if (!table) return;

  const tbody = table.querySelector("#resultsRows");
  if (!tbody) return;

  const buttons = Array.from(table.querySelectorAll("button[data-sort]"));
  let sortKey = "name";
  let sortDir = "asc";

  function resultRows() {
    return Array.from(tbody.querySelectorAll("tr.result-row"));
  }

  function compare(a, b) {
    const idA = Number(a.dataset.studentId) || 0;
    const idB = Number(b.dataset.studentId) || 0;
    if (sortKey === "total") {
      const totalA = Number(a.dataset.total) || 0;
      const totalB = Number(b.dataset.total) || 0;
      if (totalA !== totalB) return totalA - totalB;
    }
    const nameA = String(a.dataset.name || "");
    const nameB = String(b.dataset.name || "");
    const byName = nameA.localeCompare(nameB, undefined, { sensitivity: "base" });
    if (byName !== 0) return byName;
    return idA - idB;
  }

  function renderSortState() {
    buttons.forEach((button) => {
      const key = button.dataset.sort;
      const header = button.closest("th");
      if (!header) return;
      if (key === sortKey) {
        header.setAttribute("aria-sort", sortDir === "asc" ? "ascending" : "descending");
        header.classList.add("is-sorted");
        header.classList.toggle("is-asc", sortDir === "asc");
      } else {
        header.setAttribute("aria-sort", "none");
        header.classList.remove("is-sorted", "is-asc");
      }
    });
  }

  function applySort() {
    const rows = resultRows();
    rows.sort((a, b) => (sortDir === "asc" ? compare(a, b) : -compare(a, b)));
    rows.forEach((row) => tbody.appendChild(row));
    renderSortState();
  }

  buttons.forEach((button) => {
    button.addEventListener("click", () => {
      const key = button.dataset.sort;
      if (sortKey === key) {
        sortDir = sortDir === "asc" ? "desc" : "asc";
      } else {
        sortKey = key;
        sortDir = key === "total" ? "desc" : "asc";
      }
      applySort();
    });
  });

  renderSortState();
})();
