/* US-12: the student's exam list. GET /api/student/exams returns only published exams
   assigned to the student's classes; listing never creates a session. The server decides
   each exam's state, so this page only displays it. Every value is set with textContent. */
(function () {
  "use strict";

  var EXAMS_URL = "/api/student/exams";

  var STATE_LABELS = {
    upcoming: "Not open yet",
    open: "Open",
    in_progress: "In progress",
    submitted: "Submitted",
    closed: "Closed"
  };

  // The API sends UTC ISO strings without "Z"; new Date() would read them as local time.
  function fromServer(value) {
    return value ? new Date(value + "Z") : null;
  }

  function formatTime(iso) {
    var date = fromServer(iso);
    if (!date || Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], {
      weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit"
    });
  }

  function windowText(exam) {
    var opens = exam.opens_at ? "Opens " + formatTime(exam.opens_at) : "Opens any time";
    var closes = exam.closes_at ? "Closes " + formatTime(exam.closes_at) : "No close time";
    return exam.duration_minutes + " min · " + opens + " · " + closes;
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderExam(exam) {
    var card = element("article", "card");
    card.dataset.state = exam.state || "";

    var main = element("div", "exam-main");
    main.appendChild(element("h2", null, exam.title));
    main.appendChild(element("p", "meta", windowText(exam)));
    var points = Number(exam.total_points) || 0;
    main.appendChild(element("p", "meta",
      exam.question_count + " questions · " + points + " points"));

    var side = element("div", "side");
    side.appendChild(element("span", "badge " + (exam.state || ""),
      STATE_LABELS[exam.state] || exam.state || ""));

    var link = element("a", "btn" + (exam.state === "open" ? "" : " light"),
      exam.state === "open" ? "View instructions" : "Details");
    link.href = "/student/exams/" + exam.id + "/instructions";
    side.appendChild(link);

    card.appendChild(main);
    card.appendChild(side);
    return card;
  }

  function classLabel(schoolClass) {
    if (!schoolClass || !schoolClass.name) return "Other";
    return schoolClass.name + (schoolClass.section ? " · " + schoolClass.section : "");
  }

  function renderGroups(exams) {
    var groups = [];
    var byClass = {};
    exams.forEach(function (exam) {
      var classes = (exam.classes && exam.classes.length)
        ? exam.classes : [{ id: 0, name: "Other", section: "" }];
      classes.forEach(function (schoolClass) {
        var key = schoolClass.id || 0;
        if (!byClass[key]) {
          byClass[key] = { label: classLabel(schoolClass), exams: [] };
          groups.push(byClass[key]);
        }
        byClass[key].exams.push(exam);
      });
    });

    var fragment = document.createDocumentFragment();
    groups.forEach(function (group) {
      var section = element("section", "exam-class");
      var head = element("div", "exam-class-head");
      head.appendChild(element("h2", null, group.label));
      head.appendChild(element("span", "exam-class-count",
        group.exams.length + (group.exams.length === 1 ? " exam" : " exams")));
      section.appendChild(head);

      var rows = element("div", "exam-class-list");
      group.exams.forEach(function (exam) {
        rows.appendChild(renderExam(exam));
      });
      section.appendChild(rows);
      fragment.appendChild(section);
    });
    return fragment;
  }

  function loadExams() {
    var loading = document.getElementById("examsLoading");
    var empty = document.getElementById("examsEmpty");
    var errorBox = document.getElementById("examsError");
    var list = document.getElementById("examList");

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
    }).then(function (exams) {
      if (!exams) return;
      loading.hidden = true;
      if (!exams.length) {
        empty.hidden = false;
        return;
      }
      list.replaceChildren(renderGroups(exams));
    }).catch(function (err) {
      loading.hidden = true;
      errorBox.hidden = false;
      errorBox.textContent = "Could not load your exams. Refresh the page to try again.";
      console.warn("Exams not loaded:", err.message);
    });
  }

  loadExams();
})();
