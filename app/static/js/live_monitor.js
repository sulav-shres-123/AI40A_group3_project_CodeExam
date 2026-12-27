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
    active: "In progress",
    submitted: "Submitted",
    expired: "Time is up",
    not_started: "Not started"
  };
  const STATUS_TAGS = {
    active: "tag tag-info",
    submitted: "tag tag-ok",
    expired: "tag tag-warn",
    not_started: "tag"
  };
  const FLAG_LABELS = {
    tab_blur: "Tab switch / window blur",
    fullscreen_exit: "Full-screen exit",
    paste_attempt: "Paste attempt",
    reconnect: "Reconnect"
  };

  // Answers column: saved so far while writing (nothing is submitted until the end),
  // submitted once the attempt is in.
  function answersCell(student, status) {
    const total = Number(student.questions_total) || 0;
    if (status === "not_started") return '<span class="muted">None</span>';
    if (status === "active") {
      return (Number(student.questions_saved) || 0) + " / " + total
        + ' <span class="muted small">saved</span>';
    }
    return (Number(student.questions_submitted) || 0) + " / " + total
      + ' <span class="muted small">submitted</span>';
  }

  let students = [];
  let flagSort = null;        // null (server order), "desc" or "asc"
  const expanded = new Set(); // student ids whose flag breakdown is open
  const seenEvents = new Set();
  let hasLoaded = false;
  let loading = false;
  let lastGood = "";

  const esc = (value) => String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[ch]));

  const pad = (n) => String(n).padStart(2, "0");

  function clockTime(date) {
    return pad(date.getHours()) + ":" + pad(date.getMinutes()) + ":" + pad(date.getSeconds());
  }

  // The server sends naive UTC timestamps; show them in the teacher's own time.
  function eventTime(iso) {
    if (!iso) return "";
    const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
    return isNaN(date) ? "" : clockTime(date);
  }

  function formatSeconds(value) {
    const total = Math.max(0, Math.floor(Number(value) || 0));
    const hours = Math.floor(total / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    const seconds = total % 60;
    const mm = pad(minutes);
    const ss = pad(seconds);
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
      '<li><span>' + esc(FLAG_LABELS[type] || type.replace(/_/g, " "))
      + '</span><strong>' + Number(count) + "</strong></li>"
    ).join("");
  }

  function count(status) {
    return students.filter((s) => (s.status || "not_started") === status).length;
  }

  function renderSummary() {
    const total = students.length;
    const active = count("active");
    const submitted = count("submitted");
    const notStarted = count("not_started");
    $("sumActive").textContent = active;
    $("sumSubmitted").textContent = submitted;
    $("sumNotStarted").textContent = notStarted;
    const pct = (n) => (total ? (n / total) * 100 : 0).toFixed(2) + "%";
    $("meterOk").style.width = pct(submitted);
    $("meterRun").style.width = pct(active);
    $("monitorMeter").setAttribute("aria-label",
      submitted + " submitted, " + active + " in progress, " + notStarted + " not started");
  }

  function timeCell(student, status) {
    if (status === "active") {
      const left = Number(student.seconds_left) || 0;
      const text = formatSeconds(left);
      return left <= 600 ? '<span class="time-low">' + text + "</span>" : text;
    }
    if (status === "submitted") return '<span class="muted">Done</span>';
    if (status === "expired") return '<span class="muted">Time is up</span>';
    return '<span class="muted">None</span>';
  }

  function renderRows() {
    const body = $("monitorRows");
    const nobodyStarted = students.every((s) => (s.status || "not_started") === "not_started");
    $("monitorEmpty").hidden = !(hasLoaded && nobodyStarted);
    $("monitorTableWrap").hidden = hasLoaded && nobodyStarted;
    if (hasLoaded && nobodyStarted) {
      $("monitorEmptyTitle").textContent = students.length
        ? "No one has started yet" : "No students are assigned";
      $("monitorEmptyText").textContent = students.length
        ? students.length + " student" + (students.length === 1 ? " is" : "s are")
          + " assigned. Rows appear here as students press Start."
        : "Assign a class to this exam to see students here.";
      body.innerHTML = "";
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
          + '" aria-label="' + flagCount + " flag" + (flagCount === 1 ? "" : "s")
          + ", show breakdown for " + esc(student.name) + '"><strong>' + flagCount + "</strong>"
          + '<svg class="icon caret" aria-hidden="true"><use href="#i-chev-d"/></svg></button>'
        : '<span class="flag-zero">0</span>';

      html.push(
        '<tr class="' + rowClass + '" data-student-id="' + id + '">' +
        '<td class="first"><span class="title" title="' + esc(student.email) + '">' + esc(student.name)
        + "</span></td>" +
        '<td data-label="Session"><span class="' + (STATUS_TAGS[status] || "tag") + '">'
        + esc(statusLabel(status)) + "</span></td>" +
        '<td class="num" data-label="Answers">' + answersCell(student, status) + "</td>" +
        '<td class="num" data-label="Time left">' + timeCell(student, status) + "</td>" +
        '<td class="num" data-label="Flags">' + flagCell + "</td>" +
        "</tr>"
      );

      if (isOpen && flagCount > 0) {
        html.push(
          '<tr class="breakdown-row"><td colspan="5"><div class="flag-breakdown" data-breakdown-for="'
          + id + '"><span class="breakdown-title">Flags by event type</span><ul class="flag-list">'
          + flagBreakdown(student) + "</ul></div></td></tr>"
        );
      }
    });
    body.innerHTML = html.join("");
  }

  function renderFeed(events) {
    const feed = $("feed");
    const list = Array.isArray(events) ? events : [];
    const first = seenEvents.size === 0;
    feed.innerHTML = list.map((event) => {
      const fresh = !first && !seenEvents.has(event.id);
      return '<li' + (fresh ? ' class="fresh"' : "") + '><time datetime="' + esc(event.occurred_at)
        + 'Z">' + esc(eventTime(event.occurred_at)) + "</time><div><strong>"
        + esc(event.student_name) + "</strong><br>"
        + esc(FLAG_LABELS[event.event_type] || String(event.event_type || "").replace(/_/g, " "))
        + "</div></li>";
    }).join("");
    list.forEach((event) => seenEvents.add(event.id));
    $("feedEmpty").hidden = list.length > 0;
    feed.hidden = list.length === 0;
  }

  function renderSortState() {
    const header = $("flagHeader");
    header.classList.toggle("is-asc", flagSort === "asc");
    header.classList.toggle("is-sorted", flagSort !== null);
    if (flagSort === "desc") header.setAttribute("aria-sort", "descending");
    else if (flagSort === "asc") header.setAttribute("aria-sort", "ascending");
    else header.setAttribute("aria-sort", "none");
  }

  function updateExamMeta(data) {
    const exam = data.exam || {};
    if (exam.title) $("monitorSubtitle").textContent = exam.title + ". Updates every few seconds.";
  }

  function showError(message) {
    const box = $("monitorError");
    box.innerHTML = '<div class="alert alert-warn"><svg class="icon" aria-hidden="true">'
      + '<use href="#i-alert"/></svg><div>' + esc(message)
      + (lastGood ? " Showing data from " + esc(lastGood) + "." : "")
      + " Retrying in " + Math.round(POLL_INTERVAL_MS / 1000) + " seconds.</div></div>";
    box.hidden = false;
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
      if (!response.ok) throw new Error(data.message || "Couldn't refresh.");

      students = Array.isArray(data.students) ? data.students : [];
      hasLoaded = true;
      updateExamMeta(data);
      renderSummary();
      renderRows();
      renderSortState();
      renderFeed(data.recent_events);
      $("monitorError").hidden = true;
      $("monitorError").innerHTML = "";
      lastGood = clockTime(new Date());
      $("lastUpdated").textContent = lastGood;
    } catch (error) {
      showError(error.message || "Couldn't refresh.");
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
    const again = document.querySelector('[data-act="flags"][data-student-id="' + id + '"]');
    if (again) again.focus();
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
