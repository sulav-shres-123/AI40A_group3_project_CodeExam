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

  function renderCard(question) {
    var card = element("article", "practice-card");
    card.appendChild(element("h2", null, question.title));

    var meta = element("p", "practice-meta");
    meta.appendChild(element("span", null, question.topic));
    var level = question.difficulty.toLowerCase();
    meta.appendChild(element("span", "practice-pill is-" + level, question.difficulty));
    card.appendChild(meta);

    card.appendChild(element("p", "practice-points", question.points + " points"));
    var link = element("a", "btn btn-primary", "Practice");
    link.href = "/practice/" + question.id;
    card.appendChild(link);
    return card;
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
    var fragment = document.createDocumentFragment();
    questions.forEach(function (question) {
      fragment.appendChild(renderCard(question));
    });
    list.appendChild(fragment);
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
      setOptions(topicSelect, body.topics || [], "All topics");
      setOptions(difficultySelect, body.difficulties || DIFFICULTIES, "All difficulties");
      syncClearButton();
      render(body.questions || []);
    }).catch(function (err) {
      loading.hidden = true;
      errorBox.hidden = false;
      errorBox.textContent = err.message || "Could not load practice questions.";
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
})();
