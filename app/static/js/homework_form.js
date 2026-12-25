// Homework form: the teacher types the due time in their own time zone; the server stores UTC.
(function () {
  "use strict";
  const form = document.getElementById("homeworkForm");
  const local = document.getElementById("homeworkDue");
  const utc = document.getElementById("homeworkDueUtc");
  if (!form || !local || !utc) return;

  const pad = (n) => String(n).padStart(2, "0");

  // Fill the visible field from the stored UTC value ("2026-12-26T17:00:00Z").
  if (utc.value) {
    const text = /Z$|[+-]\d\d:\d\d$/.test(utc.value) ? utc.value : utc.value + "Z";
    const when = new Date(text);
    if (!Number.isNaN(when.getTime())) {
      local.value = `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}` +
        `T${pad(when.getHours())}:${pad(when.getMinutes())}`;
    }
  }

  form.addEventListener("submit", () => {
    // A datetime-local value without a zone is read as local time by Date.
    const when = local.value ? new Date(local.value) : null;
    utc.value = when && !Number.isNaN(when.getTime()) ? when.toISOString() : "";
  });
})();
