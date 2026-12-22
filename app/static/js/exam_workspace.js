// US-15 live console: "Run code" runs the student's Python in this browser with Pyodide
// (python_console.js + python_worker.js), like a terminal in VS Code: output appears as it
// is printed and input() waits for the student to type in the console. If the browser
// cannot run it (no cross-origin isolation, or Pyodide fails to load), Run code falls back
// to the server: /api/student/run in the Judge0 sandbox, with input typed up front.
// Run tests and Submit always use Judge0 on the server, which is what grades the exam.
// US-14: code is typed in the locked-down editor from editor.js. Use the `editor` API
// (open, getValue, setValue, onChange, setReadOnly, focus) instead of `code.value`.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const workspaceRoot = $("workspaceRoot");
  // US-30/US-32: the same workspace renders exam sessions, single-question practice and homework.
  const WORKSPACE_MODE = workspaceRoot ? workspaceRoot.dataset.mode : "";
  const HOMEWORK_ID = workspaceRoot ? workspaceRoot.dataset.homeworkId || "" : "";
  const HOMEWORK_MODE = Boolean(HOMEWORK_ID);
  const PRACTICE_SET_ID = workspaceRoot ? workspaceRoot.dataset.practiceSetId || "" : "";
  const PRACTICE_SET_MODE = Boolean(PRACTICE_SET_ID) || WORKSPACE_MODE === "practice_set";
  const PRACTICE_MODE = workspaceRoot
    ? workspaceRoot.dataset.mode === "practice" && !HOMEWORK_MODE && !PRACTICE_SET_MODE
    : false;
  const UNTIMED_MODE = PRACTICE_MODE || HOMEWORK_MODE || PRACTICE_SET_MODE;
  const PRACTICE_QUESTION_ID = workspaceRoot ? workspaceRoot.dataset.questionId || "" : "";
  const HOMEWORK_ID = workspaceRoot ? workspaceRoot.dataset.homeworkId || "" : "";
  const IS_HOMEWORK = Boolean(HOMEWORK_ID);
  const SESSION_ID = workspaceRoot ? workspaceRoot.dataset.sessionId : "";
  const SESSION_SECONDS = workspaceRoot && workspaceRoot.dataset.secondsLeft !== ""
    ? Number(workspaceRoot.dataset.secondsLeft)
    : null;
  const SESSION_SYNC_INTERVAL_MS = 30000;   // US-09: pick up a teacher's time extension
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

  // Server fallback only: lines typed into the console are collected here and sent to
  // Judge0 as stdin. In the live console the program asks for each line itself.
  let stdinLines = [];
  let consoleLog = [];

  // US-15 live console settings, from the page.
  const PYTHON_WORKER_URL = workspaceRoot ? workspaceRoot.dataset.pythonWorker || "" : "";
  const PYODIDE_URL = workspaceRoot ? workspaceRoot.dataset.pyodideUrl || "" : "";
  const RUN_TIME_LIMIT_S = workspaceRoot ? Number(workspaceRoot.dataset.runTimeLimit) || null : null;
  let python = null;      // CodeExamPython runner, or null when Run code uses the server
  let liveRun = null;     // the live run in progress: { number, block, pendingInput }

  // US-13: the sidebar is demo data here and is replaced by the session API
  // (/api/sessions/<id>/resume) when the page is opened for a real session.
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

  // US-30/US-32: practice and homework must never fall back to the demo exam questions.
  if (UNTIMED_MODE) QUESTIONS = [];

  const STATUS_LABELS = {
    not_started: "Not started",
    in_progress: "In progress",
    submitted: "Submitted"
  };

  // US-20: an answer is submitted to the queue first; these are the worker's states.
  const GRADE_LABELS = {
    queued: "Queued",
    running: "Grading",
    graded: "Graded",
    error: "Error"
  };
  const GRADE_PILLS = {
    queued: "pill-blue",
    running: "pill-amber",
    graded: "pill-green",
    error: "pill-red"
  };
  const POLL_MS = 3000;
  const pollTimers = {};   // question number -> { submissionId, timer }

  // US-22: the seven grading statuses Judge0 can produce, in plain words and colours.
  const RESULT_LABELS = {
    "Accepted": "Accepted",
    "Wrong Answer": "Wrong answer",
    "Time Limit": "Too slow",
    "Memory Limit": "Memory limit",
    "Compile Error": "Compile error",
    "Runtime Error": "Runtime error",
    "Internal Error": "Grader problem"
  };

  const RESULT_TONES = {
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
  let homeworkReady = false;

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
        submissionId: question.submissionId || null,
        gradeStatus: question.gradeStatus || null,
        autoScore: question.autoScore != null ? question.autoScore : null,
        testsPassed: question.testsPassed != null ? question.testsPassed : null,
        testsTotal: question.testsTotal != null ? question.testsTotal : null,
        grade: null,
        attempts: 0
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

  function submitButton() {
    return $(UNTIMED_MODE ? "submitAttempt" : "submitSolution");
  }

  function submitLabel() {
    return $(UNTIMED_MODE ? "submitAttemptLabel" : "submitSolutionLabel");
  }

  // US-27/US-17: report monitored signals to the teacher's live monitor. Fire-and-forget:
  // a failed POST is queued and retried when the browser comes back online, and it never
  // interrupts the editor or autosave.
  const pendingEvents = [];

  function recordIntegrityEvent(eventType, detail) {
    if (!SESSION_ID) return Promise.resolve();
    const event = { event_type: eventType, detail: detail || null };
    return fetch("/api/sessions/" + SESSION_ID + "/events", {
      method: "POST",
      credentials: "same-origin",
      keepalive: true,
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify(event)
    }).then((response) => {
      if (!response.ok) throw new Error("Integrity event not stored.");
    }).catch(() => {
      pendingEvents.push(event);
    });
  }

  function startIntegrityMonitor() {
    if (!SESSION_ID) return;
    let lastTabBlurAt = 0;

    function noteTabBlur(detail) {
      const now = Date.now();
      if (now - lastTabBlurAt < 1000) return;   // one tab switch can fire blur + visibilitychange
      lastTabBlurAt = now;
      recordIntegrityEvent("tab_blur", detail);
    }

    document.addEventListener("visibilitychange", () => {
      if (document.hidden) noteTabBlur("Switched away from the exam tab");
    });
    window.addEventListener("blur", () => {
      if (!document.hidden) noteTabBlur("Exam window lost focus");
    });
    document.addEventListener("fullscreenchange", () => {
      if (document.fullscreenElement || workspaceIsLocked) return;
      recordIntegrityEvent("fullscreen_exit", "Left fullscreen");
      askForFullscreen("You left full screen, and this was recorded. Your code and timer are "
        + "not affected.");
    });

    function inEditor(target) {
      return Boolean(target && typeof target.closest === "function"
        && target.closest("#editor, #code, .monaco-editor"));
    }
    // Capture phase: the editor must not see the event before it is cancelled here.
    document.addEventListener("paste", (event) => {
      const editorPaste = inEditor(event.target);
      if (editorPaste) blockInsert(event);
      recordIntegrityEvent("paste_attempt",
        "Paste attempted in " + (editorPaste ? "code editor" : "exam page"));
    }, true);
    document.addEventListener("drop", (event) => {
      if (!inEditor(event.target)) return;
      blockInsert(event);
      recordIntegrityEvent("paste_attempt", "Text dropped into code editor");
    }, true);

    function blockInsert(event) {
      event.preventDefault();
      event.stopImmediatePropagation();
      showToast("Pasting is turned off during the exam. Please type your code.", "error");
    }

    askForFullscreen("This exam is meant to be taken in full screen. Leaving full screen is "
      + "recorded for your teacher. Your timer is already running.");
  }

  // Ask with the page's own dialog. Resolves true for the confirm button, otherwise false.
  let closeExamDialog = () => {};

  function askInPage(options) {
    closeExamDialog();          // one question at a time; the older one counts as "no"
    const dialog = $("examDialog");
    const confirmButton = $("examDialogConfirm");
    const cancelButton = $("examDialogCancel");
    $("examDialogTitle").textContent = options.title;
    $("examDialogText").textContent = options.message;
    confirmButton.textContent = options.confirmLabel;
    cancelButton.textContent = options.cancelLabel;

    return new Promise((resolve) => {
      function close(answer) {
        dialog.hidden = true;
        dialog.onkeydown = confirmButton.onclick = cancelButton.onclick = null;
        closeExamDialog = () => {};
        resolve(answer);
      }
      closeExamDialog = () => close(false);
      confirmButton.onclick = () => close(true);
      cancelButton.onclick = () => close(false);
      dialog.onkeydown = (event) => {
        event.stopPropagation();       // no page shortcuts (Run tests) behind the dialog
        if (event.key === "Escape") close(false);
        if (event.key === "Tab") {     // keep the keyboard inside the dialog
          event.preventDefault();
          (document.activeElement === confirmButton ? cancelButton : confirmButton).focus();
        }
      };
      dialog.hidden = false;
      confirmButton.focus();
    });
  }

  // US-25: browsers only allow full screen after a click, so the page asks. A student who
  // says no, or whose browser has no full screen, carries on with the exam.
  async function askForFullscreen(message) {
    if (workspaceIsLocked || document.fullscreenElement || !document.fullscreenEnabled) return;
    const accepted = await askInPage({
      title: "Full-screen exam",
      message: message,
      confirmLabel: "Enter full screen",
      cancelLabel: "Continue without it"
    });
    if (!accepted || workspaceIsLocked) return;
    try {
      await document.documentElement.requestFullscreen();
    } catch (error) {
      showToast("Full screen is not available. You can continue the exam.", "error");
    }
  }

  // US-15: every run names the exam session, so the server refuses runs after the deadline
  // (409) and counts them against the per-minute limit (429).
  async function postRun(payload) {
    if (SESSION_ID) payload.session_id = Number(SESSION_ID);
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
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      throw new Error("Please log in again.");
    }
    if (!response.ok) {
      const error = new Error(data.message || "The code could not be run.");
      error.status = response.status;
      throw error;
    }
    return data;
  }

  // Run code: one run with the input the student typed in the console.
  function runOnServer(source, stdin, expectedOutput) {
    const payload = { code: source, stdin: stdin };
    if (expectedOutput) payload.expected_output = expectedOutput;
    return postRun(payload);
  }

  // Run tests: the server loads this question's sample tests itself (never hidden ones)
  // and runs them all at once: {results: [...], passed, total}.
  function runSamplesOnServer(source, questionId) {
    return postRun({ code: source, samples: true, question_id: questionId });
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

  // ── US-20/US-22: follow a queued submission until the worker grades it ──────
  // The page asks GET /api/submissions/<id> every 3 seconds until the submission is
  // graded or has errored, then renders the score and the per-test result badges.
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
      if (state) {
        state.grade = body;
        if (body) {
          state.gradeStatus = body.status;
          state.autoScore = body.auto_score;
          state.testsPassed = body.tests_passed;
          state.testsTotal = body.tests_total;
        }
      }
      if (questionNumber === currentQuestion) {
        renderSubmissionFacts();
        renderGradedResults();
      }
      if (body && (body.status === "graded" || body.status === "error")) {
        delete pollTimers[questionNumber];
        if (questionNumber === currentQuestion) announceGrade(questionNumber, body);
        return;
      }
      entry.timer = setTimeout(poll, POLL_MS);
    };

    entry.timer = setTimeout(poll, POLL_MS);
  }

  function resumePolling() {
    Object.keys(questionState).forEach((key) => {
      const state = questionState[key];
      if (state.submissionId &&
          (state.gradeStatus === "queued" || state.gradeStatus === "running")) {
        startPolling(Number(key), state.submissionId);
      }
    });
  }

  function announceGrade(number, data) {
    if (data.status === "graded") {
      const points = QUESTIONS[number - 1].points;
      showToast("Q" + number + " graded: " + data.auto_score + " / " + points + " marks.",
        "success");
    } else {
      showToast("Q" + number + " could not be graded. Your code was still saved.", "error");
    }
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
    if (IS_HOMEWORK) return "/api/homework/" + encodeURIComponent(HOMEWORK_ID) + "/draft";
    return "/api/sessions/" + SESSION_ID + "/questions/" +
      QUESTIONS[number - 1].id + "/code";
  }

  function savePayload(number, source) {
    if (IS_HOMEWORK) return { question_id: QUESTIONS[number - 1].id, code: source };
    return { code: source };
  }

  function showSavedStatus(number) {
    const state = stateFor(number);
    const time = state && state.savedAt ? formatSavedTime(state.savedAt) : "";
    if (time) setAutosaveStatus("Saved " + time, "saved");
    else setAutosaveStatus("Auto-save on");
  }

  async function saveCode(number) {
    if ((!SESSION_ID && !HOMEWORK_ID) || savingNumbers.has(number)) return false;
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
        body: JSON.stringify(savePayload(number, source))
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
    if ((!SESSION_ID && !HOMEWORK_ID) || autosaveTimer) return;
    autosaveTimer = setInterval(() => { saveCode(currentQuestion); }, AUTOSAVE_INTERVAL_MS);
  }

  function stopAutosave() {
    if (!autosaveTimer) return;
    clearInterval(autosaveTimer);
    autosaveTimer = null;
  }

  // US-32: homework drafts are saved per question and restored on the next visit.
  // Late work is still accepted, so these saves never stop at the due date.
  function homeworkSaveUrl(number) {
    return "/api/homework/" + encodeURIComponent(HOMEWORK_ID) + "/questions/" +
      encodeURIComponent(QUESTIONS[number - 1].id) + "/code";
  }

  async function saveHomeworkCode(number) {
    if (!HOMEWORK_ID || savingNumbers.has(number)) return false;
    const state = stateFor(number);
    if (!state) return false;
    const source = state.code;
    if (lastSaved[number] === source) return true;

    savingNumbers.add(number);
    setAutosaveStatus("Saving…", "muted");
    try {
      const response = await fetch(homeworkSaveUrl(number), {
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
      if (!response.ok) throw new Error(data.message || "The code could not be saved.");
      lastSaved[number] = source;
      state.savedAt = data.saved_at || state.savedAt;
      if (number === currentQuestion) {
        const time = formatSavedTime(data.saved_at);
        setAutosaveStatus(time ? "Saved " + time : "Saved", "saved");
      }
      return true;
    } catch (error) {
      if (number === currentQuestion) setAutosaveStatus("Not saved – retrying", "warn");
      return false;
    } finally {
      savingNumbers.delete(number);
    }
  }

  function startHomeworkAutosave() {
    if (!HOMEWORK_ID || autosaveTimer) return;
    autosaveTimer = setInterval(() => { saveHomeworkCode(currentQuestion); },
      AUTOSAVE_INTERVAL_MS);
  }

  function saveBeforeLeaving() {
    if (HOMEWORK_MODE) {
      if (!homeworkReady) return;
      saveCurrentQuestion();
      const hwState = currentState();
      if (!hwState || lastSaved[currentQuestion] === hwState.code) return;
      fetch(homeworkSaveUrl(currentQuestion), {
        method: "PUT",
        keepalive: true,
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ code: hwState.code })
      }).catch(() => {});
      return;
    }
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
      body: JSON.stringify(savePayload(currentQuestion, state.code))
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
    const progress = detail.submission || null;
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
      status: summary.status || "not_started",
      submissionId: progress ? progress.id : null,
      gradeStatus: progress ? progress.status : null,
      autoScore: progress ? progress.auto_score : null,
      testsPassed: progress ? progress.tests_passed : null,
      testsTotal: progress ? progress.tests_total : null
    };
  }

  async function loadSessionQuestions(sessionId) {
    // US-17: one call restores the whole workspace: every question with its saved code.
    const data = await getJson("/api/sessions/" + sessionId + "/resume");
    return (data.questions || []).map((item) => sessionQuestionFromApi(item, item));
  }

  // US-30: one practice-bank question, loaded through the practice API only.
  function practiceQuestionFromApi(detail) {
    const samples = (detail.sample_tests || []).map((test, index) => ({
      title: "Sample " + (index + 1),
      input: test.stdin || "(no input)",
      output: test.expected_output || "(no output)",
      rawInput: test.stdin || "",
      rawOutput: test.expected_output || "",
      note: ""
    }));
    return {
      id: detail.id,
      number: 1,
      title: detail.title,
      topic: detail.topic || "",
      points: Number(detail.points),
      difficulty: detail.difficulty || "",
      timeLimit: "",
      memory: "",
      statement: detail.statement || "",
      signature: "",
      starter: detail.starter_code || "",
      constraints: [],
      samples: samples,
      hiddenTestCount: Number(detail.hidden_test_count) || 0,
      savedCode: null,
      savedAt: null,
      status: "not_started",
      submissionId: null,
      gradeStatus: null,
      autoScore: null,
      testsPassed: null,
      testsTotal: null
    };
  }

<<<<<<< HEAD
  function homeworkQuestionFromApi(item, index) {
    const samples = (item.sample_tests || []).map((test, testIndex) => ({
      title: "Sample " + (testIndex + 1),
=======
  // US-32: load every question in the homework together with its saved draft code.
  function homeworkQuestionFromApi(detail) {
    const samples = (detail.sample_tests || []).map((test, index) => ({
      title: "Sample " + (index + 1),
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
      input: test.stdin || "(no input)",
      output: test.expected_output || "(no output)",
      rawInput: test.stdin || "",
      rawOutput: test.expected_output || "",
      note: ""
    }));
<<<<<<< HEAD
    return {
      id: item.id,
      number: Number(item.number) || index + 1,
      title: item.title,
      topic: item.topic || "",
      points: Number(item.points) || 0,
      difficulty: item.difficulty || "",
      timeLimit: "",
      memory: "",
      statement: item.statement || "",
      signature: "",
      starter: item.starter_code || "",
      constraints: [],
      samples: samples,
      hiddenTestCount: Number(item.hidden_test_count) || 0,
      savedCode: typeof item.saved_code === "string" ? item.saved_code : null,
      savedAt: item.saved_at || null,
      status: item.last_attempt ? "in_progress" : "not_started",
      submissionId: null,
      gradeStatus: null,
      autoScore: null,
      testsPassed: item.last_attempt ? item.last_attempt.tests_passed : null,
      testsTotal: item.last_attempt ? item.last_attempt.tests_total : null
    };
  }

=======
    const savedCode = typeof detail.saved_code === "string" ? detail.saved_code : null;
    return {
      id: detail.id,
      number: detail.number || 1,
      title: detail.title,
      topic: detail.topic || "",
      points: Number(detail.points),
      difficulty: detail.difficulty || "",
      timeLimit: "",
      memory: "",
      statement: detail.statement || "",
      signature: "",
      starter: detail.starter_code || "",
      constraints: [],
      samples: samples,
      hiddenTestCount: Number(detail.hidden_test_count) || 0,
      savedCode: savedCode,
      savedAt: detail.saved_at || null,
      status: savedCode != null ? "in_progress" : "not_started",
      submissionId: null,
      gradeStatus: null,
      autoScore: null,
      testsPassed: null,
      testsTotal: null
    };
  }

  async function bootHomework() {
    if (!HOMEWORK_ID) throw new Error("This homework is unavailable.");
    const data = await getJson("/api/homework/" + encodeURIComponent(HOMEWORK_ID));
    const loaded = (data.questions || []).map(homeworkQuestionFromApi);
    if (!loaded.length) throw new Error("This homework has no questions yet.");
    QUESTIONS = loaded;
    indexQuestionState();
    currentQuestion = 1;
    if ($("examTitle")) $("examTitle").textContent = data.title || "Homework";
    if ($("homeworkDue") && data.due_at) {
      $("homeworkDue").textContent = data.due_at.replace("T", " ") + " UTC";
    }
    if ($("homeworkLate") && data.late) $("homeworkLate").hidden = false;
    editor.open(currentQuestion, currentState().code);
    homeworkReady = true;
    showSavedStatus(currentQuestion);
    startHomeworkAutosave();
  }

>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
  async function bootPractice() {
    if (IS_HOMEWORK) {
      await bootHomework();
      return;
    }
    if (!PRACTICE_QUESTION_ID) throw new Error("This practice question is unavailable.");
    const detail = await getJson("/api/practice/questions/" +
      encodeURIComponent(PRACTICE_QUESTION_ID));
    QUESTIONS = [practiceQuestionFromApi(detail)];
    indexQuestionState();
    currentQuestion = 1;
    editor.open(currentQuestion, currentState().code);
  }

  // Multi-question practice sets reuse the same workspace sidebar and navigation as exams.
  function practiceSetQuestionFromApi(detail) {
    const item = practiceQuestionFromApi(detail);
    item.number = detail.number || 1;
    item.status = detail.completed ? "submitted" : "not_started";
    return item;
  }

  async function bootPracticeSet() {
    if (!PRACTICE_SET_ID) throw new Error("This practice set is unavailable.");
    const data = await getJson("/api/practice/sets/" + encodeURIComponent(PRACTICE_SET_ID));
    const loaded = (data.questions || []).map(practiceSetQuestionFromApi);
    if (!loaded.length) throw new Error("This practice set has no questions yet.");
    QUESTIONS = loaded;
    indexQuestionState();
    currentQuestion = 1;
    if ($("examTitle")) {
      $("examTitle").textContent = (data.title || "Practice set") + " · Practice set";
    }
    editor.open(currentQuestion, currentState().code);
  }

  function failPractice(message) {
<<<<<<< HEAD
    const text = message || (IS_HOMEWORK
      ? "Could not load this homework."
      : "Could not load this practice question.");
    if ($("problemTitle")) {
      $("problemTitle").textContent = IS_HOMEWORK
        ? "Homework unavailable"
        : "Practice question unavailable";
=======
    const text = message || (PRACTICE_SET_MODE
      ? "Could not load this practice set."
      : "Could not load this practice question.");
    if ($("problemTitle")) {
      $("problemTitle").textContent = PRACTICE_SET_MODE
        ? "Practice set unavailable" : "Practice question unavailable";
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    }
    if ($("currentQuestionTitle")) $("currentQuestionTitle").textContent = "Unavailable";
    if ($("problemBadge")) $("problemBadge").hidden = true;
    if ($("problemStatement")) $("problemStatement").textContent = text;
    if ($("problemSamples")) {
      $("problemSamples").replaceChildren(el("p", "notice", "No sample tests loaded."));
    }
    ["runCode", "runTests", "resetCode", "submitAttempt"].forEach((id) => {
      const button = $(id);
      if (button) button.disabled = true;
    });
    showToast(text, "error");
  }

  async function bootHomework() {
    const detail = await getJson("/api/homework/" + encodeURIComponent(HOMEWORK_ID));
    const items = detail.questions || [];
    if (!items.length) throw new Error("This homework has no questions yet.");
    QUESTIONS = items.map(homeworkQuestionFromApi);
    indexQuestionState();
    currentQuestion = 1;
    editor.open(currentQuestion, currentState().code);
    if (detail.title && $("examTitle")) {
      $("examTitle").textContent = detail.title + " · Untimed";
    }
    sessionReady = true;
    showSavedStatus(currentQuestion);
    startAutosave();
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
    resumePolling();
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

  // US-19: warn once at 10 minutes and once at 1 minute left. If an extension (US-09)
  // moves the deadline back above a mark, that warning can show again later.
  const TIME_WARNINGS = [
    { seconds: 600, kind: "warning",
      text: "10 minutes left. Your code is auto-saved, so finish and submit when you are ready." },
    { seconds: 60, kind: "error",
      text: "1 minute left. When time is up, your saved code is submitted automatically." }
  ];

  function dueTimeWarning(remaining, shown) {
    TIME_WARNINGS.forEach((mark) => { if (remaining > mark.seconds) shown.delete(mark.seconds); });
    if (remaining <= 0) return null;
    // Only the tightest mark is shown, e.g. opening the exam with 40 s left skips "10 minutes".
    const due = TIME_WARNINGS.filter((mark) => remaining <= mark.seconds);
    if (!due.length) return null;
    const tightest = due[due.length - 1];
    if (shown.has(tightest.seconds)) return null;
    due.forEach((mark) => shown.add(mark.seconds));
    return tightest;
  }

  function startSessionTimer() {
    if (SESSION_SECONDS === null) return;
    let remaining = SESSION_SECONDS;
    const timer = $("examTimer");
    if (!timer) return;
    const timerBox = timer.closest(".ws-timer");
    const warningsShown = new Set();
    const paint = () => {
      timer.textContent = formatClock(remaining);
      if (timerBox) {
        timerBox.classList.toggle("is-low", remaining <= TIME_WARNINGS[0].seconds);
        timerBox.classList.toggle("is-critical", remaining <= TIME_WARNINGS[1].seconds);
      }
      if (!SESSION_ID) return;
      const warning = dueTimeWarning(remaining, warningsShown);
      if (warning) showToast(warning.text, warning.kind, 10000);
    };
    paint();
    setInterval(() => {
      remaining = Math.max(0, remaining - 1);
      paint();
      // The live console runs in the browser, so the page itself must stop it at the
      // deadline. The server still refuses saves after it and auto-submits saved code.
      if (remaining === 0 && SESSION_ID) onTimeUp();
    }, 1000);
    if (!SESSION_ID) return;
    // US-09: re-read the server's deadline on every sync so a mid-exam extension
    // reaches the countdown without a page reload.
    async function syncDeadline() {
      try {
        const response = await fetch("/api/sessions/" + SESSION_ID, {
          headers: { "Accept": "application/json" },
          credentials: "same-origin"
        });
        if (!response.ok) return;
        const session = await response.json();
        if (typeof session.seconds_left === "number") {
          remaining = Math.max(0, session.seconds_left);
          paint();
        }
      } catch (err) {
        // Network drop: keep counting locally; the next sync tries again.
      }
    }
    setInterval(syncDeadline, SESSION_SYNC_INTERVAL_MS);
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

  // US-15 console, like LeetCode/HackerRank: the program runs once with its input, then the
  // console shows exactly what happened. Output is the real stdout; Error is the real
  // Python error (traceback) from the sandbox, unchanged apart from the file name.
  function consoleSection(label, text, emptyText) {
    const body = text ? String(text).replace(/\n$/, "") : emptyText;
    return label + ":\n" + body;
  }

  function statusLine(result) {
    return "── " + result.status + " · " + numberOrDash(result.time_ms) + " ms · " +
      numberOrDash(result.memory_kb) + " KB";
  }

  // Run tests: one console block per sample, with its input, expected and real output.
  function consoleTestReport(sample, result) {
    const input = result.stdin !== undefined ? result.stdin : sample.rawInput;
    const expected = result.expected_output !== undefined ? result.expected_output : sample.rawOutput;
    const parts = [
      "$ python3 solution.py   # " + sample.title,
      consoleSection("Input", input, "(none)"),
      consoleSection("Expected output", expected, "(empty)"),
      consoleSection("Your output", result.stdout, "(no output)")
    ];
    if (result.stderr) parts.push(consoleSection("Error", result.stderr));
    parts.push(statusLine(result));
    return parts.join("\n");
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
    const rows = [["Input", sample.input],
     ["Expected", sample.output],
     ["Your output", result.stdout ? result.stdout.replace(/\n$/, "") : "(no output)"]];
    if (result.stderr) rows.push(["Error", result.stderr.replace(/\n$/, "")]);
    rows.forEach(([label, value]) => {
      list.append(el("dt", null, label));
      list.append(el("dd", null, value));
    });
    wrap.append(list);
    return wrap;
  }

  // Run code: the input the student typed, the real output, the real error, then the status.
  function consoleReport(result, stdin) {
    const parts = [
      "$ python3 solution.py",
      consoleSection("Input", stdin, "(none)"),
      consoleSection("Output", result.stdout, "(no output)")
    ];
    if (result.stderr) parts.push(consoleSection("Error", result.stderr));
    parts.push(statusLine(result));
    return parts.join("\n");
  }

  // A refused run (deadline passed, session ended) locks the editor like the timer does.
  function handleRunRefusal(error) {
    if (error.status === 409 && SESSION_ID) lockWorkspace();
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

  let toastTimer = null;
  function showToast(message, kind, durationMs) {
    const toast = $("toast");
    if (!toast) return;
    toast.textContent = message;
    toast.className = "toast is-" + (kind || "success");
    toast.hidden = false;
    clearTimeout(toastTimer);   // a newer message keeps its full time on screen
    toastTimer = setTimeout(() => { toast.hidden = true; }, durationMs || 4000);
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

  // US-35: the hint panel (ai_hint.js) reads the current question, code and run output
  // through this. It is only set up in practice and homework: the exam page has no hints.
  function exposeHintContext() {
    if (!UNTIMED_MODE) return;
    window.CodeExamPractice = {
      context() {
        const question = currentQuestionData();
        return {
          questionId: Number((question && question.id) || PRACTICE_QUESTION_ID) || null,
          homeworkId: HOMEWORK_ID ? Number(HOMEWORK_ID) : null,
          questionNumber: currentQuestion,
          code: editor ? editor.getValue() : "",
          runOutput: consoleLog.join("\n").trim()
        };
      }
    };
    announceQuestionChange();
  }

  function announceQuestionChange() {
    if (UNTIMED_MODE) document.dispatchEvent(new CustomEvent("codeexam:question-change"));
  }

  function selectQuestion(number) {
    if (!questionState[number] || number === currentQuestion) return;
    // A live program belongs to the question it was started on: stop it before leaving.
    if (python && python.running) python.stop();

    const leaving = currentQuestion;
    saveCurrentQuestion();
    if (sessionReady) saveCode(leaving);
    else if (homeworkReady) saveHomeworkCode(leaving);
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
    if (sessionReady || homeworkReady) showSavedStatus(number);
    editor.focus();
    announceQuestionChange();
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
      row.append(el("span", "question-points", question.points + " marks"));
      item.append(row);
      const meta = el("span", "question-meta");
      meta.append(el("span",
        "question-status status-" + state.status.replace(/_/g, "-"),
        STATUS_LABELS[state.status]));
      if (question.topic) meta.append(el("span", "question-topic", question.topic));
      item.append(meta);
      if (question.topic) item.title += " · " + question.topic;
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
<<<<<<< HEAD
      $("currentQuestionLabel").textContent = IS_HOMEWORK
        ? "Homework question"
        : (PRACTICE_MODE
          ? "Practice question"
=======
      $("currentQuestionLabel").textContent = PRACTICE_SET_MODE
        ? "Q" + question.number + " of " + QUESTIONS.length
        : (UNTIMED_MODE
          ? (HOMEWORK_MODE ? "Homework question" : "Practice question")
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
          : "Q" + question.number + " of " + QUESTIONS.length);
    }
    if ($("currentQuestionTitle")) {
      $("currentQuestionTitle").textContent = question.title;
    }
    if ($("currentQuestionPoints")) {
      $("currentQuestionPoints").textContent = question.points + " marks";
    }
    if ($("totalPoints")) {
      const total = QUESTIONS.reduce((sum, item) => sum + item.points, 0);
      $("totalPoints").textContent = UNTIMED_MODE
        ? "Untimed"
        : total + " marks total";
    }

<<<<<<< HEAD
    $("problemTitle").textContent = (PRACTICE_MODE ? "" : question.number + ". ") + question.title;
    if ($("editorNavLabel")) {
      $("editorNavLabel").textContent = IS_HOMEWORK
        ? "Homework"
        : (PRACTICE_MODE ? "Practice" : "Q" + question.number + " of " + QUESTIONS.length);
    }
    if ($("editorNavTitle")) $("editorNavTitle").textContent = question.title;
=======
    $("problemTitle").textContent = (UNTIMED_MODE ? "" : question.number + ". ") + question.title;
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    const badge = $("problemBadge");
    const badgeColour = question.difficulty === "Easy" ? "pill-green"
      : question.difficulty === "Medium" ? "pill-amber"
      : question.difficulty === "Hard" ? "pill-red" : "pill-blue";
    badge.className = "pill " + badgeColour;
    badge.textContent = (question.topic ? question.topic + " · " : "") +
      (question.difficulty ? question.difficulty + " · " : "") +
      question.points + " marks";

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

    if (submitLabel()) {
      submitLabel().textContent = UNTIMED_MODE
        ? "Submit attempt"
        : "Submit solution (Q" + question.number + ")";
    }

    document.querySelectorAll("[data-question-nav]").forEach((button) => {
      const isPrev = button.dataset.questionNav === "prev";
      button.disabled = isPrev ? currentQuestion === 1 : currentQuestion === QUESTIONS.length;
    });
  }

  function renderSubmissionFacts() {
    const state = currentState();
    if (!state) return;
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
        let label = STATUS_LABELS[state.status];
        let colour = state.status === "in_progress" ? "pill-amber" : "pill-blue";
        if (state.status === "submitted") {
          const status = state.gradeStatus || "queued";
          label = GRADE_LABELS[status] || GRADE_LABELS.queued;
          colour = GRADE_PILLS[status] || GRADE_PILLS.queued;
        }
        $("lastStatus").replaceChildren(el("span", "pill " + colour, label));
      }
    }
    if ($("lastScore")) {
      const score = $("lastScore");
      score.title = "";
      if (grade && grade.status === "graded") {
        score.textContent = formatPoints(grade.auto_score) + " / "
          + formatPoints(grade.max_points);
        if (grade.tests_total != null) {
          score.title = grade.tests_passed + " / " + grade.tests_total + " tests passed";
        }
      } else if (grade) {
        score.textContent = "–";
      } else if (state.status === "submitted") {
        const status = state.gradeStatus || "queued";
        if (status === "graded" && state.autoScore != null) {
          score.textContent = state.autoScore + " / " + currentQuestionData().points;
          if (state.testsTotal != null) {
            score.title = state.testsPassed + " / " + state.testsTotal + " tests passed";
          }
        } else {
          score.textContent = status === "error" ? "–" : "Pending";
        }
      } else {
        score.textContent = "–";
      }
    }
  }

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
      row.append(el("span", "result-badge tone-" + (RESULT_TONES[result.status] || "fault"),
        RESULT_LABELS[result.status] || result.status));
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
    if (python && python.running) {     // the Run button is a Stop button while a run is live
      python.stop();
      return;
    }
    const source = editor.getValue();
    if (!source.trim()) {
      showToast("Write some code first.", "error");
      return;
    }
    if (running) return;
    running = true;

    currentState().code = source;
    markInProgress();

    if (python) {
      try {
        await runLive(source);
        return;
      } catch (error) {
        // Pyodide could not load: use the server for this run and the ones after it.
        useServerRun("The live console could not start (" + error.message
          + "). Run code uses the server instead: type input in the box first.");
        running = true;
      }
    }
    await runOnJudge0(source);
  }

  // ── US-15 live console (Pyodide in this browser) ──────────────────────────
  function setupLiveConsole() {
    if (!window.CodeExamPython || !PYTHON_WORKER_URL || !PYODIDE_URL) return;
    if (!CodeExamPython.supported()) return;          // stays on the server fallback
    python = CodeExamPython.create({ workerUrl: PYTHON_WORKER_URL, indexURL: PYODIDE_URL });
    if (consolePanel) consolePanel.classList.add("is-live");
    // Download Python in the background, so the first Run is quick.
    python.preload().catch((error) => {
      useServerRun("The live console could not load (" + error.message
        + "). Run code uses the server instead: type input in the box first.");
    });
  }

  function useServerRun(message) {
    if (!python) return;
    python = null;
    if (consolePanel) consolePanel.classList.remove("is-live");
    showToast(message, "error");
  }

  function scrollConsoleToEnd() {
    if (consoleBody) consoleBody.scrollTop = consoleBody.scrollHeight;
  }

  function liveAppend(text, cls) {
    if (!liveRun || !text) return;
    liveRun.block.append(cls ? el("span", cls, text) : document.createTextNode(text));
    scrollConsoleToEnd();
  }

  // input() was called: put a text box right after the prompt, like a terminal cursor.
  function liveAskInput() {
    return new Promise((resolve) => {
      if (!liveRun) { resolve(null); return; }
      const field = document.createElement("input");
      field.type = "text";
      field.className = "console-inline-input";
      field.autocomplete = "off";
      field.spellcheck = false;
      field.setAttribute("aria-label", "Program input: type and press Enter");
      const run = liveRun;
      const answer = (shown, value) => {
        field.replaceWith(el("span", "console-typed", shown));
        run.pendingInput = null;
        scrollConsoleToEnd();
        resolve(value);
      };
      field.addEventListener("keydown", (event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          answer(field.value + "\n", field.value + "\n");
        } else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "d") {
          event.preventDefault();
          answer("^D\n", null);                       // end of input, as in a terminal
        }
      });
      run.pendingInput = field;
      run.block.append(field);
      activateTab("console");
      field.focus();
      scrollConsoleToEnd();
    });
  }

  function setRunButtonStop(stop) {
    const runBtn = $("runCode");
    if (!runBtn) return;
    if (runBtn.dataset.runLabel === undefined) runBtn.dataset.runLabel = runBtn.innerHTML;
    if (stop) {
      runBtn.replaceChildren(el("span", "stop-square", "■"), document.createTextNode(" Stop"));
      runBtn.title = "Stop the running program";
    } else {
      runBtn.innerHTML = runBtn.dataset.runLabel;    // the page's own markup, restored
      runBtn.title = "";
    }
    runBtn.classList.toggle("is-stop", stop);
    runBtn.disabled = !stop && workspaceLocked();
  }

  function liveStatusLine(result) {
    if (result.status === "Stopped") return "^C\n── Stopped";
    const time = result.ms === null || result.ms === undefined ? "" : " · " + result.ms + " ms";
    return "── " + result.status + time;
  }

  async function runLive(source) {
    const number = currentQuestion;
    const runTestsBtn = $("runTests");
    if (runTestsBtn) runTestsBtn.disabled = true;
    setRunButtonStop(true);

    renderConsole();
    if (!consoleLog.length && consoleOutput) consoleOutput.textContent = "";
    if (consoleLog.length) consoleOutput.append(document.createTextNode("\n"));
    const block = el("span", "live-run");
    block.append(document.createTextNode("\n$ python3 solution.py\n"));
    consoleOutput.append(block);
    liveRun = { number, block, pendingInput: null };
    activateTab("console");
    passCount.textContent = "…";
    passCount.classList.remove("all-pass", "has-fail");
    runtimeMeta.textContent = "Runtime: running…";
    resultsPanel.replaceChildren(el("p", "notice",
      "Run code shows its output in the Console tab. Run tests checks the sample tests."));

    const loadingNote = el("span", "console-note", "Starting Python…\n");
    block.append(loadingNote);
    let result;
    try {
      await python.preload();
      loadingNote.remove();
      result = await python.run(source, {
        onOutput: (stream, text) => liveAppend(text, stream === "stderr" ? "console-err" : null),
        onInput: liveAskInput
      });
    } catch (error) {
      block.remove();
      liveRun = null;
      setRunButtonStop(false);
      if (runTestsBtn && !workspaceLocked()) runTestsBtn.disabled = false;
      running = false;
      renderConsole();
      throw error;
    }

    if (liveRun.pendingInput) liveRun.pendingInput.replaceWith(el("span", "console-typed", "\n"));
    if (!block.textContent.endsWith("\n")) block.append(document.createTextNode("\n"));
    const failed = result.status === "Runtime Error" || result.status === "Compile Error";
    block.append(el("span", "console-status" + (failed ? " is-fail" : ""), liveStatusLine(result)));
    const tooSlow = result.status !== "Stopped" && RUN_TIME_LIMIT_S && result.ms
      && result.ms > RUN_TIME_LIMIT_S * 1000;
    if (tooSlow) {
      block.append(el("span", "console-warn", "\nThis took longer than the " + RUN_TIME_LIMIT_S
        + " s limit used for grading, so it may get Time Limit when graded."));
    }
    liveRun = null;

    const transcript = block.textContent;
    if (number === currentQuestion) {
      consoleLog.push(transcript);
      scrollConsoleToEnd();
      passCount.textContent = "–";
      runtimeMeta.textContent = result.ms === null || result.ms === undefined
        ? "Runtime: –" : "Runtime: " + result.ms + " ms · in your browser";
    } else {
      stateFor(number).consoleLog.push(transcript);   // the student moved to another question
    }
    running = false;
    setRunButtonStop(false);
    if (runTestsBtn && !workspaceLocked()) runTestsBtn.disabled = false;
  }

  // ── Console size: drag to resize, collapse/expand, remembered on this browser ──
  const CONSOLE_HEIGHT_KEY = "codeexam.consoleHeight";
  const CONSOLE_COLLAPSED_KEY = "codeexam.consoleCollapsed";
  const CONSOLE_MIN_PX = 80;
  const EDITOR_MIN_PX = 140;     // the code editor never shrinks below this

  function readSetting(key) {
    try { return window.localStorage.getItem(key); } catch (err) { return null; }
  }

  function writeSetting(key, value) {
    try { window.localStorage.setItem(key, value); } catch (err) { /* private mode */ }
  }

  function setupConsoleSize() {
    const consoleEl = $("console");
    const resizer = $("consoleResizer");
    const collapseBtn = $("collapseConsole");
    const pane = consoleEl ? consoleEl.closest(".ws-editor") : null;
    if (!consoleEl || !consoleBody || !pane) return;

    function maxHeight() {
      // Everything in the editor pane except the editor and the console body itself.
      const fixed = pane.clientHeight - consoleBody.offsetHeight - $("editor").parentElement.offsetHeight;
      return Math.max(CONSOLE_MIN_PX, pane.clientHeight - fixed - EDITOR_MIN_PX);
    }

    function setHeight(px, remember) {
      const height = Math.round(Math.min(maxHeight(), Math.max(CONSOLE_MIN_PX, px)));
      consoleEl.style.setProperty("--console-height", height + "px");
      if (resizer) resizer.setAttribute("aria-valuenow", String(height));
      if (remember) writeSetting(CONSOLE_HEIGHT_KEY, String(height));
      return height;
    }

    function setCollapsed(collapsed) {
      consoleEl.classList.toggle("is-collapsed", collapsed);
      if (collapseBtn) {
        collapseBtn.setAttribute("aria-expanded", String(!collapsed));
        const label = collapseBtn.querySelector("span");
        if (label) label.textContent = collapsed ? "Expand" : "Collapse";
      }
      writeSetting(CONSOLE_COLLAPSED_KEY, collapsed ? "1" : "0");
    }

    const saved = Number(readSetting(CONSOLE_HEIGHT_KEY));
    if (saved) setHeight(saved, false);
    if (readSetting(CONSOLE_COLLAPSED_KEY) === "1") setCollapsed(true);

    if (collapseBtn) {
      collapseBtn.addEventListener("click", () => {
        setCollapsed(!consoleEl.classList.contains("is-collapsed"));
      });
    }
    if (!resizer) return;

    resizer.addEventListener("pointerdown", (event) => {
      if (event.button !== 0) return;
      event.preventDefault();
      if (consoleEl.classList.contains("is-collapsed")) setCollapsed(false);
      const startY = event.clientY;
      const startHeight = consoleBody.getBoundingClientRect().height;
      resizer.setPointerCapture(event.pointerId);
      document.body.classList.add("is-resizing-console");
      const move = (e) => setHeight(startHeight + (startY - e.clientY), false);
      const end = () => {
        resizer.removeEventListener("pointermove", move);
        resizer.removeEventListener("pointerup", end);
        resizer.removeEventListener("pointercancel", end);
        document.body.classList.remove("is-resizing-console");
        setHeight(consoleBody.getBoundingClientRect().height, true);
      };
      resizer.addEventListener("pointermove", move);
      resizer.addEventListener("pointerup", end);
      resizer.addEventListener("pointercancel", end);
    });
    resizer.addEventListener("dblclick", () => {
      setCollapsed(!consoleEl.classList.contains("is-collapsed"));
    });
    resizer.addEventListener("keydown", (event) => {
      const step = event.shiftKey ? 60 : 20;
      const now = consoleBody.getBoundingClientRect().height;
      if (event.key === "ArrowUp") setHeight(now + step, true);
      else if (event.key === "ArrowDown") setHeight(now - step, true);
      else if (event.key === "Enter" || event.key === " ") {
        setCollapsed(!consoleEl.classList.contains("is-collapsed"));
      } else return;
      event.preventDefault();
    });
    // Keep the editor usable when the window gets smaller.
    window.addEventListener("resize", () => {
      if (consoleEl.style.getPropertyValue("--console-height")) {
        setHeight(consoleBody.getBoundingClientRect().height, false);
      }
    });
  }

  // ── Run code on the server (fallback: Judge0, input typed up front) ───────
  async function runOnJudge0(source) {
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
      finishRun(consoleReport(result, stdin));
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
      handleRunRefusal(error);
    } finally {
      running = false;
      if (runBtn && !workspaceLocked()) runBtn.disabled = false;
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
      let pairs;
      if (SESSION_ID && question.id) {
        // In an exam the server runs the question's own sample tests in one request.
        const data = await runSamplesOnServer(source, question.id);
        pairs = data.results.map((result, i) => [samples[i] || {
          title: "Sample " + result.number, input: result.stdin, output: result.expected_output
        }, result]);
      } else {
        // Demo page (no session): run each sample the page holds, one at a time.
        pairs = [];
        for (let i = 0; i < samples.length; i += 1) {
          const sample = samples[i];
          const stdin = sample.rawInput !== undefined ? sample.rawInput : sample.input;
          const expected = sample.rawOutput !== undefined ? sample.rawOutput : sample.output;
          pairs.push([sample, await runOnServer(source, stdin, expected)]);
        }
      }
      pairs.forEach(([sample, result]) => {
        if (result.status === "Accepted") passed += 1;
        totalTime += Number(result.time_ms) || 0;
        cards.push(sampleResultCard(sample, result));
        reports.push(consoleTestReport(sample, result));
      });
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
      handleRunRefusal(error);
    } finally {
      running = false;
      if (!workspaceLocked()) {
        if (runBtn) runBtn.disabled = false;
        if (runTestsBtn) runTestsBtn.disabled = false;
      }
    }
  }

  // ── Event: Reset code ─────────────────────────────────────────────────────
  function onResetCode() {
    if (python && python.running) python.stop();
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
    resetResultsPanel(UNTIMED_MODE
      ? "Code reset. Write your solution, then run or submit your attempt."
      : "Code reset. Write your solution and press Run tests.");
    renderQuestionSidebar();
    renderSubmissionFacts();
    if (sessionReady) saveCode(currentQuestion);
    else if (homeworkReady) saveHomeworkCode(currentQuestion);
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

  // ── US-30: practice results and attempt submit ────────────────────────────
  function practiceTestResult(result) {
    const ok = result.status === "Accepted";
    const item = el("div", "sample-result " + (ok ? "is-pass" : "is-fail"));
    const head = el("div", "sample-result-head");
    head.append(el("h3", null, "Test " + result.position +
      (result.is_hidden ? " · Hidden" : "")));
    head.append(el("span", "verdict " + (ok ? "verdict-pass" : "verdict-fail"),
      ok ? "PASS" : "FAIL"));
    item.append(head);

    const facts = el("div", "result-card" + (ok ? "" : " is-fail"));
    const left = el("div");
    const name = el("span", "result-name");
    name.append(el("span", "mark " + (ok ? "pass" : "fail"), ok ? "✓" : "✗"));
    name.append(document.createTextNode(" " + result.status));
    left.append(name);
    if (!result.is_hidden) {
      left.append(el("span", "result-time", "(" + numberOrDash(result.time_ms) + " ms)"));
    }
    facts.append(left);
    facts.append(el("span", "pill " + (ok ? "pill-green" : "pill-red"),
      ok ? "PASS" : "FAIL"));
    item.append(facts);

    if (result.is_hidden) {
      item.append(el("p", "sample-note", "Hidden test output is not shown."));
    } else {
      const details = el("dl");
      details.append(sampleRow("Output",
        result.stdout ? result.stdout.replace(/\n$/, "") : "(no output)"));
      details.append(sampleRow("Errors",
        result.stderr ? result.stderr.replace(/\n$/, "") : "(none)"));
      item.append(details);
    }
    return item;
  }

  function renderPracticeAttempt(body) {
    const attempt = body.attempt || {};
    const passed = attempt.tests_passed;
    const total = attempt.tests_total;
    const late = Boolean(attempt.is_late || attempt.late || body.late);
    const fullPass = attempt.status === "completed" && total > 0 && passed === total;
    const verdict = fullPass ? "PASS" : (passed > 0 ? "PARTIAL" : "FAIL");
    const banner = el("div", "run-summary " + (fullPass ? "is-pass" : "is-fail"));
    banner.append(el("span", "run-summary-verdict", verdict));
    banner.append(el("span", "run-summary-text",
      numberOrDash(passed) + " of " + numberOrDash(total) + " tests passed"));
<<<<<<< HEAD
    banner.append(el("span", "run-summary-time", late ? "Attempt saved · Late" : "Attempt saved"));
=======
    banner.append(el("span", "run-summary-time",
      body.late ? "Attempt saved · Marked late" : "Attempt saved"));
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

    const nodes = [banner];
    if (late) {
      nodes.push(el("p", "notice", "Late attempt — accepted and marked as late."));
    }
    (body.results || []).forEach((result) => nodes.push(practiceTestResult(result)));
    resultsPanel.replaceChildren(...nodes);

    passCount.textContent = numberOrDash(passed) + "/" + numberOrDash(total);
    passCount.classList.toggle("all-pass", fullPass);
    passCount.classList.toggle("has-fail", !fullPass);
<<<<<<< HEAD
    const destination = IS_HOMEWORK ? "homework" : "practice history";
    runtimeMeta.textContent = late
      ? "Late attempt saved to " + destination
      : "Attempt saved to " + destination;
=======
    runtimeMeta.textContent = body.late
      ? "Attempt saved to homework and marked late"
      : (body.homework_id != null ? "Attempt saved to homework"
        : "Attempt saved to practice history");
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    activateTab("results");

    const command = IS_HOMEWORK ? "$ submit homework attempt" : "$ submit practice attempt";
    const lines = [
      command,
      "Status:  " + (attempt.status || "completed"),
      "Tests:   " + numberOrDash(passed) + " / " + numberOrDash(total) + " passed"
    ];
<<<<<<< HEAD
    if (late) lines.push("Late:    yes");
=======
    if (body.late) lines.push("Late:    yes (past the due date)");
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
    (body.results || []).forEach((result) => {
      lines.push("", "Test " + result.position + (result.is_hidden ? " (hidden)" : "") +
        ": " + result.status);
      if (!result.is_hidden) {
        lines.push("  stdout: " + (result.stdout || "(no output)"));
        if (result.stderr) lines.push("  stderr: " + result.stderr);
      }
    });
    consoleLog.push("\n" + command);
    finishRun(lines.join("\n"));
  }

  async function onSubmitAttempt() {
    const source = editor.getValue();
    if (!source.trim()) {
      showToast("Write some code before submitting.", "error");
      return;
    }
<<<<<<< HEAD
    if ((!PRACTICE_QUESTION_ID && !IS_HOMEWORK) || running) return;
=======
    const current = currentQuestionData();
    const questionId = PRACTICE_SET_MODE ? (current && current.id) : PRACTICE_QUESTION_ID;
    if (!questionId || running) return;
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36

    running = true;
    currentState().code = source;
    markInProgress();
    const button = submitButton();
    if (button) button.disabled = true;
    try {
<<<<<<< HEAD
      const endpoint = IS_HOMEWORK
        ? "/api/homework/" + encodeURIComponent(HOMEWORK_ID) + "/attempt"
        : "/api/practice/questions/" +
          encodeURIComponent(PRACTICE_QUESTION_ID) + "/attempts";
      const payload = IS_HOMEWORK
        ? { question_id: currentQuestionData().id, code: source }
        : { code: source };
      const response = await fetch(endpoint, {
=======
      const response = await fetch("/api/practice/questions/" +
        encodeURIComponent(questionId) + "/attempts", {
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify(payload)
      });
      const body = await response.json().catch(() => ({}));
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        throw new Error("Please log in again.");
      }
      if (!response.ok) {
        throw new Error(body.message || "The attempt could not be submitted.");
      }

<<<<<<< HEAD
=======
      currentState().attempts += 1;
>>>>>>> 284fb67cbc0c098f184402f2bf2d4784774d7e36
      const attempt = body.attempt || {};
      if (PRACTICE_SET_MODE) {
        currentState().status = "submitted";
        currentState().testsPassed = attempt.tests_passed;
        currentState().testsTotal = attempt.tests_total;
        renderQuestionSidebar();
        renderSubmissionFacts();
      }
      renderPracticeAttempt(body);
      const passed = attempt.tests_passed;
      const total = attempt.tests_total;
      const late = Boolean(attempt.is_late || attempt.late || body.late);
      const fullPass = attempt.status === "completed" && total > 0 && passed === total;
      currentState().attempts += 1;
      lastSaved[currentQuestion] = source;
      currentState().savedAt = attempt.attempted_at || currentState().savedAt;
      renderPracticeAttempt(body);
      showToast((fullPass
        ? "Attempt saved: all tests passed."
        : "Attempt saved: " + numberOrDash(passed) + " / " + numberOrDash(total) +
          " tests passed.") + (late ? " Marked as late." : ""), "success");
    } catch (error) {
      resultsPanel.replaceChildren(el("p", "notice", error.message));
      passCount.textContent = "–";
      passCount.classList.remove("all-pass", "has-fail");
      runtimeMeta.textContent = "Runtime: –";
      const command = IS_HOMEWORK ? "$ submit homework attempt" : "$ submit practice attempt";
      consoleLog.push("\n" + command);
      finishRun(command + "\nError: " + error.message);
      activateTab("results");
      showToast(error.message, "error");
    } finally {
      running = false;
      if (button) button.disabled = false;
    }
  }

  // US-32: submit one homework question attempt. Past the due date the attempt is
  // accepted and the server marks it as late.
  function markHomeworkLate() {
    const notice = $("homeworkLate");
    if (notice) notice.hidden = false;
  }

  async function onSubmitHomework() {
    const source = editor.getValue();
    if (!source.trim()) {
      showToast("Write some code before submitting.", "error");
      return;
    }
    const question = currentQuestionData();
    if (!HOMEWORK_ID || !question || !question.id || running) return;

    running = true;
    currentState().code = source;
    markInProgress();
    const button = submitButton();
    if (button) button.disabled = true;
    try {
      const response = await fetch("/api/homework/" + encodeURIComponent(HOMEWORK_ID) +
        "/attempt", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken()
        },
        body: JSON.stringify({ question_id: question.id, code: source })
      });
      const body = await response.json().catch(() => ({}));
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        throw new Error("Please log in again.");
      }
      if (!response.ok) {
        throw new Error(body.message || "The attempt could not be submitted.");
      }

      currentState().attempts += 1;
      lastSaved[currentQuestion] = source;
      if (body.attempt && body.attempt.attempted_at) {
        currentState().savedAt = body.attempt.attempted_at;
      }
      renderPracticeAttempt(body);
      if (body.late) markHomeworkLate();
      const attempt = body.attempt || {};
      const passed = attempt.tests_passed;
      const total = attempt.tests_total;
      const fullPass = attempt.status === "completed" && total > 0 && passed === total;
      const headline = fullPass
        ? "Attempt saved: all tests passed."
        : "Attempt saved: " + numberOrDash(passed) + " / " + numberOrDash(total) +
          " tests passed.";
      showToast(body.late ? headline + " Marked late." : headline, "success");
    } catch (error) {
      resultsPanel.replaceChildren(el("p", "notice", error.message));
      passCount.textContent = "–";
      passCount.classList.remove("all-pass", "has-fail");
      runtimeMeta.textContent = "Runtime: –";
      consoleLog.push("\n$ submit homework attempt");
      finishRun("$ submit homework attempt\nError: " + error.message);
      activateTab("results");
      showToast(error.message, "error");
    } finally {
      running = false;
      if (button) button.disabled = false;
    }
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
      state.submissionId = data.submission_id || state.submissionId;
      state.gradeStatus = data.status || "queued";
      state.autoScore = null;
      state.testsPassed = null;
      state.testsTotal = null;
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

  let workspaceIsLocked = false;

  function workspaceLocked() {
    return workspaceIsLocked;
  }

  function lockWorkspace(options) {
    const markSubmitted = !options || options.markSubmitted !== false;
    workspaceIsLocked = true;
    closeExamDialog();
    if (python && python.running) python.stop();   // US-15: a live run ends with the exam
    editor.setReadOnly(true);   // US-14 editor API (was code.readOnly on the old textarea)
    stopAllPolling();
    ["runCode", "runTests", "resetCode", "submitSolution", "submitExam"].forEach((id) => {
      const button = $(id);
      if (button) button.disabled = true;
    });
    if (markSubmitted) {
      QUESTIONS.forEach((question) => {
        questionState[question.number].status = "submitted";
      });
    }
    renderQuestionSidebar();
    renderSubmissionFacts();
  }

  // The countdown reached zero: stop working here. The server auto-submits the saved code.
  function onTimeUp() {
    if (workspaceIsLocked) return;
    saveCurrentQuestion();
    lockWorkspace({ markSubmitted: false });
    stopAutosave();
    showToast("Time is up. Your saved code is submitted automatically.", "error");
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

    // US-18: ending the exam submits every question, including ones not submitted yet
    // (with the code in the editor). Warn the student which ones those are first.
    const pending = unansweredQuestions();
    const listed = pending.slice(0, 3).map((question) => "Q" + question.number).join(", ")
      + (pending.length > 3 ? " and " + (pending.length - 3) + " more" : "");
    const warning = pending.length
      ? "You haven't submitted " + listed + " yet. Their current code will be submitted as it is.\n\n"
      : "";
    const confirmed = await askInPage({
      title: "Submit exam",
      message: warning + "Submit the exam now? You cannot reopen it after submitting.",
      confirmLabel: "Submit exam",
      cancelLabel: "Keep working"
    });
    if (workspaceIsLocked) return;      // time ran out while the question was open
    if (!confirmed) {
      if (pending.length) selectQuestion(pending[0].number);
      return;
    }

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

      if (Array.isArray(data.submissions)) {
        data.submissions.forEach((item) => {
          const number = QUESTIONS.findIndex((question) => question.id === item.question_id) + 1;
          const state = number ? stateFor(number) : null;
          if (!state) return;
          state.submissionId = item.submission_id;
          state.gradeStatus = item.status || "queued";
          state.autoScore = null;
          state.testsPassed = null;
          state.testsTotal = null;
        });
      }
      lockWorkspace();
      showToast("Exam submitted. Your answers are queued for grading.", "success");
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
    editor = await CodeExamEditor.create({
      host: $("editor"), fallback: code, mode: UNTIMED_MODE ? "practice" : "exam"
    });
    window.__examEditor = editor;   // for the US-14 console check (guide 6.3)
    if (editor.kind === "textarea") {
      showToast("Simple editor in use (syntax colours unavailable).", "error");
    }

    if (HOMEWORK_MODE) {
      try {
        await bootHomework();
      } catch (err) {
        failPractice(err.message);
        return;
      }
    } else if (PRACTICE_SET_MODE) {
      try {
        await bootPracticeSet();
      } catch (err) {
        failPractice(err.message);
        return;
      }
    } else if (PRACTICE_MODE) {
      try {
        await bootPractice();
      } catch (err) {
        failPractice(err.message);
        return;
      }
    } else if (SESSION_ID) {
      try {
        await bootSession();
        // US-17: reopening an existing session is reported as a reconnect (not awaited).
        recordIntegrityEvent("reconnect");
      } catch (err) {
        showToast(err.message, "error");
      }
    }
    startIntegrityMonitor();

    editor.open(currentQuestion, currentState().code);
    updateQueuedInput();
    renderConsole();
    resetResultsPanel(UNTIMED_MODE
      ? "Write your solution, then press Run code or Submit attempt."
      : "Write your solution, then press Run tests.");
    renderQuestionSidebar();
    renderProblem();
    renderSubmissionFacts();
    syncQuestionFilterControls();
    exposeHintContext();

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
    const submitBtn = submitButton();
    const submitExamBtn = $("submitExam");
    const resultsTab = $("resultsTab");
    const consoleTab = $("consoleTab");

    if (runBtn) runBtn.addEventListener("click", onRunCode);
    if (runTestsBtn) runTestsBtn.addEventListener("click", onRunTests);
    if (resetBtn) resetBtn.addEventListener("click", onResetCode);
    if (submitBtn) {
      submitBtn.addEventListener("click",
        HOMEWORK_MODE ? onSubmitHomework
          : ((PRACTICE_MODE || PRACTICE_SET_MODE) ? onSubmitAttempt : onSubmitSolution));
    }
    if (submitExamBtn) submitExamBtn.addEventListener("click", onSubmitExam);

    if (resultsTab) resultsTab.addEventListener("click", () => activateTab("results"));
    if (consoleTab) {
      consoleTab.addEventListener("click", () => {
        activateTab("console");
        if (liveRun && liveRun.pendingInput) liveRun.pendingInput.focus();
        else if (!python && stdinLine) stdinLine.focus();
      });
    }

    const clearInputBtn = $("clearInput");
    if (stdinLine) stdinLine.addEventListener("keydown", onStdinKey);
    if (clearInputBtn) clearInputBtn.addEventListener("click", onClearInput);

    setupConsoleSize();
    setupLiveConsole();

    editor.onChange((text) => {
      if (applyingProgrammaticChange) return;
      currentState().code = text;
      markInProgress();
      if ((sessionReady || homeworkReady) && lastSaved[currentQuestion] !== text) {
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

    // US-17: when the connection returns, report the reconnect and retry any signals that
    // could not be stored while it was down.
    window.addEventListener("online", () => {
      if (!SESSION_ID) return;
      recordIntegrityEvent("reconnect");
      const queued = pendingEvents.splice(0);
      queued.forEach((event) => recordIntegrityEvent(event.event_type, event.detail));
    });

    // US-16: a crash or reload should not lose the last few keystrokes.
    window.addEventListener("pagehide", saveBeforeLeaving);
    window.addEventListener("beforeunload", stopAllPolling);
  });
})();
