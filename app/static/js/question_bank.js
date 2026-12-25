// Question Bank: filter the rows by title as the teacher types. The list itself is server-rendered.
(function () {
  "use strict";
  const search = document.getElementById("qbSearch");
  const table = document.getElementById("qbTable");
  const none = document.getElementById("qbNoMatch");
  if (!search || !table) return;
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    let shown = 0;
    table.querySelectorAll("tbody tr").forEach((row) => {
      const match = !query || (row.dataset.title || "").indexOf(query) !== -1;
      row.hidden = !match;
      if (match) shown += 1;
    });
    if (none) none.hidden = shown > 0;
  });
})();
