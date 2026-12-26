/* US-12: the student's exam list. GET /api/student/exams returns only published exams
   assigned to the student's classes; listing never creates a session. The server decides
   each exam's state, so this page only displays it. Every value is set with textContent. */
(function () {
  "use strict";

  var EXAMS_URL = "/api/student/exams";
  var GROUPS = {
    open: ["in_progress", "open"],
    upcoming: ["upcoming"],
    finished: ["submitted", "closed"]
  };
  var ORDER = ["open", "upcoming", "finished"];

  var tabs = document.getElementById("examTabs");
  var list = document.getElementById("examList");
  var groupEmpty = document.getElementById("groupEmpty");
  var exams = [];

  // The API sends UTC ISO strings without "Z"; new Date() would read them as local time.
  function fromServer(value) {
    if (!value) return null;
    var date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : value + "Z");
    return Number.isNaN(date.getTime()) ? null : date;
  }

  // "Tue 22 Dec, 09:00", or "Tue 22 Dec" with dayOnly
  function formatTime(value, dayOnly) {
    var date = fromServer(value);
    if (!date) return "";
    var parts = new Intl.DateTimeFormat("en-GB", {
      weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit", hourCycle: "h23"
    }).formatToParts(date);
    var get = function (type) {
      return (parts.find(function (p) { return p.type === type; }) || {}).value || "";
    };
    var day = get("weekday") + " " + get("day") + " " + get("month");
    return dayOnly ? day : day + ", " + get("hour") + ":" + get("minute");
  }

  function windowText(exam) {
    var opens = exam.opens_at ? formatTime(exam.opens_at) : "Any time";
    var closes = exam.closes_at ? formatTime(exam.closes_at) : "no close time";
    return opens + " to " + closes;
  }

  // 38:12, or 1h 12m once an hour or more is left
  function timeLeft(seconds) {
    var total = Math.max(0, Math.floor(Number(seconds) || 0));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var secs = total % 60;
    var two = function (n) { return String(n).padStart(2, "0"); };
    if (hours > 0) return hours + "h " + two(minutes) + "m";
    return two(minutes) + ":" + two(secs);
  }

  function points(value) {
    var n = Number(value) || 0;
    return Number.isInteger(n) ? String(n) : n.toFixed(2);
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function classLabel(exam) {
    return (exam.classes || []).map(function (schoolClass) {
      return [schoolClass.name, schoolClass.section].filter(Boolean).join(" ");
    }).filter(Boolean).join(", ");
  }

  function status(exam) {
    var total = points(exam.total_points);
    switch (exam.state) {
      case "in_progress":
        return { tone: "tag-info", text: exam.seconds_left !== undefined
          ? "In progress, " + timeLeft(exam.seconds_left) + " left" : "In progress" };
      case "open":
        return { tone: "tag-ok", text: exam.closes_at
          ? "Open until " + formatTime(exam.closes_at) : "Open" };
      case "upcoming":
        return { tone: "", text: exam.opens_at
          ? "Opens " + formatTime(exam.opens_at, true) : "Not open yet" };
      case "submitted":
        return { tone: "tag-ok", text: exam.score === null || exam.score === undefined
          ? "Submitted, being graded" : "Submitted, " + Number(Number(exam.score).toFixed(2)) + " / " + total };
      default:
        return { tone: "", text: "Closed" };
    }
  }

  function action(exam) {
    var instructions = "/student/exams/" + exam.id + "/instructions";
    if (exam.state === "in_progress") return { text: "Resume", href: instructions, primary: true };
    if (exam.state === "open") return { text: "View instructions", href: instructions, primary: true };
    if (exam.state === "submitted") return { text: "View result", href: "/student/exams/" + exam.id + "/result", primary: false };
    return { text: "Details", href: instructions, primary: false };
  }

  function cell(label, text, className) {
    var td = element("td", className, text);
    td.dataset.label = label;
    return td;
  }

  function renderRow(exam) {
    var tr = element("tr");
    tr.dataset.state = exam.state || "";

    var first = element("td", "first");
    first.appendChild(element("span", "title", exam.title));
    var sub = [classLabel(exam), exam.question_count + (exam.question_count === 1 ? " question" : " questions"),
      points(exam.total_points) + " points"].filter(Boolean).join(", ");
    first.appendChild(element("span", "sub", sub));
    tr.appendChild(first);

    tr.appendChild(cell("Window", windowText(exam)));
    tr.appendChild(cell("Duration", exam.duration_minutes + " min", "num"));

    var state = status(exam);
    var statusCell = cell("Status");
    statusCell.appendChild(element("span", "tag" + (state.tone ? " " + state.tone : ""), state.text));
    tr.appendChild(statusCell);

    var next = action(exam);
    var actions = element("td", "cell-actions");
    var link = element("a", "btn btn-sm" + (next.primary ? " btn-primary" : ""), next.text);
    link.href = next.href;
    link.setAttribute("aria-label", next.text + ": " + exam.title);
    actions.appendChild(link);
    tr.appendChild(actions);
    return tr;
  }

  function inGroup(group) {
    var states = GROUPS[group];
    return exams.filter(function (exam) { return states.indexOf(exam.state) >= 0; })
      .sort(function (a, b) { return states.indexOf(a.state) - states.indexOf(b.state); });
  }

  function show(group) {
    tabs.querySelectorAll(".tab").forEach(function (tab) {
      var on = tab.dataset.group === group;
      tab.setAttribute("aria-selected", on ? "true" : "false");
      tab.tabIndex = on ? 0 : -1;
      if (on) list.setAttribute("aria-labelledby", tab.id);
    });

    var rows = inGroup(group);
    list.replaceChildren();
    groupEmpty.hidden = rows.length > 0;
    if (!rows.length) {
      groupEmpty.textContent = group === "open" ? "No exam is open right now."
        : group === "upcoming" ? "No exams are scheduled to open later." : "You have no finished exams yet.";
      return;
    }

    var table = element("table", "stack-table");
    var head = element("tr");
    [["Exam"], ["Window"], ["Duration", "num"], ["Status"]].forEach(function (column) {
      head.appendChild(element("th", column[1], column[0]));
    });
    var actionHead = element("th");
    actionHead.appendChild(element("span", "sr-only", "Action"));
    head.appendChild(actionHead);
    table.appendChild(element("thead")).appendChild(head);
    var body = element("tbody");
    rows.forEach(function (exam) { body.appendChild(renderRow(exam)); });
    table.appendChild(body);
    list.appendChild(table);
  }

  function setUpTabs() {
    ORDER.forEach(function (group) {
      tabs.querySelector('[data-group="' + group + '"] .count').textContent = inGroup(group).length;
    });
    var first = ORDER.filter(function (group) { return inGroup(group).length; })[0] || "open";
    tabs.hidden = false;
    show(first);
  }

  tabs.addEventListener("click", function (event) {
    var tab = event.target.closest(".tab");
    if (tab) show(tab.dataset.group);
  });
  tabs.addEventListener("keydown", function (event) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    var all = Array.prototype.slice.call(tabs.querySelectorAll(".tab"));
    var index = all.indexOf(document.activeElement);
    if (index < 0) return;
    var next = all[(index + (event.key === "ArrowRight" ? 1 : all.length - 1)) % all.length];
    next.focus();
    show(next.dataset.group);
  });

  function loadExams() {
    var loading = document.getElementById("examsLoading");
    var empty = document.getElementById("examsEmpty");
    var errorBox = document.getElementById("examsError");

    fetch(EXAMS_URL, {
      headers: { "Accept": "application/json" },
      credentials: "same-origin"
    }).then(function (response) {
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return null;
      }
      if (!response.ok) throw new Error("Request failed (" + response.status + ")");
      return response.json();
    }).then(function (body) {
      if (!body) return;
      loading.hidden = true;
      exams = body;
      if (!exams.length) {
        empty.hidden = false;
        return;
      }
      setUpTabs();
    }).catch(function (err) {
      loading.hidden = true;
      errorBox.hidden = false;
      console.warn("Exams not loaded:", err.message);
    });
  }

  loadExams();
})();
