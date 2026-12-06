// US-21 frontend demo. The sandbox result is faked in the browser so the page can be
// reviewed without Judge0 or the Flask backend. Nothing here executes student code.
"use strict";

const EXAMPLES = {
  hello: { code: "a, b = map(int, input().split())\nprint(a + b)\n", stdin: "2 3\n", expected: "5" },
  wrong: { code: "print(6)\n", stdin: "", expected: "5" },
  loop: { code: "while True:\n    pass\n", stdin: "", expected: "" },
  sleep: { code: "import time\ntime.sleep(60)\n", stdin: "", expected: "" },
  fork: { code: "import os\nwhile True:\n    try:\n        os.fork()\n    except OSError:\n        pass\n", stdin: "", expected: "" },
  network: { code: "import urllib.request\nurllib.request.urlopen('http://example.com', timeout=3)\nprint('connected')\n", stdin: "", expected: "" },
  memory: { code: "x = bytearray(512 * 1024 * 1024)\nprint(len(x))\n", stdin: "", expected: "" },
  syntax: { code: "print(\n", stdin: "", expected: "" },
  crash: { code: "print(1 / 0)\n", stdin: "", expected: "" },
  files: { code: "import os\nprint(os.listdir('/'))\nprint(open('/etc/hostname').read())\n", stdin: "", expected: "" }
};

const LIMITS = { cpu: 2000, wall: 5000, memory: 131072 };

const $ = (id) => document.getElementById(id);
const preset = $("preset");
const code = $("code");
const stdin = $("stdin");
const expected = $("expected");
const output = $("output");

// ---- Example picker ------------------------------------------------------------------------------
preset.addEventListener("change", () => {
  const example = EXAMPLES[preset.value];
  if (!example) return;
  code.value = example.code;
  stdin.value = example.stdin;
  expected.value = example.expected;
  code.focus();
});

// Tab inserts four spaces instead of leaving the code box.
code.addEventListener("keydown", (event) => {
  if (event.key === "Tab" && !event.shiftKey) {
    event.preventDefault();
    code.setRangeText("    ", code.selectionStart, code.selectionEnd, "end");
  }
});

$("clear").addEventListener("click", () => {
  code.value = "";
  stdin.value = "";
  expected.value = "";
  output.replaceChildren();
  code.focus();
});

// ---- Fake sandbox --------------------------------------------------------------------------------
function fakeRun(source, input, want) {
  const src = source.trim();
  const started = performance.now();

  if (!src) {
    return { status: "Internal Error", stdout: "", stderr: "No code was sent to Judge0.", time_ms: null, memory_kb: null };
  }
  if (/\bwhile\s+True\b|for\s+\w+\s+in\s+range\(\s*10\s*\*\*\s*9/.test(src)) {
    return { status: "Time Limit", stdout: "", stderr: "", time_ms: LIMITS.cpu, memory_kb: 9800 };
  }
  if (/\btime\.sleep\s*\(/.test(src)) {
    return { status: "Time Limit", stdout: "", stderr: "", time_ms: LIMITS.wall, memory_kb: 9500 };
  }
  if (/\bos\.fork\s*\(/.test(src)) {
    return { status: "Runtime Error", stdout: "", stderr: "Process limit exceeded (30). The fork bomb was killed.", time_ms: 240, memory_kb: 14200 };
  }
  if (/\b(urllib|requests|socket)\b/.test(src)) {
    return { status: "Runtime Error", stdout: "", stderr: "Network is unreachable: network access is disabled.", time_ms: 120, memory_kb: 10100 };
  }
  if (/bytearray\s*\(|\[\s*0\s*\]\s*\*\s*10\s*\*\*\s*[89]/.test(src)) {
    return { status: "Memory Limit", stdout: "", stderr: "MemoryError", time_ms: 90, memory_kb: LIMITS.memory };
  }
  if (/open\s*\(|os\.listdir/.test(src)) {
    return { status: "Runtime Error", stdout: "", stderr: "FileNotFoundError: no such file in the sandbox", time_ms: 40, memory_kb: 9200 };
  }
  if (/print\s*\(\s*$/.test(src) || /SyntaxError/.test(src)) {
    return { status: "Compile Error", stdout: "", stderr: "SyntaxError: '(' was never closed", time_ms: 6, memory_kb: 4400 };
  }
  if (/1\s*\/\s*0/.test(src)) {
    return { status: "Runtime Error", stdout: "", stderr: "ZeroDivisionError: division by zero", time_ms: 11, memory_kb: 8900 };
  }

  // The "hello" example: add the two numbers from stdin.
  const numbers = input.trim().split(/\s+/).map(Number);
  if (src.includes("print(a + b)") && numbers.length === 2 && numbers.every(Number.isFinite)) {
    const stdout = String(numbers[0] + numbers[1]);
    const passed = want.trim() === "" || stdout.trim() === want.trim();
    return {
      status: passed ? "Accepted" : "Wrong Answer",
      stdout,
      stderr: "",
      time_ms: Math.max(8, Math.round(performance.now() - started)),
      memory_kb: 9000
    };
  }

  return { status: "Wrong Answer", stdout: "6", stderr: "", time_ms: 12, memory_kb: 9100 };
}

// ---- Rendering -----------------------------------------------------------------------------------
function statusClass(status) {
  return status.toLowerCase().replace(/_/g, " ").replace(/ /g, "-");
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text; // textContent escapes, like Jinja autoescape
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

document.getElementById("sandbox-form").addEventListener("submit", (event) => {
  event.preventDefault();
  output.replaceChildren();

  if (!code.value.trim()) {
    output.append(el("p", "notice", "Write some code first."));
    return;
  }

  const result = fakeRun(code.value, stdin.value, expected.value);
  output.append(resultCard(result, "Your program"));
});
