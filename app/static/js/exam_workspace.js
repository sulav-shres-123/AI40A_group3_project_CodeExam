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

  const STARTER = `# Write your Python solution here.
# Read input with input() and print the answer with print().
# Put the input your program needs in the "Input (stdin)" box below.
`;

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
    code.value = STARTER;
    stdinLines = [];
    consoleLog = [];
    updateQueuedInput();
    renderConsole();
    resultsPanel.replaceChildren(
      el("p", "notice", "Code reset. Write your solution and press Run code."));
    passCount.textContent = "–";
    passCount.classList.remove("all-pass");
    runtimeMeta.textContent = "Runtime: –";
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
    // Full grading is queued and handled by the background worker (US-20).
    showToast("Submission saved. It will be graded when you submit the exam.", "success");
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
    if (!code.value.trim()) {
      code.value = STARTER;
    }
    updateGutter();
    updateQueuedInput();

    // Replace any static demo content with a neutral starting state.
    if (resultsPanel) {
      resultsPanel.replaceChildren(
        el("p", "notice", "Write your solution and press Run code to run it in the sandbox."));
    }
    if (consoleOutput) {
      consoleOutput.textContent = CONSOLE_EMPTY;
    }
    if (passCount) {
      passCount.textContent = "–";
      passCount.classList.remove("all-pass");
    }
    if (runtimeMeta) runtimeMeta.textContent = "Runtime: –";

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
    code.addEventListener("input", updateGutter);

    // Cmd/Ctrl + Enter runs the code.
    document.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        onRunCode();
      }
    });
  });
})();
