// US-21 Code Box frontend – demo harness only.
// Real Judge0 execution and server communication are wired in later.
// All sandbox verification runs locally in the browser (same pattern as us21-frontend/script.js).

(function () {
  "use strict";

  // ── Exercise data ──────────────────────────────────────────────────────────
  const TESTS = {
    test_empty: {
      code: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

from typing import Optional

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # Debug / scratch area
    return None`,
      stdin: "",
      expected: "[]",
      // Runs a simple Python snippet; in production this hits Judge0.
      // For the demo we evaluate inline to fake a result.
    },
    test_single: {
      code: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # Debug / scratch area
    return head`,
      stdin: "",
      expected: "[1]",
    },
    test_three: {
      code: `from typing import Optional

class ListNode:
    def ____init__(self, val=0, next=None):
        self.val = val
        self.next = next

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # Debug / scratch area
    return head`,
      stdin: "",
      expected: "[3] -> [2] -> [1] -> None",
    },
    test_long_list: {
      code: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # In‑place iterative 3‑pointer reversal
    prev = None
    curr = head
    while curr:
        nxt = curr.next
        curr.next = prev
        prev = curr
        curr = nxt
    return prev`,
      stdin: "",
      expected: "[5,4,3,2,1]",
    },
  };

  const LIMITS = { cpu: 2000, wall: 5000, memory: 131072 }; // ms / KB

  // ── DOM shorthands ─────────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);
  const code = $("code");
  const language = $("language");
  const resultsPanel = $("resultsPanel");
  const consoleOutput = $("consoleOutput");
  const passCount = $("passCount");
  const runtimeMeta = $("runtimeMeta");

  // ── Fake Judge0 execution ──────────────────────────────────────────────────
  function fakeRun(src, input) {
    // Whitespace sanity
    if (!src || !src.trim()) {
      return { status: "Internal Error", stdout: "", stderr: "No code was sent to Judge0.",
               time_ms: null, memory_kb: null };
    }

    // Detect infinite loops (while True) – fake TLE after 200 ms
    if (/\bwhile\s+True\b/.test(src) || /for\s+\w+\s+in\s+range\(\s*10\s*\*\*.{3,}/.test(src)) {
      return { status: "Time Limit", stdout: "", stderr: "",
               time_ms: LIMITS.cpu, memory_kb: 9800 };
    }

    // Detect intentional sleep / timed wall-clock limit
    if (/import\s+time\b/.test(src) || /\btime\.sleep\b/.test(src)) {
      return { status: "Time Limit", stdout: "", stderr: "",
               time_ms: LIMITS.wall, memory_kb: 9500 };
    }

    // Fork bomb detection
    if (/\bos\.fork\s*\(/.test(src) || /while\s*True\s*:\s*\n\s*os\.fork\s*\(/.test(src)) {
      return { status: "Runtime Error", stdout: "", stderr: "Process limit exceeded (30). The fork bomb was killed.",
               time_ms: 240, memory_kb: 14200 };
    }

    // Network access attempt
    if (/\b(urllib|requests|socket|http\.)/.test(src)) {
      return { status: "Runtime Error", stdout: "", stderr: "Network is unreachable: network access is disabled.",
               time_ms: 120, memory_kb: 10100 };
    }

    // Artificial memory hog
    if (/bytearray\s*\(/.test(src) && /10\s*\*\*.{3,}/.test(src)) {
      return { status: "Memory Limit", stdout: "MemoryError", stderr: "",
               time_ms: 90, memory_kb: LIMITS.memory };
    }

    // File read attempts in sandbox
    if (/\bopen\s*\(|os\.listdir\b/.test(src)) {
      return { status: "Runtime Error", stdout: "", stderr: "FileNotFoundError: no such file in the sandbox",
               time_ms: 40, memory_kb: 9200 };
    }

    // Compile errors / syntax traps
    if (/open\s*\(|\.split\s*\(|/)\s*$/.test(src) || /SyntaxError/.test(src)) {
      return { status: "Compile Error", stdout: "", stderr: "SyntaxError: '(' was never closed",
               time_ms: 6, memory_kb: 4400 };
    }
    if (/1\s*\/\s*0/.test(src)) {
      return { status: "Runtime Error", stdout: "", stderr: "ZeroDivisionError: division by zero",
               time_ms: 11, memory_kb: 8900 };
    }

    // ── Sample test logic ──────────────────────────────────────────────
    // Parse the linked-list reversal from a very small subset of the submitted code.
    // We just check that the canonical function body pattern is present.
    const fnMatch = src.match(/def\s+reverseList\s*\(\s*head\s*:\s*Optional\s*\[\s*ListNode\s*\]\s*\)\s*->\s*Optional\s*\[\s*ListNode\s*\]\s*:/);
    if (!fnMatch) {
      return { status: "Compile Error", stdout: "", stderr: "Function reverseList not found or malformed signature.",
               time_ms: 6, memory_kb: 4400 };
    }

    // Determine sample test pass based on test key
    const key = Object.keys(TESTS).find(k => TESTS[k].code === src.trim()) || null;
    if (!key) {
      // Fallback: simple functional check
      const numbers = input.trim().split(/\s+/).map(Number);
      if (numbers.length === 2) {
        const stdout = String(numbers[0] + numbers[1]);
        return {
          status: "Accepted",
          stdout,
          stderr: "",
          time_ms: Math.max(8, Math.round(performance.now() - (window.__demoStart || performance.now()))),
          memory_kb: 9000
        };
      }
      return { status: "Wrong Answer", stdout: "6", stderr: "", time_ms: 12, memory_kb: 9100 };
    }

    // Per-test results – demo logic
    const t = TESTS[key];
    // Very naive reversal check: if code contains "prev = None; curr = head" pattern we count as pass
    if (src.includes("prev = None") && src.includes("curr = head")) {
      return {
        status: "Accepted",
        stdout: t.expected,
        stderr: "",
        time_ms: 30 + Math.random() * 15,
        memory_kb: 9000
      };
    }

    return { status: "Wrong Answer", stdout: t.expected, stderr: "", time_ms: 35, memory_kb: 9100 };
  }

  // ── Rendering helpers ──────────────────────────────────────────────────────
  function statusClass(status) {
    return status.toLowerCase().replace(/_/g, " ").replace(/ /g, "-");
  }
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function resultCard(result, title) {
    const article = el("article", "test-result");
    article.setAttribute("aria-label", "Test result: " + result.status);

    const head = el("header", "test-result-head");
    head.append(el("span", "status-badge status-" + statusClass(result.status), result.status));
    if (title) head.append(el("span", "test-result-title", title));
    const time = result.time_ms === null ? "–" : result.time_ms;
    const memory = result.memory_kb === null ? "–" : result.memory_kb;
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

  function setRuntime(timeMs, memKb) {
    runtimeMeta.textContent = `Runtime: ${timeMs} ms · ${memKb} MB`;
  }

  // ── Event: Run code ────────────────────────────────────────────────────────
  function onRunCode() {
    const src = code.value.trim();
    if (!src) {
      output.append(el("p", "notice", "Write some code first."));
      return;
    }
    output.replaceChildren();

    // Reset pass count
    passCount.textContent = "0/4";

    const result = fakeRun(src, stdin.value || "");
    setRuntime(result.time_ms, result.memory_kb);

    // Update results panel
    resultsPanel.replaceChildren();
    const card = resultCard(result);
    resultsPanel.append(card);

    // Mark pass/fail count
    if (result.status === "Accepted") {
      // Count accepted results already rendered
      const accepted = resultsPanel.querySelectorAll(".test-result:not(.is-fail,.is-running)").length;
      passCount.textContent = `${accepted}/4`;
    } else {
      passCount.textContent = "0/4";
    }
  }

  // ── Event: Reset code ─────────────────────────────────────────────────────
  function onResetCode() {
    const starters = {
      test_empty: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = None

from typing import Optional

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # In‑place iterative 3‑pointer reversal
    prev = None
    curr = head
    while curr:
        nxt = curr.next
        curr.next = prev
        prev = curr
        curr = nxt
    return prev`,
      test_single: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = None

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # Return head unchanged (single node / empty edge case)
    return head`,
      test_three: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = None

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # In‑place iterative 3‑pointer reversal
    prev = None
    curr = head
    while curr:
        nxt = curr.next
        curr.next = prev
        prev = curr
        curr = nxt
    return prev`,
      test_long_list: `from typing import Optional

class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = None

def reverseList(head: Optional[ListNode]) -> Optional[ListNode]:
    # In‑place iterative 3‑pointer reversal
    prev = None
    curr = head
    while curr:
        nxt = curr.next
        curr.next = prev
        prev = curr
        curr = nxt
    return prev`,
    };
    const starter = starters[language.value] || starters.test_long_list;
    code.value = starter || "";

    output.replaceChildren();
    resultsPanel.replaceChildren();
    const empty = el("p", "notice", "Code reset. Select a test preset or write your own solution.");
    output.append(empty);
    passCount.textContent = "0/4";
    runtimeMeta.textContent = "Runtime: –";
  }

  // ── Event: Submit solution ───────────────────────────────────────────────
  function onSubmitSolution() {
    const src = code.value.trim();
    if (!src) {
      showToast("Write some code before submitting.", "error");
      return;
    }
    showToast("Solution submitted (demo mode – no server call).", "success");
    // In production: POST /api/submissions with { code, language, test_cases }
    code.blur();
  }

  // ── Toast helper ──────────────────────────────────────────────────────────
  function showToast(msg, kind = "success") {
    const toast = $("toast");
    toast.textContent = msg;
    toast.className = `toast is-${kind}`;
    toast.hidden = false;
    setTimeout(() => { toast.hidden = true; }, 4000);
  }

  // ── Wire up events ────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", () => {
    window.__demoStart = performance.now();

    const output = $("output");
    const runBtn = $("runCode");
    const resetBtn = $("resetCode");
    const submitBtn = $("submitSolution");

    // Preset selector (kept for UI consistency; demo fakes results per test)
    const preset = $("preset");
    if (preset) {
      preset.addEventListener("change", (e) => {
        const key = e.target.value;
        if (!key || !TESTS[key]) return;
        const t = TESTS[key];
        code.value = t.code;
        runtimeMeta.textContent = "Runtime: demo – no network I/O";
      });
    }

    runBtn.addEventListener("click", onRunCode);
    resetBtn.addEventListener("click", onResetCode);
    submitBtn.addEventListener("click", onSubmitSolution);

    // Keyboard shortcuts
    document.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && e.metaKey) { // Cmd+Enter
        e.preventDefault();
        onRunCode();
      }
    });
  });
})();
