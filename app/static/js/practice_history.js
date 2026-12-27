/* US-30: render the student's own practice history. Server values use textContent. */
(function () {
  "use strict";

  var API = "/api/practice/history";
  var STRIP_MAX = 10;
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

  // "Sun 20 Dec 2026, 18:40" in the viewer's own time zone
  function formatTime(iso) {
    if (!iso) return "";
    var date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
    if (Number.isNaN(date.getTime())) return iso;
    if (window.CodeExamLocalTime) return window.CodeExamLocalTime.format(date, false);
    return date.toLocaleString();
  }

  function resultTag(attempt) {
    var passed = attempt.tests_passed || 0;
    if (attempt.status === "error") return element("span", "tag tag-err", "Error");
    if (attempt.tests_total === null || attempt.tests_total === undefined) {
      return element("span", "tag tag-info", "Being graded");
    }
    if (attempt.passed) return element("span", "tag tag-ok", "Passed");
    if (passed > 0) return element("span", "tag tag-warn", "Partial");
    return element("span", "tag tag-err", "Wrong answer");
  }

  function renderSummary(summary) {
    var attempts = summary.attempts || 0;
    var rate = Number(summary.pass_rate) || 0;
    document.getElementById("summaryAttempts").textContent = attempts;
    document.getElementById("summaryPassed").textContent = summary.passed || 0;
    document.getElementById("summaryRate").textContent = Math.round(rate);
    document.getElementById("summaryRateUnit").textContent = "%";
    document.getElementById("summaryMeterFill").style.setProperty("--v", rate + "%");
    document.getElementById("summaryMeter").setAttribute("aria-label",
      (summary.passed || 0) + " of " + attempts + " attempts fully passed");
    document.getElementById("historySummary").hidden = attempts === 0;
  }

  function testsCell(attempt) {
    var row = element("span", "strip-row");
    var total = attempt.tests_total || 0;
    var passed = attempt.tests_passed || 0;
    if (total && total <= STRIP_MAX) {
      var strip = element("span", "strip");
      strip.setAttribute("role", "img");
      strip.setAttribute("aria-label", passed + " of " + total + " passed");
      for (var i = 0; i < total; i += 1) strip.appendChild(element("i", i < passed ? "p" : "f"));
      row.appendChild(strip);
    } else if (total) {
      row.appendChild(element("span", "small", passed + " of " + total));
    }
    row.appendChild(resultTag(attempt));
    if (attempt.is_late) row.appendChild(element("span", "tag tag-warn", "Late"));
    return row;
  }

  function cell(label, content) {
    var td = element("td");
    td.dataset.label = label;
    if (typeof content === "string") td.textContent = content;
    else td.appendChild(content);
    return td;
  }

  function renderRow(attempt) {
    var row = element("tr");
    var first = element("td", "first");
    var link = element("a", "title", attempt.question_title);
    link.href = attempt.homework_id
      ? "/homework/" + attempt.homework_id
      : "/practice/" + attempt.question_id;
    first.appendChild(link);
    if (attempt.homework_id) first.appendChild(element("span", "sub", "Homework"));
    // #49: open a row to read the code that was submitted
    if (attempt.code) {
      var details = element("details", "history-code");
      details.appendChild(element("summary", null, "Show the code you sent"));
      var pre = element("pre");
      pre.appendChild(element("code", null, attempt.code));
      details.appendChild(pre);
      first.appendChild(details);
    }
    row.appendChild(first);

    row.appendChild(cell("Topic", attempt.topic || "General"));
    row.appendChild(cell("Tests", testsCell(attempt)));
    row.appendChild(cell("Attempted", formatTime(attempt.attempted_at)));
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
