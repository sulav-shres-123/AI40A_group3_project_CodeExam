/* US-30: teacher authoring for exam-less practice questions. */
(function () {
  "use strict";

  var API = "/api/teacher/practice/questions";
  var form = document.getElementById("practiceQuestionForm");
  var testRows = document.getElementById("practiceTestRows");
  var formError = document.getElementById("practiceFormError");
  var formSuccess = document.getElementById("practiceFormSuccess");
  var listLoading = document.getElementById("practiceListLoading");
  var listError = document.getElementById("practiceListError");
  var listEmpty = document.getElementById("practiceListEmpty");
  var list = document.getElementById("practiceQuestionList");

  function csrfToken() {
    var node = document.querySelector('meta[name="csrf-token"]');
    return node ? node.content : "";
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function addTestRow() {
    var row = element("div", "practice-test-row");
    var inputLabel = element("label", null, "Input");
    var stdin = element("textarea");
    stdin.rows = 2;
    stdin.className = "practice-test-stdin";
    stdin.placeholder = "e.g. 2 3";
    inputLabel.appendChild(stdin);

    var outputLabel = element("label", null, "Expected output");
    var expected = element("textarea");
    expected.rows = 2;
    expected.className = "practice-test-output";
    expected.placeholder = "e.g. 5";
    outputLabel.appendChild(expected);

    var hiddenLabel = element("label", "practice-test-hidden");
    var hidden = element("input");
    hidden.type = "checkbox";
    hidden.className = "practice-test-hidden-input";
    hiddenLabel.appendChild(hidden);
    hiddenLabel.appendChild(document.createTextNode("Hidden"));

    var remove = element("button", "btn btn-secondary", "Remove");
    remove.type = "button";
    remove.addEventListener("click", function () {
      if (testRows.children.length > 1) row.remove();
    });

    row.append(inputLabel, outputLabel, hiddenLabel, remove);
    testRows.appendChild(row);
  }

  function readTests() {
    return Array.prototype.map.call(testRows.children, function (row) {
      return {
        stdin: row.querySelector(".practice-test-stdin").value,
        expected_stdout: row.querySelector(".practice-test-output").value,
        is_hidden: row.querySelector(".practice-test-hidden-input").checked
      };
    });
  }

  function showFormError(message) {
    formError.textContent = message || "";
    formError.hidden = !message;
    if (message) formSuccess.hidden = true;
  }

  function messageFrom(body, fallback) {
    if (body && body.fields) {
      var messages = Object.keys(body.fields).map(function (key) { return body.fields[key]; });
      if (messages.length) return messages.join(" ");
    }
    return (body && body.message) || fallback;
  }

  async function loadQuestions() {
    try {
      var response = await fetch(API, {
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=/teacher/practice";
        return;
      }
      if (!response.ok) throw new Error(messageFrom(body, "Could not load your practice questions."));
      renderQuestions(body.questions || []);
    } catch (err) {
      listError.textContent = err.message;
      listError.hidden = false;
    } finally {
      listLoading.hidden = true;
    }
  }

  function renderQuestions(questions) {
    list.replaceChildren();
    if (!questions.length) {
      listEmpty.hidden = false;
      return;
    }
    listEmpty.hidden = true;
    questions.forEach(function (question) {
      var card = element("article", "practice-authored-card");
      card.appendChild(element("h3", null, question.title));
      var tests = question.tests || [];
      var visible = tests.filter(function (test) { return !test.is_hidden; }).length;
      card.appendChild(element("p", null,
        question.topic + " · " + question.difficulty + " · " + question.points + " points · " +
        tests.length + " test case" + (tests.length === 1 ? "" : "s") + " (" +
        visible + " visible, " + (tests.length - visible) + " hidden)"));
      list.appendChild(card);
    });
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    showFormError("");
    formSuccess.hidden = true;

    var button = document.getElementById("savePracticeQuestion");
    button.disabled = true;
    try {
      var response = await fetch(API, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({
          title: document.getElementById("qTitle").value,
          topic: document.getElementById("qTopic").value,
          difficulty: document.getElementById("qDifficulty").value,
          points: Number(document.getElementById("qPoints").value),
          statement: document.getElementById("qStatement").value,
          starter_code: document.getElementById("qStarter").value,
          tests: readTests()
        })
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=/teacher/practice";
        return;
      }
      if (!response.ok) throw new Error(messageFrom(body, "Could not save the practice question."));
      form.reset();
      document.getElementById("qTopic").value = "General";
      document.getElementById("qDifficulty").value = "Medium";
      document.getElementById("qPoints").value = "10";
      testRows.replaceChildren();
      addTestRow();
      formSuccess.textContent = "Practice question saved.";
      formSuccess.hidden = false;
      await loadQuestions();
    } catch (err) {
      showFormError(err.message);
    } finally {
      button.disabled = false;
    }
  });

  document.getElementById("addPracticeTest").addEventListener("click", addTestRow);
  addTestRow();
  loadQuestions();
})();
