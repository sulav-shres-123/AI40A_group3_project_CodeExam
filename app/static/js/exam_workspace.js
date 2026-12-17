// US-21 code box: students write Python in the browser and it runs in the Judge0 sandbox.
// The "Run code" button POSTs to /api/student/run, which calls Judge0 and returns one result.
// Nothing runs in the browser here; all execution happens server-side in Judge0.
// US-14: code is typed in the locked-down editor from editor.js. Use the `editor` API
// (open, getValue, setValue, onChange, setReadOnly, focus) instead of `code.value`.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const workspaceRoot = $("workspaceRoot");
  const SESSION_ID = workspaceRoot ? workspaceRoot.dataset.sessionId : "";
  const SESSION_SECONDS = workspaceRoot && workspaceRoot.dataset.secondsLeft !== ""
    ? Number(workspaceRoot.dataset.secondsLeft)
    : null;
  const code = $("code");       // fallback textarea, only shown if Monaco fails to load
  let editor = null;            // US-14: set in DOMContentLoaded by CodeExamEditor.create
  // True while the page itself changes the editor text (e.g. Reset), so that change
  // is not treated as the student typing.
  let applyingProgrammaticChange = false;
  const stdinLine = $("stdinLine");
  const stdinQueued = $("stdinQueued");
  const consoleBody = $("consoleBody");
  const resultsPanel = $("resultsPanel");
  const consolePanel = $("consolePanel");
  const consoleOutput = $("consoleOutput");
  const passCount = $("passCount");
  const runtimeMeta = $("runtimeMeta");
  const CONSOLE_EMPTY =
    "Console is empty. Press Run code or Run tests to see the output and errors here.";

  // Lines typed into the console are collected here and sent to Judge0 as stdin.
  // They are not echoed into the output: the console only shows what the program prints.
  let stdinLines = [];
  let consoleLog = [];

  // US-13: the sidebar is demo data here and is replaced by the session API
  // (/api/sessions/<id>/questions) when the page is opened for a real session.
  let QUESTIONS = [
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
    },
    {
      number: 4,
      title: "Two Sum",
      points: 5,
      difficulty: "Easy",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given an array of integers nums and an integer target, return the indices of the two numbers that add up to target. Each input has exactly one solution.",
      signature: "def twoSum(nums: List[int], target: int) -> List[int]:",
      starter: [
        "# Q4: Two Sum",
        "# Return the two indices that add up to target.",
        "class Solution:",
        "    def twoSum(self, nums, target):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "2 <= nums.length <= 10^4.",
        "Exactly one valid answer exists.",
        "Target complexity: O(N) time."
      ],
      samples: [
        { title: "Example 1 - Pair in the middle", input: "nums = [2,7,11,15], target = 9", output: "[0,1]", note: "" },
        { title: "Example 2 - Same value twice", input: "nums = [3,3], target = 6", output: "[0,1]", note: "" }
      ]
    },
    {
      number: 5,
      title: "Merge Intervals",
      points: 5,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given an array of intervals, merge all overlapping intervals and return the non-overlapping intervals that cover every input interval.",
      signature: "def merge(intervals: List[List[int]]) -> List[List[int]]:",
      starter: [
        "# Q5: Merge Intervals",
        "# Merge every overlapping interval.",
        "class Solution:",
        "    def merge(self, intervals):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= intervals.length <= 10^4.",
        "0 <= start <= end <= 10^4.",
        "Target complexity: O(N log N) time."
      ],
      samples: [
        { title: "Example 1 - Overlap", input: "intervals = [[1,3],[2,6],[8,10],[15,18]]", output: "[[1,6],[8,10],[15,18]]", note: "" },
        { title: "Example 2 - Touching intervals", input: "intervals = [[1,4],[4,5]]", output: "[[1,5]]", note: "Intervals that merely touch are merged." }
      ]
    },
    {
      number: 6,
      title: "Longest Substring Without Repeating Characters",
      points: 5,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given a string s, find the length of the longest substring that contains no repeated characters.",
      signature: "def lengthOfLongestSubstring(s: str) -> int:",
      starter: [
        "# Q6: Longest Substring Without Repeating Characters",
        "# Return the length of the longest unique-character substring.",
        "class Solution:",
        "    def lengthOfLongestSubstring(self, s):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "0 <= s.length <= 5 * 10^4.",
        "s consists of printable ASCII characters.",
        "Target complexity: O(N) time."
      ],
      samples: [
        { title: "Example 1 - Repeat at the end", input: "s = \"abcabcbb\"", output: "3", note: "\"abc\" is the longest substring." },
        { title: "Example 2 - Empty string", input: "s = \"\"", output: "0", note: "" }
      ]
    },
    {
      number: 7,
      title: "Binary Tree Level Order Traversal",
      points: 5,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given the root of a binary tree, return the values level by level, from left to right.",
      signature: "def levelOrder(root: Optional[TreeNode]) -> List[List[int]]:",
      starter: [
        "# Q7: Binary Tree Level Order Traversal",
        "# Return node values grouped by level.",
        "class Solution:",
        "    def levelOrder(self, root):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "The number of nodes is in the range [0, 2000].",
        "-1000 <= Node.val <= 1000.",
        "Target complexity: O(N) time."
      ],
      samples: [
        { title: "Example 1 - Three levels", input: "root = [3,9,20,null,null,15,7]", output: "[[3],[9,20],[15,7]]", note: "" },
        { title: "Example 2 - Empty tree", input: "root = []", output: "[]", note: "" }
      ]
    },
    {
      number: 8,
      title: "LRU Cache",
      points: 10,
      difficulty: "Hard",
      timeLimit: "1.5 s",
      memory: "256 MB",
      statement: "Design a cache with a fixed capacity that evicts the least recently used key when full. get and put must both run in O(1) average time.",
      signature: "class LRUCache:\n    def __init__(self, capacity: int): ...\n    def get(self, key: int) -> int: ...\n    def put(self, key: int, value: int) -> None: ...",
      starter: [
        "# Q8: LRU Cache",
        "# Implement get() and put() with O(1) average time.",
        "class LRUCache:",
        "    def __init__(self, capacity):",
        "        # your code here",
        "        pass",
        "",
        "    def get(self, key):",
        "        # your code here",
        "        pass",
        "",
        "    def put(self, key, value):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= capacity <= 3000.",
        "0 <= key, value <= 10^4.",
        "At most 2 * 10^5 calls to get and put."
      ],
      samples: [
        { title: "Example 1 - Eviction", input: "put(1,1), put(2,2), get(1), put(3,3), get(2)", output: "1, then -1", note: "Key 2 was evicted because it was least recently used." },
        { title: "Example 2 - Update recency", input: "put(1,1), put(2,2), get(1), put(1,10), get(1)", output: "1, then 10", note: "" }
      ]
    },
    {
      number: 9,
      title: "Number of Islands",
      points: 5,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given a 2D grid of '1' (land) and '0' (water), count the number of islands. An island is land connected horizontally or vertically.",
      signature: "def numIslands(grid: List[List[str]]) -> int:",
      starter: [
        "# Q9: Number of Islands",
        "# Count connected groups of land.",
        "class Solution:",
        "    def numIslands(self, grid):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "m == grid.length, n == grid[i].length.",
        "1 <= m, n <= 300.",
        "Target complexity: O(m * n) time."
      ],
      samples: [
        { title: "Example 1 - Three islands", input: "grid = [[\"1\",\"1\",\"0\"],[\"1\",\"0\",\"0\"],[\"0\",\"0\",\"1\"]]", output: "2", note: "" },
        { title: "Example 2 - No land", input: "grid = [[\"0\",\"0\"],[\"0\",\"0\"]]", output: "0", note: "" }
      ]
    },
    {
      number: 10,
      title: "Coin Change",
      points: 10,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given coin denominations and an amount, return the fewest coins needed to make that amount. Return -1 if it cannot be made.",
      signature: "def coinChange(coins: List[int], amount: int) -> int:",
      starter: [
        "# Q10: Coin Change",
        "# Return the minimum number of coins, or -1.",
        "class Solution:",
        "    def coinChange(self, coins, amount):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= coins.length <= 12.",
        "0 <= amount <= 10^4.",
        "Target complexity: O(amount * coins.length) time."
      ],
      samples: [
        { title: "Example 1 - Fewest coins", input: "coins = [1,2,5], amount = 11", output: "3", note: "5 + 5 + 1." },
        { title: "Example 2 - Impossible", input: "coins = [2], amount = 3", output: "-1", note: "" }
      ]
    },
    {
      number: 11,
      title: "Course Schedule",
      points: 5,
      difficulty: "Medium",
      timeLimit: "1.0 s",
      memory: "128 MB",
      statement: "Given the number of courses and prerequisite pairs, determine whether all courses can be finished. This is equivalent to detecting a cycle.",
      signature: "def canFinish(numCourses: int, prerequisites: List[List[int]]) -> bool:",
      starter: [
        "# Q11: Course Schedule",
        "# Return True if every course can be completed.",
        "class Solution:",
        "    def canFinish(self, numCourses, prerequisites):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= numCourses <= 2000.",
        "0 <= prerequisites.length <= 5000.",
        "Target complexity: O(V + E) time."
      ],
      samples: [
        { title: "Example 1 - No cycle", input: "numCourses = 2, prerequisites = [[1,0]]", output: "true", note: "" },
        { title: "Example 2 - Cycle", input: "numCourses = 2, prerequisites = [[1,0],[0,1]]", output: "false", note: "" }
      ]
    },
    {
      number: 12,
      title: "Trapping Rain Water",
      points: 5,
      difficulty: "Hard",
      timeLimit: "2.0 s",
      memory: "256 MB",
      statement: "Given elevation heights, compute how much rain water is trapped between the bars after it rains.",
      signature: "def trap(height: List[int]) -> int:",
      starter: [
        "# Q12: Trapping Rain Water",
        "# Return the total trapped water.",
        "class Solution:",
        "    def trap(self, height):",
        "        # your code here",
        "        pass",
        ""
      ].join("\n"),
      constraints: [
        "1 <= height.length <= 2 * 10^4.",
        "0 <= height[i] <= 10^5.",
        "Target complexity: O(N) time with O(1) extra space."
      ],
      samples: [
        { title: "Example 1 - Two basins", input: "height = [0,1,0,2,1,0,1,3,2,1,2,1]", output: "6", note: "" },
        { title: "Example 2 - No basin", input: "height = [4,2,3]", output: "1", note: "" }
      ]
    }
  ];

  const STATUS_LABELS = {
    not_started: "Not started",
    in_progress: "In progress",
    submitted: "Submitted"
  };

  // US-22: the seven grading statuses Judge0 can produce, in plain words and colours.
  const GRADE_LABELS = {
    "Accepted": "Accepted",
    "Wrong Answer": "Wrong answer",
    "Time Limit": "Too slow",
    "Memory Limit": "Memory limit",
    "Compile Error": "Compile error",
    "Runtime Error": "Runtime error",
    "Internal Error": "Grader problem"
  };

  const GRADE_TONE = {
    "Accepted": "pass",
    "Wrong Answer": "fail",
    "Time Limit": "warn",
    "Memory Limit": "warn",
    "Compile Error": "fail",
    "Runtime Error": "runtime",
    "Internal Error": "fault"
  };

  // Whole marks stay whole ("6 / 10"); fractions keep up to two decimals ("6.67 / 10").
  function formatPoints(value) {
    const number = Number(value);
    if (!isFinite(number)) return "0";
    return String(Math.round(number * 100) / 100);
  }

  const questionState = {};
  const lastSaved = {};
  let currentQuestion = 1;
  let sessionReady = false;

  function indexQuestionState() {
    Object.keys(questionState).forEach((key) => delete questionState[key]);
    Object.keys(lastSaved).forEach((key) => delete lastSaved[key]);
    QUESTIONS.forEach((question, index) => {
      questionState[question.number] = {
        code: question.savedCode != null ? question.savedCode : question.starter,
        stdinLines: [],
        consoleLog: [],
        status: question.status || (index === 0 ? "in_progress" : "not_started"),
        savedAt: question.savedAt || null,
        attempts: 0,
        submissionId: null,
        grade: null
      };
      if (question.savedAt) lastSaved[question.number] = questionState[question.number].code;
    });
  }
  indexQuestionState();

  // US-13: with a full exam the sidebar can be long, so it has a text filter
  // and an All / Open / Done status filter instead of listing everything at once.
  let questionQuery = "";
  let questionStatusFilter = "all";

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

  async function runOnServer(source, stdin, expectedOutput) {
    const payload = { code: source, stdin: stdin };
    if (expectedOutput) payload.expected_output = expectedOutput;
    const response = await fetch("/api/student/run", {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify(payload)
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

  // ── US-13 backend: load the exam session's questions ───────────────────────
  async function getJson(url) {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    });
    const data = await response.json().catch(() => ({}));
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      throw new Error("Please log in again.");
    }
    if (!response.ok) {
      throw new Error(data.message || "This exam is no longer available.");
    }
    return data;
  }

  // ── US-16: auto-save snapshots to the server ───────────────────────────────
  // Every save is a new snapshot; the server stamps saved_at with its own clock and
  // refuses saves once the deadline has passed.
  const AUTOSAVE_INTERVAL_MS = 5000;
  const savingNumbers = new Set();
  let autosaveTimer = null;

  function setAutosaveStatus(text, kind) {
    const badge = $("autosave");
    if (!badge) return;
    badge.textContent = text;
    badge.className = "autosave" + (kind ? " is-" + kind : "");
  }

  function formatSavedTime(iso) {
    if (!iso) return "";
    const hasZone = /Z$|[+-]\d{2}:?\d{2}$/.test(iso);
    const when = new Date(hasZone ? iso : iso + "Z");
    if (isNaN(when.getTime())) return "";
    return when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function saveUrl(number) {
    return "/api/sessions/" + SESSION_ID + "/questions/" +
      QUESTIONS[number - 1].id + "/code";
  }

  function showSavedStatus(number) {
    const state = stateFor(number);
    const time = state && state.savedAt ? formatSavedTime(state.savedAt) : "";
    if (time) setAutosaveStatus("Saved " + time, "saved");
    else setAutosaveStatus("Auto-save on");
  }

  async function saveCode(number) {
    if (!SESSION_ID || savingNumbers.has(number)) return false;
    const state = stateFor(number);
    // A submitted answer is final (US-18); there is no draft left to auto-save.
    if (!state || state.status === "submitted") return true;
    const source = state.code;
    if (lastSaved[number] === source) return true;

    savingNumbers.add(number);
    setAutosaveStatus("Saving…", "muted");
    try {
      const response = await fetch(saveUrl(number), {
        method: "PUT",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ code: source })
      });
      const data = await response.json().catch(() => ({}));
      if (response.status === 409) {
        stopAutosave();
        setAutosaveStatus("Auto-save stopped — time is up.", "warn");
        return false;
      }
      if (!response.ok) {
        throw new Error(data.message || "The code could not be saved.");
      }
      lastSaved[number] = source;
      state.savedAt = data.saved_at || state.savedAt;
      if (number === currentQuestion) {
        const time = formatSavedTime(data.saved_at);
        setAutosaveStatus(time ? "Saved " + time : "Saved", "saved");
      }
      return true;
    } catch (error) {
      if (number === currentQuestion) setAutosaveStatus("Not saved — retrying", "warn");
      return false;
    } finally {
      savingNumbers.delete(number);
    }
  }

  function startAutosave() {
    if (!SESSION_ID || autosaveTimer) return;
    autosaveTimer = setInterval(() => { saveCode(currentQuestion); }, AUTOSAVE_INTERVAL_MS);
  }

  function stopAutosave() {
    if (!autosaveTimer) return;
    clearInterval(autosaveTimer);
    autosaveTimer = null;
  }

  function saveBeforeLeaving() {
    if (!sessionReady) return;
    saveCurrentQuestion();
    const state = currentState();
    if (!state || state.status === "submitted") return;
    if (lastSaved[currentQuestion] === state.code) return;
    // keepalive lets the request finish while the page is going away.
    fetch(saveUrl(currentQuestion), {
      method: "PUT",
      keepalive: true,
      credentials: "same-origin",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify({ code: state.code })
    }).catch(() => {});
  }

  function sessionQuestionFromApi(summary, detail) {
    const samples = (detail.sample_tests || []).map((test, index) => ({
      title: "Sample " + (index + 1),
      input: test.stdin || "(no input)",
      output: test.expected_output || "(no output)",
      // Run tests sends the raw values to Judge0; the labels above are only for display.
      rawInput: test.stdin || "",
      rawOutput: test.expected_output || "",
      note: ""
    }));
    const memoryKb = Number(detail.memory_limit) || 0;
    return {
      id: detail.id,
      number: summary.number,
      title: detail.title,
      points: Number(detail.points),
      difficulty: "",
      timeLimit: detail.cpu_limit ? detail.cpu_limit + " s" : "",
      memory: memoryKb ? Math.round(memoryKb / 1024) + " MB" : "",
      statement: detail.statement || "",
      signature: "",
      starter: detail.starter_code || "",
      constraints: [],
      samples: samples,
      hiddenTestCount: Number(detail.hidden_test_count) || 0,
      savedCode: typeof detail.saved_code === "string" ? detail.saved_code : null,
      savedAt: detail.saved_at || null,
      status: summary.status || "not_started"
    };
  }

  async function loadSessionQuestions(sessionId) {
    const base = "/api/sessions/" + sessionId + "/questions";
    const list = await getJson(base);
    const details = await Promise.all(
      list.map((item) => getJson(base + "/" + item.id)));
    return list.map((summary, index) => sessionQuestionFromApi(summary, details[index]));
  }

  async function bootSession() {
    const loaded = await loadSessionQuestions(SESSION_ID);
    if (!loaded.length) throw new Error("This exam has no questions yet.");

    QUESTIONS = loaded;
    indexQuestionState();
    currentQuestion = 1;
    editor.open(currentQuestion, currentState().code);

    const title = workspaceRoot.dataset.examTitle;
    if (title && $("examTitle")) $("examTitle").textContent = title;

    sessionReady = true;
    showSavedStatus(currentQuestion);
    startAutosave();
    startSessionTimer();
  }

  function formatClock(totalSeconds) {
    const safe = Math.max(0, totalSeconds);
    const hours = Math.floor(safe / 3600);
    const minutes = Math.floor((safe % 3600) / 60);
    const seconds = safe % 60;
    const mm = String(minutes).padStart(2, "0");
    const ss = String(seconds).padStart(2, "0");
    return hours ? hours + ":" + mm + ":" + ss : mm + ":" + ss;
  }

  function startSessionTimer() {
    if (SESSION_SECONDS === null) return;
    let remaining = SESSION_SECONDS;
    const timer = $("examTimer");
    if (!timer) return;
    const paint = () => { timer.textContent = formatClock(remaining); };
    paint();
    setInterval(() => {
      remaining = Math.max(0, remaining - 1);
      paint();
    }, 1000);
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

    card.append(el("span", "pill " + (ok ? "pill-green" : "pill-red"), ok ? "PASS" : "FAIL"));
    return card;
  }

  // Run tests: one console block per sample, with the same stdout/stderr detail.
  function consoleTestReport(sample, result) {
    const lines = [
      "$ python3 solution.py < " + sample.title,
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

  // Run tests: one banner that states the overall PASS/FAIL before the per-sample cards.
  function runSummary(passed, count, totalTime) {
    const ok = passed === count;
    const banner = el("div", "run-summary " + (ok ? "is-pass" : "is-fail"));
    banner.append(el("span", "run-summary-verdict", ok ? "PASS" : "FAIL"));
    banner.append(el("span", "run-summary-text",
      passed + " of " + count + " sample test" + (count === 1 ? "" : "s") + " passed" +
      (ok ? "" : " · " + (count - passed) + " failed")));
    banner.append(el("span", "run-summary-time", totalTime + " ms"));
    return banner;
  }

  // Run tests: the sample's title, PASS/FAIL badge and its input/expected/actual values.
  function sampleResultCard(sample, result) {
    const ok = result.status === "Accepted";
    const wrap = el("div", "sample-result " + (ok ? "is-pass" : "is-fail"));
    const head = el("div", "sample-result-head");
    head.append(el("h3", null, sample.title));
    head.append(el("span", "verdict " + (ok ? "verdict-pass" : "verdict-fail"), ok ? "PASS" : "FAIL"));
    wrap.append(head);
    wrap.append(resultCard(result));
    const list = el("dl");
    [["Input", sample.input],
     ["Expected", sample.output],
     ["Your output", result.stdout ? result.stdout.replace(/\n$/, "") : "(no output)"]
    ].forEach(([label, value]) => {
      list.append(el("dt", null, label));
      list.append(el("dd", null, value));
    });
    wrap.append(list);
    return wrap;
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
    state.code = editor.getValue();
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
      passCount.classList.remove("all-pass", "has-fail");
    }
    if (runtimeMeta) runtimeMeta.textContent = "Runtime: –";
  }

  function questionMatchesFilter(question) {
    const state = stateFor(question.number);
    if (questionStatusFilter === "open" && state.status === "submitted") return false;
    if (questionStatusFilter === "done" && state.status !== "submitted") return false;

    const query = questionQuery.trim().toLowerCase();
    if (!query) return true;
    return String(question.number).indexOf(query) !== -1
      || ("q" + question.number).indexOf(query) !== -1
      || question.title.toLowerCase().indexOf(query) !== -1;
  }

  function syncQuestionFilterControls() {
    const input = $("questionFilter");
    if (input && input.value !== questionQuery) input.value = questionQuery;
    document.querySelectorAll("[data-status-filter]").forEach((button) => {
      const isActive = button.dataset.statusFilter === questionStatusFilter;
      button.classList.toggle("is-active", isActive);
      button.setAttribute("aria-pressed", String(isActive));
    });
  }

  function selectQuestion(number) {
    if (!questionState[number] || number === currentQuestion) return;

    const leaving = currentQuestion;
    saveCurrentQuestion();
    if (sessionReady) saveCode(leaving);
    currentQuestion = number;
    const state = currentState();

    // Never leave the student looking at a list where their question is hidden.
    if (!questionMatchesFilter(currentQuestionData())) {
      questionQuery = "";
      questionStatusFilter = "all";
      syncQuestionFilterControls();
    }

    // The editor keeps one model per question, so the starter code is only used the
    // first time a question is opened; after that the student's own text comes back.
    editor.open(number, state.code);
    stdinLines = state.stdinLines.slice();
    consoleLog = state.consoleLog.slice();

    updateQueuedInput();
    renderConsole();
    if (state.grade) {
      renderGradedResults();
    } else {
      resetResultsPanel("Switch tabs or press Run tests to check Q" + number + ".");
    }
    renderQuestionSidebar();
    renderProblem();
    renderSubmissionFacts();
    activateTab("results");
    if (sessionReady) showSavedStatus(number);
    editor.focus();
  }

  function renderQuestionSidebar() {
    const list = $("questionList");
    if (!list) return;

    const visible = QUESTIONS.filter(questionMatchesFilter);
    const filtered = questionQuery.trim() !== "" || questionStatusFilter !== "all";

    if ($("questionCount")) {
      $("questionCount").textContent = filtered
        ? visible.length + " of " + QUESTIONS.length
        : String(QUESTIONS.length);
    }
    if ($("questionEmpty")) {
      $("questionEmpty").hidden = visible.length > 0;
    }

    const fragment = document.createDocumentFragment();
    visible.forEach((question) => {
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

    const current = list.querySelector(".question-item.is-current");
    if (current && typeof current.scrollIntoView === "function") {
      current.scrollIntoView({ block: "nearest" });
    }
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
      : question.difficulty === "Medium" ? "pill-amber"
      : question.difficulty === "Hard" ? "pill-red" : "pill-blue";
    badge.className = "pill " + badgeColour;
    badge.textContent = question.difficulty
      ? question.difficulty + " · " + question.points + " pts"
      : question.points + " pts";

    if ($("problemTimeLimit")) $("problemTimeLimit").textContent = question.timeLimit || "–";
    if ($("problemMemory")) $("problemMemory").textContent = question.memory || "–";
    if ($("timeLimitMeta")) $("timeLimitMeta").hidden = !question.timeLimit;
    if ($("memoryMeta")) $("memoryMeta").hidden = !question.memory;
    $("problemStatement").textContent = question.statement;

    // Demo questions carry a signature and constraints; the session API does not.
    if ($("signatureBlock")) $("signatureBlock").hidden = !question.signature;
    if (question.signature) $("problemSignature").textContent = question.signature;

    if ($("constraintsBlock")) $("constraintsBlock").hidden = !question.constraints.length;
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
    if (!question.samples.length) {
      fragment.append(el("p", "notice", "No sample tests for this question."));
    }
    samples.replaceChildren(fragment);

    if ($("hiddenTestsNote")) {
      const hidden = question.hiddenTestCount || 0;
      $("hiddenTestsNote").hidden = hidden === 0;
      $("hiddenTestsNote").textContent = hidden
        ? hidden + (hidden === 1 ? " hidden test is" : " hidden tests are") +
          " used for grading. They never appear here."
        : "";
    }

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
    const grade = state.grade;

    if ($("lastStatus")) {
      if (grade) {
        let colour = "pill-amber";
        let label = "Grading…";
        if (grade.status === "graded") {
          const passed = Number(grade.tests_passed) || 0;
          const total = Number(grade.tests_total) || 0;
          label = "Graded";
          colour = total > 0 && passed === total ? "pill-green"
            : passed > 0 ? "pill-amber" : "pill-red";
        } else if (grade.status === "error") {
          label = "Not scored";
          colour = "pill-red";
        }
        $("lastStatus").replaceChildren(el("span", "pill " + colour, label));
      } else {
        const colour = state.status === "submitted" ? "pill-green"
          : state.status === "in_progress" ? "pill-amber" : "pill-blue";
        $("lastStatus").replaceChildren(
          el("span", "pill " + colour, STATUS_LABELS[state.status]));
      }
    }
    if ($("lastScore")) {
      if (grade && grade.status === "graded") {
        $("lastScore").textContent = formatPoints(grade.auto_score) + " / "
          + formatPoints(grade.max_points);
      } else if (grade) {
        $("lastScore").textContent = "–";
      } else {
        $("lastScore").textContent = state.status === "submitted" ? "Pending" : "–";
      }
    }
  }

  // ── US-22: poll the grading queue for a submitted answer ──────────────────
  // The worker grades the queued row (US-20). The page asks GET /api/submissions/<id>
  // every 3 seconds until the submission is graded or has errored.
  const POLL_MS = 3000;
  const pollTimers = {};   // question number -> { submissionId, timer }

  function stopPolling(questionNumber) {
    const entry = pollTimers[questionNumber];
    if (!entry) return;
    clearTimeout(entry.timer);
    delete pollTimers[questionNumber];
  }

  function stopAllPolling() {
    Object.keys(pollTimers).forEach((key) => stopPolling(Number(key)));
  }

  function startPolling(questionNumber, submissionId) {
    const existing = pollTimers[questionNumber];
    if (existing && existing.submissionId === submissionId) return;   // already polling it
    if (existing) clearTimeout(existing.timer);

    const entry = { submissionId: submissionId, timer: null };
    pollTimers[questionNumber] = entry;

    const poll = async () => {
      if (pollTimers[questionNumber] !== entry) return;   // stopped meanwhile
      let body = null;
      try {
        body = await getJson("/api/submissions/" + submissionId);
      } catch (error) {
        // A dropped connection is not a grading failure: keep trying quietly.
        entry.timer = setTimeout(poll, POLL_MS);
        return;
      }
      if (pollTimers[questionNumber] !== entry) return;

      const state = stateFor(questionNumber);
      if (state) state.grade = body;
      if (questionNumber === currentQuestion) {
        renderSubmissionFacts();
        renderGradedResults();
      }
      if (body && (body.status === "graded" || body.status === "error")) {
        delete pollTimers[questionNumber];
        return;
      }
      entry.timer = setTimeout(poll, POLL_MS);
    };

    entry.timer = setTimeout(poll, POLL_MS);
  }

  // Placeholder for now: shows the raw grading status from the polled submission.
  function renderGradedResults() {
    const state = currentState();
    if (!resultsPanel || !state || !state.grade) return;
    const grade = state.grade;

    if (grade.status === "error") {
      resultsPanel.replaceChildren(el("p", "notice",
        "This submission could not be scored. It was not marked wrong."));
      if (passCount) {
        passCount.textContent = "–";
        passCount.classList.remove("all-pass", "has-fail");
      }
      return;
    }
    if (grade.status !== "graded") {
      resultsPanel.replaceChildren(el("p", "notice", "Grading your submission…"));
      if (passCount) {
        passCount.textContent = "…";
        passCount.classList.remove("all-pass", "has-fail");
      }
      return;
    }

    const passed = Number(grade.tests_passed) || 0;
    const total = Number(grade.tests_total) || 0;
    const allPass = total > 0 && passed === total;

    const summary = el("div", "grade-summary");
    summary.append(el("strong", null,
      "Score " + formatPoints(grade.auto_score) + " / " + formatPoints(grade.max_points)));
    summary.append(el("span", null, " — " + passed + " of " + total + " test"
      + (total === 1 ? "" : "s") + " passed"));

    // Only the test position, its hidden flag and the status are shown: never the
    // hidden test's input, expected output, or the student's output.
    const rows = (grade.results || []).map((result) => {
      const row = el("div", "result-card" + (result.status === "Accepted" ? "" : " is-fail"));
      row.append(el("span", "result-name",
        (result.is_hidden ? "Hidden test " : "Test ") + result.position));
      row.append(el("span", "result-badge tone-" + (GRADE_TONE[result.status] || "fault"),
        GRADE_LABELS[result.status] || result.status));
      return row;
    });
    resultsPanel.replaceChildren(summary, ...rows);
    if (passCount) {
      passCount.textContent = passed + "/" + total;
      passCount.classList.toggle("all-pass", allPass);
      passCount.classList.toggle("has-fail", !allPass);
    }
  }

  // ── Event: Run code ────────────────────────────────────────────────────────
  let running = false;

  async function onRunCode() {
    const source = editor.getValue();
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
    passCount.classList.remove("all-pass", "has-fail");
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
      passCount.classList.remove("all-pass", "has-fail");
      runtimeMeta.textContent = "Runtime: –";
      showToast(error.message, "error");
    } finally {
      running = false;
      if (runBtn) runBtn.disabled = false;
    }
  }

  // ── Event: Run tests (the visible sample tests only) ───────────────────────
  async function onRunTests() {
    const source = editor.getValue();
    if (!source.trim()) {
      showToast("Write some code first.", "error");
      return;
    }
    const question = currentQuestionData();
    const samples = (question && question.samples) || [];
    if (!samples.length) {
      showToast("This question has no sample tests.", "error");
      return;
    }
    if (running) return;
    running = true;

    currentState().code = source;
    markInProgress();

    const runBtn = $("runCode");
    const runTestsBtn = $("runTests");
    if (runBtn) runBtn.disabled = true;
    if (runTestsBtn) runTestsBtn.disabled = true;

    const count = samples.length;
    resultsPanel.replaceChildren(
      el("p", "notice", "Running " + count + " sample test" + (count === 1 ? "" : "s") + "…"));
    consoleLog.push("\n$ python3 solution.py < " + count + " sample test" +
      (count === 1 ? "" : "s") + "\nRunning in the Judge0 sandbox…");
    renderConsole();
    passCount.textContent = "…";
    passCount.classList.remove("all-pass", "has-fail");
    runtimeMeta.textContent = "Runtime: running…";
    activateTab("results");

    let passed = 0;
    let totalTime = 0;
    const cards = [];
    const reports = [];
    try {
      for (let i = 0; i < samples.length; i += 1) {
        const sample = samples[i];
        const stdin = sample.rawInput !== undefined ? sample.rawInput : sample.input;
        const expected = sample.rawOutput !== undefined ? sample.rawOutput : sample.output;
        const result = await runOnServer(source, stdin, expected);
        if (result.status === "Accepted") passed += 1;
        totalTime += Number(result.time_ms) || 0;
        cards.push(sampleResultCard(sample, result));
        reports.push(consoleTestReport(sample, result));
      }
      resultsPanel.replaceChildren(runSummary(passed, count, totalTime), ...cards);
      passCount.textContent = passed + "/" + count;
      passCount.classList.toggle("all-pass", passed === count);
      passCount.classList.toggle("has-fail", passed < count);
      runtimeMeta.textContent = "Runtime: " + totalTime + " ms · " + passed + "/" + count + " passed";
      finishRun(reports.join("\n\n"));
    } catch (error) {
      resultsPanel.replaceChildren(el("p", "notice", error.message));
      finishRun("$ python3 solution.py\nError: " + error.message);
      passCount.textContent = "–";
      passCount.classList.remove("all-pass", "has-fail");
      runtimeMeta.textContent = "Runtime: –";
      showToast(error.message, "error");
    } finally {
      running = false;
      if (runBtn) runBtn.disabled = false;
      if (runTestsBtn) runTestsBtn.disabled = false;
    }
  }

  // ── Event: Reset code ─────────────────────────────────────────────────────
  function onResetCode() {
    const state = currentState();
    state.code = currentQuestionData().starter;
    state.stdinLines = [];
    state.consoleLog = [];
    if (state.status !== "submitted") state.status = "not_started";

    // setValue keeps the reset undoable: Ctrl+Z brings the student's code back.
    applyingProgrammaticChange = true;
    try {
      editor.setValue(state.code);
    } finally {
      applyingProgrammaticChange = false;
    }
    stdinLines = [];
    consoleLog = [];
    updateQueuedInput();
    renderConsole();
    resetResultsPanel("Code reset. Write your solution and press Run tests.");
    renderQuestionSidebar();
    renderSubmissionFacts();
    if (sessionReady) saveCode(currentQuestion);
    editor.focus();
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
  async function onSubmitSolution() {
    const source = editor.getValue();
    if (!source.trim()) {
      showToast("Write some code before submitting.", "error");
      return;
    }
    const question = currentQuestionData();
    if (!SESSION_ID || !question.id) {
      showToast("Open your exam from the dashboard so this answer can be saved.", "error");
      return;
    }
    const submittedNumber = currentQuestion;
    saveCurrentQuestion();

    const button = $("submitSolution");
    if (button) button.disabled = true;
    try {
      // US-20/US-22: queue the answer for the grading worker; nothing runs in Flask.
      const response = await fetch("/api/submissions", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({
          session_id: SESSION_ID,
          question_id: question.id,
          code: source
        })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.message || "That answer could not be submitted.");

      const state = stateFor(submittedNumber);
      state.attempts += 1;
      state.status = "submitted";
      state.submissionId = data.submission_id;
      state.grade = null;
      renderQuestionSidebar();
      renderSubmissionFacts();
      // The worker grades the queued row; poll GET /api/submissions/<id> until it is done.
      startPolling(submittedNumber, data.submission_id);
      const remaining = unansweredQuestions();
      if (remaining.length) {
        showToast("Q" + submittedNumber + " submitted. " + remaining.length
          + " still open — opening Q" + remaining[0].number + ".", "success");
        selectQuestion(remaining[0].number);
      } else {
        showToast("Q" + submittedNumber
          + " submitted. Every question is done — use Submit Exam to finish.", "success");
      }
    } catch (error) {
      showToast(error.message, "error");
    } finally {
      if (button) button.disabled = false;
    }
  }

  // ── Event: Submit exam (US-18) ────────────────────────────────────────────
  function unansweredQuestions() {
    return QUESTIONS.filter((question) => stateFor(question.number).status !== "submitted");
  }

  function lockWorkspace() {
    editor.setReadOnly(true);   // US-14 editor API (was code.readOnly on the old textarea)
    stopAllPolling();
    ["runCode", "runTests", "resetCode", "submitSolution", "submitExam"].forEach((id) => {
      const button = $(id);
      if (button) button.disabled = true;
    });
    QUESTIONS.forEach((question) => {
      questionState[question.number].status = "submitted";
    });
    renderQuestionSidebar();
    renderSubmissionFacts();
  }

  async function onSubmitExam() {
    if (!SESSION_ID) {
      showToast("Open your exam from the dashboard so it can be submitted.", "error");
      return;
    }
    if (!QUESTIONS.some((question) => question.id)) {
      showToast("This exam has no questions to submit.", "error");
      return;
    }
    saveCurrentQuestion();

    // US-18: every question must be submitted on its own before the exam can be ended.
    const pending = unansweredQuestions();
    if (pending.length) {
      const listed = pending.slice(0, 3).map((question) => "Q" + question.number).join(", ")
        + (pending.length > 3 ? " and " + (pending.length - 3) + " more" : "");
      showToast("Submit each question before ending the exam. Still open: " + listed
        + ".", "error");
      selectQuestion(pending[0].number);
      return;
    }
    if (!window.confirm("Submit the exam now? You cannot reopen it after submitting.")) return;

    const button = $("submitExam");
    if (button) button.disabled = true;
    try {
      const answers = QUESTIONS
        .filter((question) => question.id)
        .map((question) => ({ question_id: question.id, code: stateFor(question.number).code }));
      const response = await fetch("/api/sessions/" + SESSION_ID + "/submit", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ answers: answers })
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.message || "The exam could not be submitted.");

      lockWorkspace();
      showToast("Exam submitted. Your answers were saved.", "success");
      setTimeout(() => { location.href = "/student/dashboard"; }, 1500);
    } catch (error) {
      if (button) button.disabled = false;
      showToast(error.message, "error");
    }
  }

  // ── Wire up events ────────────────────────────────────────────────────────
  document.addEventListener("DOMContentLoaded", async () => {
    // US-14: create the locked-down editor first; everything below uses it.
    // If Monaco cannot load (CDN blocked or slow), this returns the plain textarea instead.
    editor = await CodeExamEditor.create({ host: $("editor"), fallback: code, mode: "exam" });
    window.__examEditor = editor;   // for the US-14 console check (guide 6.3)
    if (editor.kind === "textarea") {
      showToast("Simple editor in use (syntax colours unavailable).", "error");
    }

    if (SESSION_ID) {
      try {
        await bootSession();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    editor.open(currentQuestion, currentState().code);
    updateQueuedInput();
    renderConsole();
    resetResultsPanel("Write your solution, then press Run tests.");
    renderQuestionSidebar();
    renderProblem();
    renderSubmissionFacts();
    syncQuestionFilterControls();

    const filterInput = $("questionFilter");
    if (filterInput) {
      filterInput.addEventListener("input", () => {
        questionQuery = filterInput.value;
        renderQuestionSidebar();
      });
      filterInput.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
          filterInput.value = "";
          questionQuery = "";
          renderQuestionSidebar();
          return;
        }
        if (event.key !== "Enter") return;
        // Enter jumps to the first question that matches, then clears the filter.
        event.preventDefault();
        const list = $("questionList");
        const first = list && list.querySelector("[data-question]");
        if (!first) return;
        const target = Number(first.dataset.question);
        questionQuery = "";
        filterInput.value = "";
        if (target === currentQuestion) {
          renderQuestionSidebar();
          syncQuestionFilterControls();
        } else {
          selectQuestion(target);
        }
      });
    }

    document.querySelectorAll("[data-status-filter]").forEach((button) => {
      button.addEventListener("click", () => {
        questionStatusFilter = button.dataset.statusFilter;
        syncQuestionFilterControls();
        renderQuestionSidebar();
      });
    });

    const runBtn = $("runCode");
    const runTestsBtn = $("runTests");
    const resetBtn = $("resetCode");
    const submitBtn = $("submitSolution");
    const submitExamBtn = $("submitExam");
    const resultsTab = $("resultsTab");
    const consoleTab = $("consoleTab");

    if (runBtn) runBtn.addEventListener("click", onRunCode);
    if (runTestsBtn) runTestsBtn.addEventListener("click", onRunTests);
    if (resetBtn) resetBtn.addEventListener("click", onResetCode);
    if (submitBtn) submitBtn.addEventListener("click", onSubmitSolution);
    if (submitExamBtn) submitExamBtn.addEventListener("click", onSubmitExam);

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

    editor.onChange((text) => {
      if (applyingProgrammaticChange) return;
      currentState().code = text;
      markInProgress();
      if (sessionReady && lastSaved[currentQuestion] !== text) {
        setAutosaveStatus("Unsaved changes", "muted");
      }
    });
    // Inside Monaco, Ctrl/Cmd+Enter would insert a line, so the editor handles it itself.
    editor.addShortcut("run", onRunTests);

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

    // Cmd/Ctrl + Enter runs the sample tests when focus is outside the editor. If the
    // editor already handled the key it is marked defaultPrevented, so it never runs twice.
    document.addEventListener("keydown", (event) => {
      if (event.defaultPrevented) return;
      if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
        event.preventDefault();
        onRunTests();
      }
    });

    // US-16: a crash or reload should not lose the last few keystrokes.
    window.addEventListener("pagehide", saveBeforeLeaving);
    window.addEventListener("beforeunload", stopAllPolling);
  });
})();
