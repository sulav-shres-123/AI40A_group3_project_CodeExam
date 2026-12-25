/* US-30: practice bank filters and table. Every server value is set with textContent. */
(function () {
  "use strict";

  var API = "/api/practice/questions";
  var DIFFICULTIES = ["Easy", "Medium", "Hard"];
  var STRIP_MAX = 10;

  var topicSelect = document.getElementById("topicFilter");
  var difficultySelect = document.getElementById("difficultyFilter");
  var clearButton = document.getElementById("clearFilters");
  var emptyClear = document.getElementById("bankEmptyClear");
  var loading = document.getElementById("bankLoading");
  var errorBox = document.getElementById("bankError");
  var errorText = document.getElementById("bankErrorText");
  var empty = document.getElementById("bankEmpty");
  var emptyTitle = document.getElementById("bankEmptyTitle");
  var emptyText = document.getElementById("bankEmptyText");
  var list = document.getElementById("practiceList");

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function setOptions(select, values, allLabel) {
    var current = select.value;
    var fragment = document.createDocumentFragment();
    fragment.appendChild(element("option", null, allLabel)).value = "";
    values.forEach(function (value) {
      var option = element("option", null, value);
      option.value = value;
      fragment.appendChild(option);
    });
    select.replaceChildren(fragment);
    select.value = values.indexOf(current) >= 0 ? current : "";
  }

  function hasFilters() {
    return Boolean(topicSelect.value || difficultySelect.value);
  }

  function syncClearButton() {
    clearButton.disabled = !hasFilters();
  }

  /* The best attempt as one cell per test (passed / failed), then a short word. */
  function bestCell(best) {
    if (!best || !best.total) return element("span", "muted", "Not tried");
    var row = element("span", "strip-row");
    if (best.total <= STRIP_MAX) {
      var strip = element("span", "strip");
      strip.setAttribute("role", "img");
      strip.setAttribute("aria-label", best.passed + " of " + best.total + " tests");
      for (var i = 0; i < best.total; i += 1) {
        strip.appendChild(element("i", i < best.passed ? "p" : "f"));
      }
      row.appendChild(strip);
    }
    row.appendChild(element("span", "small",
      best.passed === best.total ? "Passed" : best.passed + " of " + best.total));
    return row;
  }

  function cell(label, content) {
    var td = element("td");
    td.dataset.label = label;
    if (typeof content === "string") td.textContent = content;
    else td.appendChild(content);
    return td;
  }

  function renderRow(question) {
    var tr = element("tr");
    tr.dataset.difficulty = question.difficulty.toLowerCase();

    var first = element("td", "first");
    first.appendChild(element("span", "title", question.title));
    tr.appendChild(first);
    tr.appendChild(cell("Chapter", question.topic || "General"));
    tr.appendChild(cell("Difficulty", question.difficulty));
    tr.appendChild(cell("Your best", bestCell(question.best)));

    var actions = element("td", "cell-actions");
    var link = element("a", "btn btn-sm", question.completed ? "Practice again" : "Open");
    link.href = "/practice/" + question.id;
    link.setAttribute("aria-label", (question.completed ? "Practice again: " : "Open ") + question.title);
    actions.appendChild(link);
    tr.appendChild(actions);
    return tr;
  }

  function renderTable(questions) {
    var table = element("table", "stack-table");
    var head = element("tr");
    ["Question", "Chapter", "Difficulty", "Your best"].forEach(function (label) {
      head.appendChild(element("th", null, label));
    });
    var actionHead = element("th");
    actionHead.appendChild(element("span", "sr-only", "Action"));
    head.appendChild(actionHead);
    table.appendChild(element("thead")).appendChild(head);

    var body = element("tbody");
    questions.forEach(function (question) {
      body.appendChild(renderRow(question));
    });
    table.appendChild(body);
    list.appendChild(table);
  }

  function render(questions) {
    list.replaceChildren();
    if (!questions.length) {
      var filtered = hasFilters();
      emptyTitle.textContent = filtered
        ? "No practice questions match these filters."
        : "No practice questions are available yet.";
      emptyText.textContent = filtered
        ? "Try another chapter or difficulty."
        : "Questions your teachers approve for practice will appear here.";
      emptyClear.hidden = !filtered;
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    renderTable(questions);
  }

  function queryString() {
    var params = new URLSearchParams();
    if (topicSelect.value) params.set("topic", topicSelect.value);
    if (difficultySelect.value) params.set("difficulty", difficultySelect.value);
    var text = params.toString();
    return text ? "?" + text : "";
  }

  function getJson(url, fallback) {
    return fetch(url, {
      headers: { "Accept": "application/json" },
      credentials: "same-origin"
    }).then(function (response) {
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return null;
      }
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || fallback);
        return body;
      });
    });
  }

  function load() {
    syncClearButton();
    errorBox.hidden = true;
    empty.hidden = true;
    loading.hidden = false;
    list.replaceChildren();

    getJson(API + queryString(), "Could not load practice questions.").then(function (body) {
      if (!body) return;
      loading.hidden = true;
      setOptions(topicSelect, body.topics || [], "All chapters");
      setOptions(difficultySelect, body.difficulties || DIFFICULTIES, "Any");
      syncClearButton();
      render(body.questions || []);
    }).catch(function (err) {
      loading.hidden = true;
      errorBox.hidden = false;
      errorText.textContent = err.message || "Could not load practice questions.";
    });
  }

  /* The page lists the sets already; this keeps each "Done" mark current. */
  function loadSets() {
    var section = document.getElementById("practiceSetsSection");
    if (!section) return;
    var setsList = document.getElementById("practiceSetsList");
    var setsError = document.getElementById("practiceSetsError");

    getJson("/api/practice/sets", "Could not load practice sets.").then(function (body) {
      if (!body) return;
      setsError.hidden = true;
      (body.sets || []).forEach(function (practiceSet) {
        var row = setsList.querySelector('[data-set-id="' + Number(practiceSet.id) + '"]');
        if (!row) return;
        var count = practiceSet.question_count || 0;
        var allDone = count > 0 && practiceSet.completed_count >= count;
        row.querySelector("[data-set-done]").hidden = !allDone;
        row.querySelector("a.btn").textContent = allDone ? "Practice again" : "Open set";
      });
    }).catch(function (err) {
      setsError.textContent = err.message || "Could not load practice sets.";
      setsError.hidden = false;
    });
  }

  function clearFilters() {
    topicSelect.value = "";
    difficultySelect.value = "";
    load();
  }

  topicSelect.addEventListener("change", load);
  difficultySelect.addEventListener("change", load);
  clearButton.addEventListener("click", clearFilters);
  emptyClear.addEventListener("click", clearFilters);
  document.getElementById("practiceFilters").addEventListener("submit", function (event) {
    event.preventDefault();
    load();
  });

  setOptions(difficultySelect, DIFFICULTIES, "Any");
  load();
  loadSets();
})();
