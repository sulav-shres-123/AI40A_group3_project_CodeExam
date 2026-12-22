/* US-30: render the student's own practice history. Server values use textContent. */
(function () {
  "use strict";

  var API = "/api/practice/history";
  var loading = document.getElementById("historyLoading");
  var errorBox = document.getElementById("historyError");
  var empty = document.getElementById("historyEmpty");
  var tableWrap = document.getElementById("historyTableWrap");
  var rows = document.getElementById("historyRows");

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function formatTime(iso) {
    if (!iso) return "—";
    var date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
    if (Number.isNaN(date.getTime())) return iso;
    return new Intl.DateTimeFormat("en-GB", {
      day: "numeric", month: "short", year: "numeric",
      hour: "2-digit", minute: "2-digit", timeZone: "Asia/Kathmandu"
    }).format(date);
  }

  function resultPill(attempt) {
    if (attempt.status === "error") return element("span", "history-pill is-error", "Error");
    return attempt.passed
      ? element("span", "history-pill is-passed", "Passed")
      : element("span", "history-pill is-failed", "Not passed");
  }

  function renderSummary(summary) {
    document.getElementById("summaryAttempts").textContent = summary.attempts;
    document.getElementById("summaryPassed").textContent = summary.passed;
    document.getElementById("summaryRate").textContent = summary.pass_rate.toFixed(1);
    document.getElementById("summaryRateUnit").textContent = "%";
  }

  function renderRow(attempt) {
    var row = element("tr");

    var questionCell = element("td");
    var link = element("a", null, attempt.question_title);
    link.href = attempt.homework_id
      ? "/homework/" + attempt.homework_id
      : "/practice/" + attempt.question_id;
    questionCell.appendChild(link);
    row.appendChild(questionCell);

    row.appendChild(element("td", null, attempt.topic));
    var difficulty = element("td");
    difficulty.appendChild(element("span", "history-pill is-" +
      attempt.difficulty.toLowerCase(), attempt.difficulty));
    row.appendChild(difficulty);

    var result = element("td");
    result.appendChild(resultPill(attempt));
    if (attempt.is_late) {
      result.appendChild(element("span", "history-pill is-late", "Late"));
    }
    row.appendChild(result);

    var tests = attempt.tests_total === null
      ? "—"
      : (attempt.tests_passed === null ? "—" : attempt.tests_passed) + " / " + attempt.tests_total;
    row.appendChild(element("td", null, tests));
    row.appendChild(element("td", null, formatTime(attempt.attempted_at)));
    return row;
  }

  function render(body) {
    renderSummary(body.summary || { attempts: 0, passed: 0, pass_rate: 0 });
    var attempts = body.attempts || [];
    if (!attempts.length) {
      empty.hidden = false;
      tableWrap.hidden = true;
      return;
    }
    rows.replaceChildren();
    attempts.forEach(function (attempt) { rows.appendChild(renderRow(attempt)); });
    tableWrap.hidden = false;
  }

  async function load() {
    try {
      var response = await fetch(API, {
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=/practice/history";
        return;
      }
      if (!response.ok) throw new Error(body.message || "Could not load your practice history.");
      render(body);
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.hidden = false;
    } finally {
      loading.hidden = true;
    }
  }

  load();
})();
