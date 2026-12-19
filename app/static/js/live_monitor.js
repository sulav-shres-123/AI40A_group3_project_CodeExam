// US-27: teacher live monitor. Polls /api/exams/<id>/monitor every few seconds and
// renders every assigned student. Flags are signals, not evidence of cheating.
(function () {
  "use strict";

  const root = document.getElementById("monitorRoot");
  if (!root) return;

  const $ = (id) => document.getElementById(id);
  const EXAM_ID = root.dataset.examId;
  const API_URL = "/api/exams/" + encodeURIComponent(EXAM_ID) + "/monitor";
  const POLL_INTERVAL_MS = 5000;

  const STATUS_LABELS = {
    active: "Active",
    submitted: "Submitted",
    expired: "Expired",
    not_started: "Not started"
  };
  const FLAG_LABELS = {
    tab_blur: "Tab switch / window blur",
    fullscreen_exit: "Full-screen exit",
    paste_attempt: "Paste attempt",
    reconnect: "Reconnect"
  };

  let students = [];
  let flagSort = null;        // null (server order), "desc" or "asc"
  const expanded = new Set(); // student ids whose flag breakdown is open
  let hasLoaded = false;
  let loading = false;

  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[ch]));

  function formatSeconds(value) {
    const total = Math.max(0, Math.floor(Number(value) || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    const mm = String(minutes).padStart(2, "0");
    const ss = String(seconds).padStart(2, "0");
    return hours > 0 ? hours + ":" + mm + ":" + ss : mm + ":" + ss;
  }

  function statusLabel(status) {
    return STATUS_LABELS[status] || status || "Not started";
  }

  function sortedStudents() {
    const list = students.slice();
    if (flagSort === "desc") {
      list.sort((a, b) => (Number(b.flag_count) - Number(a.flag_count))
        || String(a.name).localeCompare(String(b.name))
        || (Number(a.student_id) - Number(b.student_id)));
    } else if (flagSort === "asc") {
      list.sort((a, b) => (Number(a.flag_count) - Number(b.flag_count))
        || String(a.name).localeCompare(String(b.name))
        || (Number(a.student_id) - Number(b.student_id)));
    }
    return list;
  }

  function flagBreakdown(student) {
    const entries = Object.entries(student.flags_by_type || {});
    if (!entries.length) return '<span class="muted">No flags recorded</span>';
    return entries.map(([type, count]) =>
      '<span class="flag-chip"><span>' + esc(FLAG_LABELS[type] || type.replace(/_/g, " "))
      + '</span><strong>' + Number(count) + "</strong></span>"
    ).join("");
  }

  function renderSummary() {
    const flagged = students.filter((s) => Number(s.flag_count) > 0).length;
    const active = students.filter((s) => s.status === "active").length;
    const notStarted = students.filter((s) => (s.status || "not_started") === "not_started").length;
    const submitted = students.filter((s) => s.status === "submitted").length;
    $("monitorSummary").innerHTML =
      '<span class="summary-chip"><strong>' + students.length + "</strong>assigned</span>" +
      '<span class="summary-chip"><strong>' + active + "</strong>active</span>" +
      '<span class="summary-chip"><strong>' + notStarted + "</strong>not started</span>" +
      '<span class="summary-chip"><strong>' + submitted + "</strong>submitted</span>" +
      '<span class="summary-chip' + (flagged ? " is-flagged" : "") + '"><strong>'
      + flagged + "</strong>flagged</span>";
  }

  function renderRows() {
    const body = $("monitorRows");
    if (!students.length) {
      body.innerHTML = '<tr><td colspan="5" class="monitor-empty">No students are assigned to this exam.</td></tr>';
      return;
    }
    const html = [];
    sortedStudents().forEach((student) => {
      const id = Number(student.student_id);
      const status = student.status || "not_started";
      const flagCount = Number(student.flag_count) || 0;
      const isOpen = expanded.has(id);
      const rowClass = [
        status === "not_started" ? "is-not-started" : "",
        flagCount > 0 ? "has-flags" : ""
      ].filter(Boolean).join(" ");
      const flagCell = flagCount > 0
        ? '<button type="button" class="flag-count-btn" data-act="flags" data-student-id="' + id
          + '" aria-expanded="' + (isOpen ? "true" : "false")
          + '" aria-label="Show flag breakdown for ' + esc(student.name) + '">'
          + flagCount + " flag" + (flagCount === 1 ? "" : "s")
          + ' <span class="caret" aria-hidden="true">' + (isOpen ? "▾" : "▸") + "</span></button>"
        : '<span class="flag-zero">0</span>';

      html.push(
        '<tr class="' + rowClass + '" data-student-id="' + id + '">' +
        '<td><div class="student-name">' + esc(student.name)
        + (status === "not_started" ? '<span class="not-started-tag">Not started</span>' : "")
        + '</div><div class="student-email">' + esc(student.email) + "</div></td>" +
        '<td><span class="status-pill is-' + esc(status) + '">' + esc(statusLabel(status)) + "</span></td>" +
        "<td>" + (Number(student.questions_submitted) || 0) + " / "
        + (Number(student.questions_total) || 0) + "</td>" +
        '<td class="time-left' + (status === "active" ? "" : " is-idle") + '">'
        + (status === "active" ? formatSeconds(student.seconds_left) : "—") + "</td>" +
        "<td>" + flagCell + "</td>" +
        "</tr>"
      );

      if (isOpen && flagCount > 0) {
        html.push(
          '<tr class="breakdown-row"><td colspan="5"><div class="flag-breakdown" data-breakdown-for="'
          + id + '"><span class="breakdown-title">Flags by event type</span><div class="flag-chips">'
          + flagBreakdown(student) + "</div></div></td></tr>"
        );
      }
    });
    body.innerHTML = html.join("");
  }

  function renderSortState() {
    const header = $("flagHeader");
    const icon = $("sortIcon");
    if (flagSort === "desc") {
      header.setAttribute("aria-sort", "descending");
      icon.textContent = "↓";
    } else if (flagSort === "asc") {
      header.setAttribute("aria-sort", "ascending");
      icon.textContent = "↑";
    } else {
      header.setAttribute("aria-sort", "none");
      icon.textContent = "↕";
    }
  }

  function updateExamMeta(data) {
    const exam = data.exam || {};
    const bits = [];
    if (exam.question_count != null) {
      const count = Number(exam.question_count);
      bits.push(count + " question" + (count === 1 ? "" : "s"));
    }
    if (exam.status) bits.push(String(exam.status));
    $("monitorSubtitle").textContent = (exam.title || $("monitorSubtitle").textContent)
      + " · live student progress and integrity signals"
      + (bits.length ? " · " + bits.join(" · ") : "");
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    try {
      const response = await fetch(API_URL, {
        credentials: "same-origin",
        cache: "no-store",
        headers: { "Accept": "application/json" }
      });
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return;
      }
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.message || "Could not load the live monitor.");

      students = Array.isArray(data.students) ? data.students : [];
      hasLoaded = true;
      updateExamMeta(data);
      renderSummary();
      renderRows();
      renderSortState();
      $("monitorError").hidden = true;
      $("monitorError").textContent = "";
      $("lastUpdated").textContent = "Updated " + new Date().toLocaleTimeString()
        + " · refreshes every " + Math.round(POLL_INTERVAL_MS / 1000) + "s";
    } catch (error) {
      $("monitorError").textContent = error.message || "Could not load the live monitor.";
      $("monitorError").hidden = false;
      if (!hasLoaded) {
        $("monitorRows").innerHTML =
          '<tr><td colspan="5" class="monitor-empty">Could not load students.</td></tr>';
      }
    } finally {
      loading = false;
    }
  }

  $("monitorRows").addEventListener("click", (event) => {
    const button = event.target.closest('[data-act="flags"]');
    if (!button) return;
    const id = Number(button.dataset.studentId);
    if (expanded.has(id)) expanded.delete(id);
    else expanded.add(id);
    renderRows();
  });

  $("sortFlags").addEventListener("click", () => {
    flagSort = flagSort === "desc" ? "asc" : "desc";
    renderSortState();
    renderRows();
  });

  const examSwitcher = $("examSwitcher");
  if (examSwitcher) {
    examSwitcher.addEventListener("change", () => {
      if (examSwitcher.value) window.location.href = examSwitcher.value;
    });
  }

  $("refreshBtn").addEventListener("click", () => refresh());
  renderSortState();
  refresh();
  setInterval(refresh, POLL_INTERVAL_MS);
})();
