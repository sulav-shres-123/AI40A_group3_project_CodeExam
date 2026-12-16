/* US-30: untimed practice editor. Reuses the shared locked-down editor and the sandbox
   run endpoint, but never creates an exam session or writes exam proctoring events. */
(function () {
  "use strict";

  var root = document.getElementById("practiceAttempt");
  var questionId = root ? root.dataset.questionId : null;
  var API = "/api/practice/questions/" + encodeURIComponent(questionId);

  var title = document.getElementById("questionTitle");
  var meta = document.getElementById("questionMeta");
  var statement = document.getElementById("questionStatement");
  var sampleTests = document.getElementById("sampleTests");
  var errorBox = document.getElementById("attemptError");
  var outputBody = document.getElementById("outputBody");
  var stdinInput = document.getElementById("stdinInput");
  var runButton = document.getElementById("runCode");
  var submitButton = document.getElementById("submitAttempt");
  var resetButton = document.getElementById("resetCode");
  var codeFallback = document.getElementById("code");

  var editor = null;
  var question = null;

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

  function showError(message) {
    errorBox.textContent = message || "";
    errorBox.hidden = !message;
  }

  async function request(url, options) {
    var response = await fetch(url, Object.assign({
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }, options || {}));
    var body = await response.json().catch(function () { return {}; });
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      throw new Error("Please log in again.");
    }
    if (!response.ok) {
      throw new Error(body.message || "The request could not be completed.");
    }
    return body;
  }

  function renderQuestion() {
    title.textContent = question.title;
    meta.textContent = question.topic + " · " + question.difficulty + " · " +
      question.points + " points";
    statement.textContent = question.statement;
    sampleTests.replaceChildren();

    var tests = question.sample_tests || [];
    if (!tests.length) {
      sampleTests.appendChild(element("p", "muted", "No visible sample tests."));
      return;
    }
    tests.forEach(function (test, index) {
      var box = element("div", "sample-test");
      var inputBox = element("div");
      inputBox.appendChild(element("h3", null, "Sample " + (index + 1) + " input"));
      inputBox.appendChild(element("pre", null, test.stdin));
      var outputBox = element("div");
      outputBox.appendChild(element("h3", null, "Expected output"));
      outputBox.appendChild(element("pre", null, test.expected_output));
      box.appendChild(inputBox);
      box.appendChild(outputBox);
      sampleTests.appendChild(box);
    });
  }

  function pill(text, kind) {
    return element("span", "result-pill is-" + kind, text);
  }

  function appendField(container, label, value) {
    if (!value) return;
    container.appendChild(element("p", "result-line", label));
    container.appendChild(element("pre", "result-pre", value));
  }

  function renderRunResult(result) {
    outputBody.replaceChildren();
    var facts = element("div", "result-facts");
    facts.appendChild(pill(result.status, result.status === "Accepted" ? "accepted" : "warning"));
    if (result.time_ms !== null && result.time_ms !== undefined) {
      facts.appendChild(element("span", "muted", result.time_ms + " ms"));
    }
    if (result.memory_kb !== null && result.memory_kb !== undefined) {
      facts.appendChild(element("span", "muted", result.memory_kb + " KB"));
    }
    outputBody.appendChild(facts);
    appendField(outputBody, "Output", result.stdout);
    appendField(outputBody, "Errors", result.stderr);
    if (!result.stdout && !result.stderr) {
      outputBody.appendChild(element("p", "muted", "The program produced no output."));
    }
  }

  function renderAttemptResult(body) {
    outputBody.replaceChildren();
    var attempt = body.attempt || {};
    var passed = attempt.tests_passed;
    var total = attempt.tests_total;
    var fullPass = attempt.status === "completed" && total > 0 && passed === total;

    var facts = element("div", "result-facts");
    facts.appendChild(pill(fullPass ? "Passed" : "Saved", fullPass ? "passed" : "muted"));
    facts.appendChild(element("span", "muted", (passed === null ? "–" : passed) + " / " +
      (total === null ? "–" : total) + " tests passed"));
    outputBody.appendChild(facts);

    var list = element("ul", "result-tests");
    (body.results || []).forEach(function (result) {
      var item = element("li", "result-test");
      var head = element("div", "result-test-head");
      head.appendChild(element("strong", null, "Test " + result.position));
      head.appendChild(pill(result.status,
        result.status === "Accepted" ? "accepted" : "warning"));
      if (result.is_hidden) head.appendChild(element("span", "muted", "Hidden"));
      item.appendChild(head);
      if (!result.is_hidden) {
        appendField(item, "Output", result.stdout);
        appendField(item, "Errors", result.stderr);
      }
      list.appendChild(item);
    });
    outputBody.appendChild(list);
  }

  function setBusy(busy) {
    runButton.disabled = busy;
    submitButton.disabled = busy;
  }

  async function runCode() {
    if (!editor) return;
    showError("");
    setBusy(true);
    try {
      var result = await request("/api/student/run", {
        method: "POST",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ code: editor.getValue(), stdin: stdinInput.value })
      });
      renderRunResult(result);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function submitAttempt() {
    if (!editor) return;
    showError("");
    setBusy(true);
    try {
      var body = await request(API + "/attempts", {
        method: "POST",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ code: editor.getValue() })
      });
      renderAttemptResult(body);
    } catch (err) {
      showError(err.message);
    } finally {
      setBusy(false);
    }
  }

  document.addEventListener("DOMContentLoaded", async function () {
    runButton.disabled = true;
    submitButton.disabled = true;
    try {
      question = await request(API);
      renderQuestion();
    } catch (err) {
      title.textContent = "Practice question unavailable";
      showError(err.message);
      return;
    }

    editor = await CodeExamEditor.create({
      host: document.getElementById("editor"),
      fallback: codeFallback,
      mode: "practice"
    });
    editor.open("practice", question.starter_code);
    editor.addShortcut("run", runCode);

    runButton.addEventListener("click", runCode);
    submitButton.addEventListener("click", submitAttempt);
    resetButton.addEventListener("click", function () {
      editor.setValue(question.starter_code);
      editor.focus();
    });
    runButton.disabled = false;
    submitButton.disabled = false;
  });
})();
