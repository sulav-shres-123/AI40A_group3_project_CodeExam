// Audit log: filter the server-rendered rows by person, action or target as the admin types.
(function () {
  "use strict";
  const search = document.getElementById("auditSearch");
  const table = document.getElementById("auditTable");
  const none = document.getElementById("auditNoMatch");
  if (!search || !table) return;
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    let shown = 0;
    table.querySelectorAll("tbody tr").forEach((row) => {
      const match = !query || (row.dataset.search || "").indexOf(query) !== -1;
      row.hidden = !match;
      if (match) shown += 1;
    });
    if (none) none.hidden = shown > 0;
  });
})();
