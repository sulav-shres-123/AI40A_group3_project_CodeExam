/* US-30: practice bank filters and cards. Every server value is set with textContent. */
(function () {
  "use strict";

  var API = "/api/practice/questions";
  var DIFFICULTIES = ["Easy", "Medium", "Hard"];

  var topicSelect = document.getElementById("topicFilter");
  var difficultySelect = document.getElementById("difficultyFilter");
  var clearButton = document.getElementById("clearFilters");
  var loading = document.getElementById("bankLoading");
  var errorBox = document.getElementById("bankError");
  var empty = document.getElementById("bankEmpty");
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

  function renderRow(question) {
    var row = element("article", "practice-row");
    var level = question.difficulty.toLowerCase();
    var done = question.completed === true;
    row.dataset.difficulty = level;
    if (done) row.classList.add("is-completed");

    var main = element("div", "practice-row-main");
    main.appendChild(element("h3", null, question.title));
    var meta = element("p", "practice-meta");
    meta.appendChild(element("span", "practice-pill is-" + level, question.difficulty));
    meta.appendChild(element("span", "practice-points", question.points + " points"));
    if (done) meta.appendChild(element("span", "practice-done", "✓ Completed"));
    main.appendChild(meta);
    row.appendChild(main);

    var link = element("a", "btn " + (done ? "btn-secondary" : "btn-primary"),
      done ? "Practice again" : "Practice");
    link.href = "/practice/" + question.id;
    row.appendChild(link);
    return row;
  }

  function renderChapters(questions) {
    var chapters = [];
    var byTopic = {};
    questions.forEach(function (question) {
      var topic = question.topic || "General";
      if (!byTopic[topic]) {
        byTopic[topic] = { title: topic, questions: [] };
        chapters.push(byTopic[topic]);
      }
      byTopic[topic].questions.push(question);
    });

    var fragment = document.createDocumentFragment();
    chapters.forEach(function (chapter) {
      var section = element("section", "practice-chapter");
      var head = element("div", "practice-chapter-head");
      head.appendChild(element("h2", null, chapter.title));
      head.appendChild(element("span", "practice-chapter-count",
        chapter.questions.length + (chapter.questions.length === 1 ? " question" : " questions")));
      section.appendChild(head);

      var rows = element("div", "practice-chapter-list");
      chapter.questions.forEach(function (question) {
        rows.appendChild(renderRow(question));
      });
      section.appendChild(rows);
      fragment.appendChild(section);
    });
    list.appendChild(fragment);
  }

  function render(questions) {
    list.replaceChildren();
    if (!questions.length) {
      empty.textContent = hasFilters()
        ? "No practice questions match these filters."
        : "No practice questions are available yet.";
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    renderChapters(questions);
  }

  function queryString() {
    var params = new URLSearchParams();
    if (topicSelect.value) params.set("topic", topicSelect.value);
    if (difficultySelect.value) params.set("difficulty", difficultySelect.value);
    var text = params.toString();
    return text ? "?" + text : "";
  }

  function load() {
    syncClearButton();
    errorBox.hidden = true;
    empty.hidden = true;
    loading.hidden = false;
    list.replaceChildren();

    fetch(API + queryString(), {
      headers: { "Accept": "application/json" },
      credentials: "same-origin"
    }).then(function (response) {
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return null;
      }
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load practice questions.");
        return body;
      });
    }).then(function (body) {
      if (!body) return;
      loading.hidden = true;
      setOptions(topicSelect, body.topics || [], "All chapters");
      setOptions(difficultySelect, body.difficulties || DIFFICULTIES, "All difficulties");
      syncClearButton();
      render(body.questions || []);
    }).catch(function (err) {
      loading.hidden = true;
      errorBox.hidden = false;
      errorBox.textContent = err.message || "Could not load practice questions.";
    });
  }

  function loadSets() {
    var section = document.getElementById("practiceSetsSection");
    if (!section) return;
    var setsList = document.getElementById("practiceSetsList");
    var setsCount = document.getElementById("practiceSetsCount");
    var setsError = document.getElementById("practiceSetsError");

    fetch("/api/practice/sets", {
      headers: { "Accept": "application/json" },
      credentials: "same-origin"
    }).then(function (response) {
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return null;
      }
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || "Could not load practice sets.");
        return body;
      });
    }).then(function (body) {
      if (!body) return;
      var sets = body.sets || [];
      setsList.replaceChildren();
      if (!sets.length) {
        section.hidden = true;
        return;
      }
      section.hidden = false;
      setsError.hidden = true;
      setsCount.textContent = sets.length + (sets.length === 1 ? " set" : " sets");
      sets.forEach(function (practiceSet) {
        var card = element("article", "practice-set-card");
        var main = element("div", "practice-set-main");
        main.appendChild(element("h3", null, practiceSet.title));
        var meta = element("p", "practice-meta");
        var count = practiceSet.question_count || 0;
        meta.appendChild(element("span", "practice-points",
          count + (count === 1 ? " question" : " questions")));
        if (practiceSet.class_id) {
          meta.appendChild(element("span", "practice-pill is-medium", "Class set"));
        }
        if (practiceSet.completed_count > 0) {
          meta.appendChild(element("span", "practice-done",
            practiceSet.completed_count + " of " + count + " completed"));
        }
        main.appendChild(meta);

        var titles = (practiceSet.questions || []).map(function (question) {
          return question.title;
        });
        if (titles.length) {
          main.appendChild(element("p", "practice-set-questions", titles.join(" · ")));
        }
        card.appendChild(main);

        var allDone = count > 0 && practiceSet.completed_count >= count;
        var link = element("a", "btn " + (allDone ? "btn-secondary" : "btn-primary"),
          allDone ? "Practice again" : "Open set");
        link.href = "/practice/sets/" + practiceSet.id;
        card.appendChild(link);
        setsList.appendChild(card);
      });
    }).catch(function (err) {
      section.hidden = false;
      setsError.textContent = err.message || "Could not load practice sets.";
      setsError.hidden = false;
    });
  }

  topicSelect.addEventListener("change", load);
  difficultySelect.addEventListener("change", load);
  clearButton.addEventListener("click", function () {
    topicSelect.value = "";
    difficultySelect.value = "";
    load();
  });
  document.getElementById("practiceFilters").addEventListener("submit", function (event) {
    event.preventDefault();
    load();
  });

  setOptions(difficultySelect, DIFFICULTIES, "All difficulties");
  load();
  loadSets();
})();
