// Shows server (UTC) times in the viewer's own time zone. The server writes
// <time class="local-time" datetime="...Z">2026-12-22 03:46 UTC</time> (app/services/timefmt.py);
// this rewrites the text and keeps the UTC value as the tooltip.
(function () {
  "use strict";

  function pad(n) { return String(n).padStart(2, "0"); }

  function convert(root) {
    (root || document).querySelectorAll("time.local-time[datetime]").forEach((node) => {
      const when = new Date(node.getAttribute("datetime"));
      if (Number.isNaN(when.getTime())) return;
      node.title = node.textContent.trim();
      node.textContent = when.getFullYear() + "-" + pad(when.getMonth() + 1) + "-"
        + pad(when.getDate()) + " " + pad(when.getHours()) + ":" + pad(when.getMinutes());
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => convert());
  } else {
    convert();
  }
  window.CodeExamLocalTime = { convert: convert };
})();
