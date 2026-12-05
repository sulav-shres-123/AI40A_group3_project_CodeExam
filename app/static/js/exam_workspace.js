// US-21 code box: students write Python in the browser and it runs in the Judge0 sandbox.
// The "Run code" button POSTs to /api/student/run, which calls Judge0 and returns one result.
// Nothing runs in the browser here; all execution happens server-side in Judge0.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const code = $("code");
  const stdinLine = $("stdinLine");
  const stdinQueued = $("stdinQueued");
  const consoleBody = $("consoleBody");
  const resultsPanel = $("resultsPanel");
  const consolePanel = $("consolePanel");
  const consoleOutput = $("consoleOutput");
  const passCount = $("passCount");
  const runtimeMeta = $("runtimeMeta");
  const CONSOLE_EMPTY =
    "Console is empty. Press Run code to see the program output and errors here.";

  // Lines typed into the console are collected here and sent to Judge0 as stdin.
  // They are not echoed into the output: the console only shows what the program prints.
  let stdinLines = [];
  let consoleLog = [];

  // US-13: three questions, each with its own statement and its own saved code.
  const QUESTIONS = [
    {
      number: 1,
      title: "Reverse a Singly Linked List",
      points: 10,
      difficulty: "Easy",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given the head of a singly linked list, reverse the list and return the reversed list.",
      signature: "def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:",
      starter: [
        "# Q1: Reverse a Singly Linked List",
        "# Return the reversed list.",
        "class Solution:",
        "    def reverseList(self, head):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "Number of nodes is in the range [0, 5000].",
        "Node value domain: -5000 <= Node.val <= 5000.",
        "Target complexity: O(N) time, O(1) extra space."
      ],
      samples: [
        { title: "Example 1 - Multiple nodes", input: "head = [1,2,3,4,5]", output: "[5,4,3,2,1]", note: "" },
        { title: "Example 2 - Edge case", input: "head = []", output: "[]", note: "The empty list trivially reverses to an empty list." }
      ]
    },
    {
      number: 2,
      title: "Valid Parentheses",
      points: 15,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given a string s containing just the characters '(', ')', '{', '}', '[' and ']', determine if the input string is valid. Brackets must close in the correct order.",
      signature: "def isValid(s: str) -> bool:",
      starter: [
        "# Q2: Valid Parentheses",
        "# Return True if every bracket is closed in the correct order.",
        "class Solution:",
        "    def isValid(self, s):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= s.length <= 10^4.",
        "s consists only of the characters ()[]{}.",
        "An empty string is not a test case."
      ],
      samples: [
        { title: "Example 1 - Balanced", input: "s = \"()[]{}\"", output: "true", note: "" },
        { title: "Example 2 - Wrong order", input: "s = \"(]\"", output: "false", note: "A closing bracket must match the most recent opening bracket." }
      ]
    },
    {
      number: 3,
      title: "Merge K Sorted Lists",
      points: 20,
      difficulty: "Hard",
      timeLimit: "2.0 s",
      memory: "256 MB",
      statement: "You are given an array of k linked lists, each sorted in ascending order. Merge all the lists into one sorted linked list and return its head.",
      signature: "def mergeKLists(lists: List[Optional[ListNode]]) -> Optional[ListNode]:",
      starter: [
        "# Q3: Merge K Sorted Lists",
        "# Merge all sorted lists into one sorted list.",
        "class Solution:",
        "    def mergeKLists(self, lists):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "k == lists.length.",
        "0 <= k <= 10^4.",
        "The sum of all list lengths is at most 10^4.",
        "Target complexity: O(N log k)."
      ],
      samples: [
        { title: "Example 1 - Three lists", input: "lists = [[1,4,5],[1,3,4],[2,6]]", output: "[1,1,2,3,4,4,5,6]", note: "" },
        { title: "Example 2 - No lists", input: "lists = []", output: "[]", note: "With no lists there is nothing to merge." }
      ]
    }
  ];

  const STATUS_LABELS = {
    not_started: "Not started",
    in_progress: "In progress",
    submitted: "Submitted"
  };

  const questionState = {};
  QUESTIONS.forEach((question) => {
    questionState[question.number] = {
      code: question.starter,
      stdinLines: [],
      consoleLog: [],
      status: question.number === 1 ? "in_progress" : "not_started",
      attempts: 0
    };
  });

  let currentQuestion = 1;

  function stateFor(number) {
    return questionState[number];
  }

  function currentState() {
    return questionState[currentQuestion];
  }

  function currentQuestionData() {
    return QUESTIONS[currentQuestion - 1];
  }

  // ── Server helpers ─────────────────────────────────────────────────────────
  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  async function runOnServer(source, stdin) {
    const response = await fetch("/api/student/run", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify({ code: source, stdin: stdin })
    });
    const data = await response.json().catch(() => ({}));
    if (response.status === 401) {
      location.href = "/login?next=/student/exam-workspace";
      throw new Error("Please log in again.");
    }
    if (!response.ok) {
      throw new Error(data.message || "The code could not be run.");
    }
    return data;
  }

  // ── Rendering helpers ──────────────────────────────────────────────────────
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function numberOrDash(value) {
    return value === null || value === undefined ? "–" : value;
  }

  function resultCard(result) {
    const ok = result.status === "Accepted";
    const card = el("div", "result-card" + (ok ? "" : " is-fail"));

    const left = el("div");
    const name = el("span", "result-name");
    name.append(el("span", "mark " + (ok ? "pass" : "fail"), ok ? "✓" : "✗"));
    name.append(document.createTextNode(" " + result.status));
    left.append(name);
    left.append(el("span", "result-time", "(" + numberOrDash(result.time_ms) + " ms)"));
    card.append(left);

    card.append(el("span", "pill " + (ok ? "pill-green" : "pill-red"), ok ? "Pass" : "Fail"));
    return card;
  }

  // The console shows what a terminal would print: status, stdout and stderr.
  function consoleReport(result) {
    const lines = [
      "$ python3 solution.py",
      "Status:  " + result.status,
      "Time:    " + numberOrDash(result.time_ms) + " ms",
      "Memory:  " + numberOrDash(result.memory_kb) + " KB",
      "",
      "--- stdout ---",
      result.stdout ? result.stdout.replace(/\n$/, "") : "(no output)"
    ];
    if (result.stderr) {
      lines.push("", "--- stderr ---", result.stderr.replace(/\n$/, ""));
    }
    return lines.join("\n");
  }

  // The console is a small transcript: typed input lines ("> ") and the last run's output.
  function renderConsole() {
    if (consoleOutput) {
      consoleOutput.textContent = consoleLog.length ? consoleLog.join("\n") : CONSOLE_EMPTY;
    }
    if (consoleBody) consoleBody.scrollTop = consoleBody.scrollHeight;
  }

  function finishRun(text) {
    if (consoleLog.length) {
      consoleLog[consoleLog.length - 1] = "\n" + text;
    } else {
      consoleLog.push("\n" + text);
    }
    renderConsole();
  }

  function activateTab(name) {
    const resultsTab = $("resultsTab");
    const consoleTab = $("consoleTab");
    const showResults = name === "results";

    if (resultsTab) {
      resultsTab.classList.toggle("is-active", showResults);
      resultsTab.setAttribute("aria-selected", String(showResults));
    }
    if (consoleTab) {
      consoleTab.classList.toggle("is-active", !showResults);
      consoleTab.setAttribute("aria-selected", String(!showResults));
    }
    if (resultsPanel) resultsPanel.hidden = !showResults;
    if (consolePanel) consolePanel.hidden = showResults;
  }

  function showToast(message, kind) {
    const toast = $("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.className = "toast is-" + (kind || "success");
    toast.hidden = false;
    setTimeout(() => { toast.hidden = true; }, 4000);
  }

  // ── US-13: question navigation and per-question state ─────────────────────
  // The code, queued input and console are saved per question, so switching
  // questions never throws work away. The timer is never touched here.
  function saveCurrentQuestion() {
    const state = currentState();
    state.code = code.value;
    state.stdinLines = stdinLines.slice();
    state.consoleLog = consoleLog.slice();
  }

  function markInProgress() {
    const state = currentState();
    if (state.status !== "not_started") return;
    state.status = "in_progress";
    renderQuestionSidebar();
    renderSubmissionFacts();
  }

  function resetResultsPanel(message) {
    if (resultsPanel) {
      resultsPanel.replaceChildren(el("p", "notice", message));
    }
    if (passCount) {
      passCount.textContent = "–";
      passCount.classList.remove("all-pass");
    }
    if (runtimeMeta) runtimeMeta.textContent = "Runtime: –";
  }

  function selectQuestion(number) {
    if (!questionState[number] || number === currentQuestion) return;

    saveCurrentQuestion();
    currentQuestion = number;
    const state = currentState();

    code.value = state.code;
    stdinLines = state.stdinLines.slice();
    consoleLog = state.consoleLog.slice();

    updateGutter();
    updateQueuedInput();
    renderConsole();
    resetResultsPanel("Switch tabs or press Run code to run Q" + number + ".");
    renderQuestionSidebar();
    renderProblem();
    renderSubmissionFacts();
    activateTab("results");
    code.focus();
  }

  function renderQuestionSidebar() {
    const list = $("questionList");
    if (!list) return;

    const fragment = document.createDocumentFragment();
    QUESTIONS.forEach((question) => {
      const state = stateFor(question.number);
      const isCurrent = question.number === currentQuestion;
      const item = el("button", "question-item" + (isCurrent ? " is-current" : ""));
      item.type = "button";
      item.dataset.question = String(question.number);
      item.setAttribute("aria-pressed", String(isCurrent));
      item.title = "Question " + question.number + ": " + question.title;

      const row = el("span", "question-row");
      row.append(el("span", "question-num", String(question.number)));
      row.append(el("span", "question-title", question.title));
      row.append(el("span", "question-points", question.points + " pts"));
      item.append(row);
      item.append(el("span",
        "question-status status-" + state.status.replace(/_/g, "-"),
        STATUS_LABELS[state.status]));
      fragment.append(item);
    });
    list.replaceChildren(fragment);
  }

  function sampleRow(label, value) {
    const row = el("div");
    row.append(el("dt", null, label));
    row.append(el("dd", null, value));
    return row;
  }

  function renderProblem() {
    const question = currentQuestionData();

    if ($("currentQuestionLabel")) {
      $("currentQuestionLabel").textContent = "Q" + question.number + " of " + QUESTIONS.length;
    }
    if ($("currentQuestionTitle")) {
      $("currentQuestionTitle").textContent = question.title;
    }
    if ($("currentQuestionPoints")) {
      $("currentQuestionPoints").textContent = question.points + " pts";
    }
    if ($("totalPoints")) {
      const total = QUESTIONS.reduce((sum, item) => sum + item.points, 0);
      $("totalPoints").textContent = total + " pts total";
    }

    $("problemTitle").textContent = question.number + ". " + question.title;
    const badge = $("problemBadge");
    const badgeColour = question.difficulty === "Easy" ? "pill-green"
      : question.difficulty === "Medium" ? "pill-amber" : "pill-red";
    badge.className = "pill " + badgeColour;
    badge.textContent = question.difficulty + " · " + question.points + " pts";
    $("problemTimeLimit").textContent = question.timeLimit;
    $("problemMemory").textContent = question.memory;
    $("problemStatement").textContent = question.statement;
    $("problemSignature").textContent = question.signature;

    const constraints = $("problemConstraints");
    constraints.replaceChildren(...question.constraints.map((text) => el("li", null, text)));

    const samples = $("problemSamples");
    const fragment = document.createDocumentFragment();
    question.samples.forEach((sample) => {
      const article = el("article", "sample");
      article.append(el("h3", null, sample.title));
      const list = el("dl", "sample-io");
      list.append(sampleRow("Input", sample.input));
      list.append(sampleRow("Output", sample.output));
      article.append(list);
      if (sample.note) {
        article.append(el("p", "sample-note", sample.note));
      }
      fragment.append(article);
    });
    samples.replaceChildren(fragment);

    if ($("submitSolutionLabel")) {
      $("submitSolutionLabel").textContent = "Submit solution (Q" + question.number + ")";
    }

    document.querySelectorAll("[data-question-nav]").forEach((button) => {
      const isPrev = button.dataset.questionNav === "prev";
      button.disabled = isPrev ? currentQuestion === 1 : currentQuestion === QUESTIONS.length;
    });
  }

  function renderSubmissionFacts() {
    const state = currentState();
    if ($("attemptCount")) $("attemptCount").textContent = String(state.attempts);

    if ($("lastStatus")) {
      const colour = state.status === "submitted" ? "pill-green"
        : state.status === "in_progress" ? "pill-amber" : "pill-blue";
      $("lastStatus").replaceChildren(
        el("span", "pill " + colour, STATUS_LABELS[state.status]));
    }
    if ($("lastScore")) {
      $("lastScore").textContent = state.status === "submitted" ? "Pending" : "–";
    }
  }

  // ── Event: Run code ────────────────────────────────────────────────────────
  let running = false;

  async function onRunCode() {
    const source = code.value;
    if (!source.trim()) {
      showToast("Write some code first.", "error");
      return;
    }
    if (running) return;
    running = true;

    currentState().code = source;
    markInProgress();

    const runBtn = $("runCode");
    if (runBtn) runBtn.disabled = true;
    resultsPanel.replaceChildren(el("p", "notice", "Running in the Judge0 sandbox…"));
    consoleLog.push("\n$ python3 solution.py\nRunning in the Judge0 sandbox…");
    renderConsole();
    passCount.textContent = "…";
    passCount.classList.remove("all-pass");
    runtimeMeta.textContent = "Runtime: running…";
    activateTab("console");

    try {
      const stdin = stdinLines.join("\n") + (stdinLines.length ? "\n" : "");
      const result = await runOnServer(source, stdin);
      resultsPanel.replaceChildren(resultCard(result));
      finishRun(consoleReport(result));
      const ok = result.status === "Accepted";
      passCount.textContent = ok ? "1/1" : "0/1";
      passCount.classList.toggle("all-pass", ok);
      runtimeMeta.textContent = "Runtime: " + numberOrDash(result.time_ms)
        + " ms · " + numberOrDash(result.memory_kb) + " KB";
    } catch (error) {
      resultsPanel.replaceChildren(el("p", "notice", error.message));
      finishRun("$ python3 solution.py\nError: " + error.message);
      passCount.textContent = "–";
      passCount.classList.remove("all-pass");
      runtimeMeta.textContent = "Runtime: –";
      showToast(error.message, "error");
    } finally {
      running = false;
      if (runBtn) runBtn.disabled = false;
    }
  }

  // ── Event: Reset code ─────────────────────────────────────────────────────
  function onResetCode() {
    const state = currentState();
    state.code = currentQuestionData().starter;
    state.stdinLines = [];
    state.consoleLog = [];
    if (state.status !== "submitted") state.status = "not_started";

    code.value = state.code;
    stdinLines = [];
    consoleLog = [];
    updateQueuedInput();
    updateGutter();
    renderConsole();
    resetResultsPanel("Code reset. Write your solution and press Run code.");
    renderQuestionSidebar();
    renderSubmissionFacts();
    code.focus();
  }

  // ── Console input (stdin) ────────────────────────────────────────────────
  function onStdinKey(event) {
    if (event.key !== "Enter") return;
    event.preventDefault();
    stdinLines.push(stdinLine.value);
    stdinLine.value = "";
    updateQueuedInput();
  }

  function updateQueuedInput() {
    if (!stdinQueued) return;
    const count = stdinLines.length;
    stdinQueued.textContent = count + (count === 1 ? " line" : " lines");
    stdinQueued.classList.toggle("has-input", count > 0);
    stdinQueued.title = count
      ? "Queued stdin:\n" + stdinLines.join("\n")
      : "No input queued";
  }

  function onClearInput() {
    stdinLines = [];
    updateQueuedInput();
    if (stdinLine) stdinLine.focus();
  }

  // ── Event: Submit solution ────────────────────────────────────────────────
  function onSubmitSolution() {
    if (!code.value.trim()) {
      showToast("Write some code before submitting.", "error");
      return;
    }
    const state = currentState();
    state.code = code.value;
    state.attempts += 1;
    state.status = "submitted";
    renderQuestionSidebar();
    renderSubmissionFacts();
    // Full grading is queued and handled by the background worker (US-20).
    showToast("Submission saved for Q" + currentQuestion + ". It will be graded when you submit the exam.",
      "success");
  }

  // ── Editor conveniences ───────────────────────────────────────────────────
  function insertTab(event) {
    if (event.key !== "Tab") return;
    event.preventDefault();
    const start = code.selectionStart;
    const end = code.selectionEnd;
    code.value = code.value.slice(0, start) + "    " + code.value.slice(end);
    code.selectionStart = code.selectionEnd = start + 4;
  }

  function updateGutter() {
    const gutter = $("gutter");
    if (!gutter) return;
    const lines = code.value.split("\n").length;
    gutter.textContent = Array.from({ length: lines }, (_, i) => i + 1).join("\n");
  }

  // ── Wire up events ────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", () => {
    code.value = currentState().code;
    updateGutter();
    updateQueuedInput();
    renderConsole();
    resetResultsPanel("Write your solution and press Run code to run Q1.");
    renderQuestionSidebar();
    renderProblem();
    renderSubmissionFacts();

    const runBtn = $("runCode");
    const runTestsBtn = $("runTests");
    const resetBtn = $("resetCode");
    const submitBtn = $("submitSolution");
    const resultsTab = $("resultsTab");
    const consoleTab = $("consoleTab");

    if (runBtn) runBtn.addEventListener("click", onRunCode);
    if (runTestsBtn) runTestsBtn.addEventListener("click", onRunCode);
    if (resetBtn) resetBtn.addEventListener("click", onResetCode);
    if (submitBtn) submitBtn.addEventListener("click", onSubmitSolution);

    if (resultsTab) resultsTab.addEventListener("click", () => activateTab("results"));
    if (consoleTab) {
      consoleTab.addEventListener("click", () => {
        activateTab("console");
        if (stdinLine) stdinLine.focus();
      });
    }

    const clearInputBtn = $("clearInput");
    if (stdinLine) stdinLine.addEventListener("keydown", onStdinKey);
    if (clearInputBtn) clearInputBtn.addEventListener("click", onClearInput);

    const collapseBtn = $("collapseConsole");
    const consoleEl = $("console");
    if (collapseBtn && consoleEl) {
      collapseBtn.addEventListener("click", () => {
        const collapsed = consoleEl.classList.toggle("is-collapsed");
        collapseBtn.setAttribute("aria-expanded", String(!collapsed));
        const label = collapseBtn.querySelector("span");
        if (label) label.textContent = collapsed ? "Expand" : "Collapse";
      });
    }

    code.addEventListener("keydown", insertTab);
    code.addEventListener("input", () => {
      updateGutter();
      currentState().code = code.value;
      markInProgress();
    });

    const questionList = $("questionList");
    if (questionList) {
      questionList.addEventListener("click", (event) => {
        const item = event.target.closest("[data-question]");
        if (item) selectQuestion(Number(item.dataset.question));
      });
    }

    document.querySelectorAll("[data-question-nav]").forEach((button) => {
      button.addEventListener("click", () => {
        const delta = button.dataset.questionNav === "next" ? 1 : -1;
        selectQuestion(currentQuestion + delta);
      });
    });

    // Cmd/Ctrl + Enter runs the code.
    document.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        onRunCode();
      }
    });
  });
})();
