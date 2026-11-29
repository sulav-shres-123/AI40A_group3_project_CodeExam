// Sandbox check page (US-21): example programs that fill the form. Nothing runs in the browser;
// the form is posted to the server, which sends the code to Judge0.
const EXAMPLES = {
  hello:   { code: "a, b = map(int, input().split())\nprint(a + b)\n", stdin: "2 3\n", expected: "5" },
  wrong:   { code: "print(6)\n", stdin: "", expected: "5" },
  loop:    { code: "while True:\n    pass\n", stdin: "", expected: "" },
  sleep:   { code: "import time\ntime.sleep(60)\n", stdin: "", expected: "" },
  fork:    { code: "import os\nwhile True:\n    try:\n        os.fork()\n    except OSError:\n        pass\n", stdin: "", expected: "" },
  network: { code: "import urllib.request\nurllib.request.urlopen(\"http://example.com\", timeout=3)\nprint(\"connected\")\n", stdin: "", expected: "" },
  memory:  { code: "x = bytearray(512 * 1024 * 1024)\nprint(len(x))\n", stdin: "", expected: "" },
  syntax:  { code: "print(\n", stdin: "", expected: "" },
  crash:   { code: "print(1 / 0)\n", stdin: "", expected: "" },
  files:   { code: "import os\nprint(os.listdir('/'))\nprint(open('/etc/hostname').read())\n", stdin: "", expected: "" },
};

const preset = document.getElementById("preset");
preset.addEventListener("change", function () {
  const example = EXAMPLES[preset.value];
  if (!example) return;
  document.getElementById("code").value = example.code;
  document.getElementById("stdin").value = example.stdin;
  document.getElementById("expected").value = example.expected;
  document.getElementById("code").focus();
});

// Tab key inserts 4 spaces in the code box instead of leaving it
document.getElementById("code").addEventListener("keydown", function (event) {
  if (event.key === "Tab" && !event.shiftKey) {
    event.preventDefault();
    this.setRangeText("    ", this.selectionStart, this.selectionEnd, "end");
  }
});
