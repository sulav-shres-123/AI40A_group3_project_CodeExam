// Shows server (UTC) times in the viewer's own time zone, written the way every page writes dates:
// "Tue 22 Dec 2026, 12:41", or "Tue 22 Dec, 12:41" with data-format="short".
// The server writes <time class="local-time" datetime="...Z">2026-12-22 03:46 UTC</time>
// (app/services/timefmt.py); this rewrites the text and keeps the UTC value as the tooltip.
(function () {
  "use strict";

  function format(when, short) {
    const parts = new Intl.DateTimeFormat("en-GB", {
      weekday: "short", day: "numeric", month: "short", year: short ? undefined : "numeric",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23"
    }).formatToParts(when);
    const get = (type) => (parts.find((p) => p.type === type) || {}).value || "";
    return get("weekday") + " " + get("day") + " " + get("month") + (short ? "" : " " + get("year")) +
      ", " + get("hour") + ":" + get("minute");
  }

  function convert(root) {
    (root || document).querySelectorAll("time.local-time[datetime]").forEach((node) => {
      const when = new Date(node.getAttribute("datetime"));
      if (Number.isNaN(when.getTime())) return;
      if (!node.title) node.title = node.textContent.trim();
      node.textContent = format(when, node.dataset.format === "short");
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => convert());
  } else {
    convert();
  }
  window.CodeExamLocalTime = { convert: convert, format: format };
})();
