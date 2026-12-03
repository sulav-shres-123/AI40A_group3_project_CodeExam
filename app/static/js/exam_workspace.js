// US-21 code box: students write Python in the browser and it runs in the Judge0 sandbox.
// The "Run code" button POSTs to /api/student/run, which calls Judge0 and returns one result.
// Nothing runs in the browser here; all execution happens server-side in Judge0.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const code = $("code");
  const resultsPanel = $("resultsPanel");
  const passCount = $("passCount");
  const runtimeMeta = $("runtimeMeta");

  const STARTER = `# Write your Python solution here.
# Read input with input(); print the answer with print().
`;

  // ── Server helpers ─────────────────────────────────────────────────────────
  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  async function runOnServer(source) {
    const response = await fetch("/api/student/run", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify({ code: source })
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
  function statusClass(status) {
    return String(status || "").toLowerCase().replace(/_/g, " ").replace(/ /g, "-");
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function resultCard(result) {
    const article = el("article", "test-result");
    article.setAttribute("aria-label", "Test result: " + result.status);

    const head = el("header", "test-result-head");
    head.append(el("span", "status-badge status-" + statusClass(result.status), result.status));
    head.append(el("span", "test-result-title", "Run output"));
    const time = result.time_ms === null || result.time_ms === undefined ? "–" : result.time_ms;
    const memory = result.memory_kb === null || result.memory_kb === undefined ? "–" : result.memory_kb;
    head.append(el("span", "test-result-meta", time + " ms · " + memory + " KB"));
    article.append(head);

    const io = el("div", "test-result-io");

    const out = el("div");
    out.append(el("h3", null, "Output (stdout)"));
    out.append(el("pre", "io", result.stdout || "(empty)"));
    io.append(out);

    if (result.stderr) {
      const err = el("div");
      err.append(el("h3", null, "Errors (stderr)"));
      err.append(el("pre", "io io-error", result.stderr));
      io.append(err);
    }

    article.append(io);
    return article;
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
    passCount.textContent = "…";
    runtimeMeta.textContent = "Runtime: running…";

    try {
      const result = await runOnServer(source);
      resultsPanel.replaceChildren(resultCard(result));
      passCount.textContent = result.status === "Accepted" ? "1/1" : "0/1";
      const time = result.time_ms === null || result.time_ms === undefined ? "–" : result.time_ms;
      const memory = result.memory_kb === null || result.memory_kb === undefined ? "–" : result.memory_kb;
      runtimeMeta.textContent = "Runtime: " + time + " ms · " + memory + " KB";
    } catch (error) {
      resultsPanel.replaceChildren(el("p", "notice", error.message));
      passCount.textContent = "–";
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
    resultsPanel.replaceChildren(
      el("p", "notice", "Code reset. Write your solution and press Run code."));
    passCount.textContent = "0/1";
    runtimeMeta.textContent = "Runtime: –";
    code.focus();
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

    // Replace the static demo cards with a neutral starting state.
    if (resultsPanel) {
      resultsPanel.replaceChildren(
        el("p", "notice", "Write your solution and press Run code to run it in the sandbox."));
    }
    if (passCount) passCount.textContent = "0/1";
    if (runtimeMeta) runtimeMeta.textContent = "Runtime: –";

    const runBtn = $("runCode");
    const runTestsBtn = $("runTests");
    const resetBtn = $("resetCode");
    const submitBtn = $("submitSolution");

    if (runBtn) runBtn.addEventListener("click", onRunCode);
    if (runTestsBtn) runTestsBtn.addEventListener("click", onRunCode);
    if (resetBtn) resetBtn.addEventListener("click", onResetCode);
    if (submitBtn) submitBtn.addEventListener("click", onSubmitSolution);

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
