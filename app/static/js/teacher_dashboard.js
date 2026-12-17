const $ = (id) => document.getElementById(id);
const form = $("examForm");
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function toast(msg) { const t = $("toast"); t.textContent = msg; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2500); }

/* ---------- server helpers (US-02 exams, US-04 questions) ---------- */
function csrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : (form.csrf_token ? form.csrf_token.value : "");
}
async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      "Accept": "application/json",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      "X-CSRFToken": csrfToken(),
      ...(options.headers || {})
    }
  });
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (response.status === 401) { location.href = "/login?next=/teacher/dashboard"; throw new Error("Please log in again."); }
  if (!response.ok) {
    const err = new Error((data && data.message) || "The server could not save this.");
    err.status = response.status;
    err.fields = (data && data.fields) || {};
    err.problems = (data && data.problems) || [];   // POST /publish 409 lists what blocks it
    throw err;
  }
  return data;
}
function showApiError(err) {
  const fields = err.fields || {};
  const titleMessage = fields.title;
  const timeMessage = fields.duration_minutes || fields.opens_at || fields.closes_at;
  if (titleMessage) {
    $("titleErr").textContent = titleMessage;
    form.title.classList.add("field-err");
  }
  if (timeMessage) $("timeErr").textContent = timeMessage;
  if (!titleMessage && !timeMessage) toast(err.message || "Could not save the exam.");
}
function questionBody(q) {
  return {
    title: q.title,
    topic: (q.topic || "").trim() || "General",
    difficulty: q.difficulty || "Medium",
    statement: q.body,
    starter_code: q.starter,
    points: Number(q.points),
    cpu_limit: Math.max(0.01, Number(q.cpu) / 1000),   // UI is ms, the API is seconds
    memory_limit: Math.max(1, Math.round(Number(q.mem) * 1024))   // UI is MB, the API is KiB
  };
}
function applyServerQuestion(q, data) {
  q.id = data.id;
  q.server = true;
  q.title = data.title;
  q.topic = data.topic || "General";
  q.difficulty = data.difficulty || "Medium";
  q.body = data.statement;
  q.starter = data.starter_code;
  q.points = Number(data.points);
  q.cpu = Math.round(Number(data.cpu_limit) * 1000);
  q.mem = Math.round(Number(data.memory_limit) / 1024);
  nextId = Math.max(nextId, q.id);
  return q;
}
function testBody(t) {
  return { stdin: t.input, expected_stdout: t.output, is_hidden: !!t.hidden };
}
function applyServerTest(t, data) {
  t.id = data.id;
  t.server = true;
  t.input = data.stdin;
  t.output = data.expected_stdout;
  t.hidden = !!data.is_hidden;
  return t;
}
// US-05: create/patch/delete this question's test cases on the server.
async function syncTests(q) {
  if (!q.server) return [];
  const failures = [];
  for (const id of (q._deletedTests || [])) {
    try { await api(`/api/tests/${id}`, { method: "DELETE" }); }
    catch (err) { failures.push(err.message); }
  }
  q._deletedTests = [];
  const saved = [];
  for (const t of q.tests) {
    try {
      const data = t.server
        ? await api(`/api/tests/${t.id}`, { method: "PATCH", body: JSON.stringify(testBody(t)) })
        : await api(`/api/questions/${q.id}/tests`, { method: "POST", body: JSON.stringify(testBody(t)) });
      applyServerTest(t, data);
      saved.push(t);
    } catch (err) {
      failures.push(err.message);
      saved.push(t);
    }
  }
  q.tests = saved;
  return failures;
}

/* ---------- classes (US-08): the teacher's own classes, ticked per exam ---------- */
let teacherClasses = null;           // null until GET /api/classes has answered
const selectedClassIds = new Set();  // class ids ticked in the exam form
async function loadClasses() {
  $("classList").innerHTML = `<p class="hint">Loading your classes…</p>`;
  try {
    teacherClasses = await api("/api/classes");
  } catch (err) {
    teacherClasses = null;
    $("classList").innerHTML = `<p class="error">${esc(err.message || "Could not load your classes.")}</p>`;
    renderSummary();
    return;
  }
  renderClassList();
}
function renderClassList() {
  if (!teacherClasses) return;
  $("classList").innerHTML = teacherClasses.length
    ? teacherClasses.map((c) => {
        const n = Number(c.student_count) || 0;
        return `<label class="class-option"><input type="checkbox" name="class_ids" value="${Number(c.id)}" ${selectedClassIds.has(c.id) ? "checked" : ""}>
          <span>${esc(c.name)} – ${esc(c.section)} (${n} ${n === 1 ? "student" : "students"})</span></label>`;
      }).join("")
    : `<p class="hint">You have no classes yet. Ask an admin to create one.</p>`;
  renderSummary();
}
function pickedClasses() {
  return (teacherClasses || []).filter((c) => selectedClassIds.has(c.id));
}
let loadedClassIds = [];   // the exam's classes when it was opened, to spot changes
const sortedIds = (ids) => [...ids].map(Number).sort((a, b) => a - b);
const classesChanged = () =>
  sortedIds(selectedClassIds).join(",") !== sortedIds(loadedClassIds).join(",");
// Step 2 of every save: PUT the ticked classes (403 not your class, 409 students started).
async function saveClasses(examId) {
  await api(`/api/exams/${examId}/classes`,
            { method: "PUT", body: JSON.stringify({ class_ids: sortedIds(selectedClassIds) }) });
}
const classError = (err) =>
  (err.fields && err.fields.class_ids) || err.message || "Could not save the classes.";
$("classList").addEventListener("change", (e) => {
  const box = e.target.closest('input[name="class_ids"]'); if (!box) return;
  const id = Number(box.value);
  if (box.checked) selectedClassIds.add(id); else selectedClassIds.delete(id);
  renderSummary();
});

const LANGS = {
  "Python": { label: "Python 3.12", file: "solution.py", tpl: "def solve():\n    # TODO: write your solution\n    pass\n" },
  "Java": { label: "Java 21", file: "Main.java", tpl: "public class Main {\n    public static void main(String[] args) {\n        // TODO: write your solution\n    }\n}\n" },
  "C++": { label: "C++17", file: "main.cpp", tpl: "#include <iostream>\nusing namespace std;\n\nint main() {\n    // TODO: write your solution\n    return 0;\n}\n" },
  "JavaScript": { label: "JavaScript (Node 20)", file: "solution.js", tpl: "function solve() {\n  // TODO: write your solution\n}\n" },
  "SQL": { label: "SQL", file: "query.sql", tpl: "-- TODO: write your query\nSELECT 1;\n" }
};

let questions = [];   // saved questions of this exam
let draft = null;     // the question being added or edited (a copy)
let editingId = null; // null = adding a new question
let nextId = 0;

const blankTest = () => ({ input: "", output: "", hidden: false });
function newQuestion() {
  return { id: ++nextId, title: "", topic: "", difficulty: "Medium", points: 10, body: "", cpu: 1000, mem: 256, lang: "Python",
    starter: LANGS.Python.tpl, tests: [blankTest()], split: false };
}
const goodTests = (q) => q.tests.filter((t) => t.input.trim() && t.output.trim());
function problems(q) {
  const p = [];
  if (!q.title.trim()) p.push("Add a question title.");
  if (!q.body.trim()) p.push("Write the problem statement.");
  if (!(q.points > 0)) p.push("Points must be more than 0.");
  if (q.tests.some((t) => (t.input.trim() || t.output.trim()) && !(t.input.trim() && t.output.trim()))) p.push("Each test case needs both an input and an expected output.");
  else if (!goodTests(q).length) p.push("Add at least one test case.");
  return p;
}
function metaHTML(q) {
  const t = goodTests(q), vis = t.filter((x) => !x.hidden).length, hid = t.length - vis;
  const tests = t.length ? `<span class="auto">Auto-graded (${vis} visible, ${hid} hidden tests)</span>` : `<span class="warn">No test cases yet</span>`;
  return `Points: ${q.points || 0} · ${tests} · ${LANGS[q.lang].label}${q.starter.trim() ? " · Starter ready" : ""}`;
}
// tiny Markdown preview: **bold**, `code`, line breaks (everything else is escaped)
const md = (text) => esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`(.+?)`/g, "<code>$1</code>").replace(/\n/g, "<br>") || '<span class="muted">Nothing to preview yet.</span>';

/* ================= PAGE 1: exam + question list ================= */
function renderRows() {
  $("qRows").innerHTML = questions.length ? questions.map((q, i) => `
    <div class="qrow" data-id="${q.id}">
      <span class="qnum">Q${i + 1}</span>
      <div><div class="qtitle">${esc(q.title)}</div>
        ${q.topic ? `<div class="qmeta">${esc(q.topic)}</div>` : ""}
        <div class="qmeta">${metaHTML(q)}</div></div>
      <span class="status" title="Ready">✔</span>
      <div class="qactions">
        <button type="button" class="btn small" data-act="up" ${i === 0 ? "disabled" : ""} aria-label="Move up">↑</button>
        <button type="button" class="btn small" data-act="down" ${i === questions.length - 1 ? "disabled" : ""} aria-label="Move down">↓</button>
        <button type="button" class="btn small" data-act="edit">Edit</button>
        <button type="button" class="btn small danger" data-act="del">Delete</button>
      </div>
    </div>`).join("")
    : `<div class="empty"><p>No questions yet.</p><button type="button" class="btn primary" data-act="add">+ Add your first question</button></div>`;
  renderSummary();
}
const fmt = (d) => d.toLocaleString([], { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
function renderSummary() {
  const dur = Number(form.duration.value) || 0;
  const picked = pickedClasses();
  $("sClasses").textContent = picked.length
    ? picked.map((c) => `${c.name} – ${c.section}`).join(", ")
    : "None yet";
  $("sStudents").textContent = picked.reduce((s, c) => s + (Number(c.student_count) || 0), 0);
  $("sDur").textContent = dur + " min";
  $("sCount").textContent = questions.length;
  $("sPoints").textContent = questions.reduce((s, q) => s + (Number(q.points) || 0), 0);
  const start = form.start.value ? new Date(form.start.value) : null;
  const closes = form.closes.value ? new Date(form.closes.value) : null;
  $("sStart").textContent = start ? fmt(start) : "Not set";
  $("sEnd").textContent = closes ? fmt(closes) : "—";
  $("sPicked").innerHTML = questions.map((q) => `<li>${esc(q.title)} (${q.points})</li>`).join("");
}

/* ---------- close time (US-08): defaults to start + duration until edited by hand ---------- */
let closeEdited = false;
function defaultClose() {
  const dur = Number(form.duration.value) || 0;
  return form.start.value && dur
    ? toLocalInput(new Date(new Date(form.start.value).getTime() + dur * 60000))
    : "";
}
form.addEventListener("input", (e) => {
  if (e.target === form.closes) closeEdited = form.closes.value !== "";
  else if ((e.target === form.start || e.target === form.duration) && !closeEdited && !form.closes.disabled)
    form.closes.value = defaultClose();
  renderSummary();
});
// The close time must be after the start; the server checks this too.
function closeTimeProblem() {
  if (!form.start.value || !form.closes.value) return "";
  return new Date(form.closes.value) <= new Date(form.start.value)
    ? "The close time must be after the start time." : "";
}

function openEditor(q) {
  editingId = q ? q.id : null;
  draft = q ? JSON.parse(JSON.stringify(q)) : newQuestion();
  draft.lang = "Python";   // questions are Python only for now
  $("qPageTitle").textContent = q ? "Edit Question" : "Add Question";
  renderEditor();
  location.hash = "question";
}
$("addQ").addEventListener("click", () => openEditor(null));
$("importBtn").addEventListener("click", () => toast("Question bank import will be connected later"));
$("qRows").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "add") return openEditor(null);
  const i = questions.findIndex((q) => q.id === Number(b.closest(".qrow").dataset.id));
  if (b.dataset.act === "edit") return openEditor(questions[i]);
  if (b.dataset.act === "del" && confirm("Delete this question?")) {
    const q = questions[i];
    if (editingExamId && q.server) {
      b.disabled = true;
      try {
        await api(`/api/questions/${q.id}`, { method: "DELETE" });
      } catch (err) {
        toast(err.message || "Could not delete the question.");
        b.disabled = false;
        return;
      }
    }
    questions.splice(i, 1);
  }
  if (b.dataset.act === "up" && i > 0) [questions[i - 1], questions[i]] = [questions[i], questions[i - 1]];
  if (b.dataset.act === "down" && i < questions.length - 1) [questions[i + 1], questions[i]] = [questions[i], questions[i + 1]];
  renderRows();
});

/* ================= PAGE 2: question editor ================= */
function testRow(t, i) {
  return `<div class="test" data-t="${i}">
    <textarea rows="2" data-tf="input" placeholder="2 3" aria-label="Test input">${esc(t.input)}</textarea>
    <textarea rows="2" data-tf="output" placeholder="5" aria-label="Expected output">${esc(t.output)}</textarea>
    <select data-tf="hidden" aria-label="Visibility"><option value="0" ${t.hidden ? "" : "selected"}>Visible</option><option value="1" ${t.hidden ? "selected" : ""}>Hidden</option></select>
    <button type="button" class="btn small danger" data-act="delTest" aria-label="Remove test case">✕</button>
  </div>`;
}
function renderEditor() {
  const q = draft, L = LANGS[q.lang];
  $("qForm").innerHTML = `
    <div class="qtop">
      <div>
        <input class="titlein" data-f="title" value="${esc(q.title)}" placeholder="Question title" aria-label="Question title" maxlength="100">
        <input class="topicin" data-f="topic" value="${esc(q.topic)}" placeholder="Topic, e.g. Data Structures &amp; Space-Time Tradeoffs" aria-label="Topic">
        <select class="topicin" data-f="difficulty" aria-label="Difficulty">
          ${["Easy", "Medium", "Hard"].map((level) => `<option value="${level}" ${q.difficulty === level ? "selected" : ""}>${level}</option>`).join("")}
        </select>
      </div>
      <label class="pointsbox">Points: <input type="number" data-f="points" min="1" max="100" value="${q.points}"></label>
    </div>

    <div>
      <div class="block-head"><span>Problem statement <span class="hint">(Markdown: **bold**, \`code\`)</span></span>
        <span class="toggle"><button type="button" class="btn small ${q.split ? "" : "on"}" data-act="edit">Edit</button><button type="button" class="btn small ${q.split ? "on" : ""}" data-act="split">Split preview</button></span>
      </div>
      <div class="stmt ${q.split ? "split" : ""}">
        <textarea data-f="body" rows="7" placeholder="Describe the task, the input and output format, and any constraints." aria-label="Problem statement">${esc(q.body)}</textarea>
        <div class="preview" id="preview">${md(q.body)}</div>
      </div>
    </div>

    <div class="limits">
      <div class="limit"><span>⏱ CPU time limit</span><span class="num"><input type="number" data-f="cpu" min="100" max="20000" step="100" value="${q.cpu}" aria-label="CPU time limit in ms"><span class="unit">ms</span></span></div>
      <div class="limit"><span>▤ Memory allocation</span><span class="num"><input type="number" data-f="mem" min="16" max="2048" step="16" value="${q.mem}" aria-label="Memory in MB"><span class="unit">MB</span></span></div>
    </div>

    <div>
      <div class="block-head"><span>&lt;/&gt; Starter code boilerplate</span>
        <select data-f="lang" aria-label="Language"><option value="Python" selected>${LANGS.Python.label}</option></select>
      </div>
      <div class="code">
        <div class="bar"><span>${L.file}</span><span>Pre-populated in candidate terminal</span></div>
        <textarea data-f="starter" rows="10" spellcheck="false" aria-label="Starter code">${esc(q.starter)}</textarea>
      </div>
    </div>

    <div>
      <div class="block-head"><span>Test cases <span class="hint">(visible ones are shown to students; hidden ones are only for grading)</span></span></div>
      <button type="button" class="btn small" data-act="addTest" style="margin-top:8px">+ Add test case</button>
      <div class="tests">${q.tests.map(testRow).join("")}</div>
    </div>

    <p class="error" id="editorErr" role="alert"></p>
    <div class="editor-foot">
      <button type="button" class="btn" data-act="cancel">Cancel</button>
      <button type="submit" class="btn primary">${editingId ? "Save changes" : "Save question"}</button>
    </div>`;
}
$("qForm").addEventListener("input", (e) => {
  const f = e.target.dataset.f, tf = e.target.dataset.tf;
  if (tf) {
    const t = draft.tests[Number(e.target.closest(".test").dataset.t)];
    if (tf === "hidden") t.hidden = e.target.value === "1"; else t[tf] = e.target.value;
  } else if (f === "lang") {
    const wasDefault = !draft.starter.trim() || draft.starter === LANGS[draft.lang].tpl;
    draft.lang = e.target.value;
    if (wasDefault) draft.starter = LANGS[draft.lang].tpl;
    renderEditor();
  } else if (f) {
    draft[f] = ["points", "cpu", "mem"].includes(f) ? Number(e.target.value) : e.target.value;
    if (f === "body") $("preview").innerHTML = md(draft.body);
    if (f === "title") e.target.classList.remove("field-err");
  }
});
// Tab key inserts spaces in the starter code editor
$("qForm").addEventListener("keydown", (e) => {
  if (e.key === "Tab" && e.target.dataset.f === "starter") {
    e.preventDefault();
    e.target.setRangeText("    ", e.target.selectionStart, e.target.selectionEnd, "end");
    e.target.dispatchEvent(new Event("input", { bubbles: true }));
  }
});
$("qForm").addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const act = b.dataset.act;
  if (act === "cancel") return leaveEditor();
  if (act === "edit") draft.split = false;
  if (act === "split") draft.split = true;
  if (act === "addTest") draft.tests.push(blankTest());
  if (act === "delTest") {
    const index = Number(b.closest(".test").dataset.t);
    const removed = draft.tests[index];
    if (removed && removed.server) {
      (draft._deletedTests = draft._deletedTests || []).push(removed.id);
    }
    draft.tests.splice(index, 1);
    if (!draft.tests.length) draft.tests.push(blankTest());
  }
  renderEditor();
});
$("qForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const p = problems(draft);
  if (p.length) {
    $("editorErr").innerHTML = p.map(esc).join("<br>");
    if (!draft.title.trim()) $("qForm").querySelector('[data-f="title"]').classList.add("field-err");
    return;
  }
  draft.title = draft.title.trim(); draft.topic = draft.topic.trim();
  const serverTestsBefore = draft.tests.filter((t) => t.server).map((t) => t.id);
  draft.tests = goodTests(draft);
  const keptServerTests = new Set(draft.tests.filter((t) => t.server).map((t) => t.id));
  const removedServerTests = serverTestsBefore.filter((id) => !keptServerTests.has(id));
  if (removedServerTests.length) {
    draft._deletedTests = (draft._deletedTests || []).concat(removedServerTests);
  }

  // Save the question on the server when its exam already exists (US-04).
  // Before the exam is saved, questions stay local and are uploaded with it.
  let testFailures = [];
  if (editingExamId) {
    const button = e.submitter;
    if (button) button.disabled = true;
    $("editorErr").textContent = "";
    try {
      const data = editingId && draft.server
        ? await api(`/api/questions/${draft.id}`, { method: "PATCH", body: JSON.stringify(questionBody(draft)) })
        : await api(`/api/exams/${editingExamId}/questions`, { method: "POST", body: JSON.stringify(questionBody(draft)) });
      applyServerQuestion(draft, data);
      testFailures = await syncTests(draft);   // US-05
    } catch (err) {
      $("editorErr").textContent = err.message || "Could not save the question.";
      if (button) button.disabled = false;
      return;
    } finally {
      if (button) button.disabled = false;
    }
  }

  if (editingId) {
    const at = questions.findIndex((q) => q.id === editingId);
    if (at >= 0) questions[at] = draft; else questions.push(draft);
  } else {
    questions.push(draft);
  }
  toast(testFailures.length
    ? `Question saved, but ${testFailures.length} test case(s) could not be saved.`
    : (editingId ? "Question updated" : "Question added"));
  $("qErr").textContent = "";
  leaveEditor();
});
$("backBtn").addEventListener("click", () => {
  if (!draft || confirm("Leave without saving this question?")) leaveEditor();
});
function leaveEditor() { draft = null; editingId = null; location.hash = "create"; }

/* ================= exams (loaded from the server) ================= */
let exams = [];          // the list currently shown in the table (filtered)
let allExams = [];       // every non-archived exam, for the stat cards
let examFilter = "";     // "" = All; otherwise draft, published or closed
let showArchived = false; // the table shows archived exams only
let editingExamId = null;
let loadedExam = null;   // the exam as the server returned it while editing
const fromServer = (s) => (s ? new Date(s + "Z") : null);
function toLocalInput(date) {
  if (!date) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function examStatus(e) {
  if (e.status === "draft") return "Draft";
  if (e.status === "archived") return "Archived";
  if (e.status === "closed") return "Completed";
  // published: the browser clock only picks the label, the server owns the window.
  const opens = fromServer(e.opens_at), closes = fromServer(e.closes_at), now = Date.now();
  if (opens && now < opens.getTime()) return "Scheduled";
  if (closes && now >= closes.getTime()) return "Completed";
  return "Live";
}
function classLabel(c) {
  return c.name + (c.section ? " (" + c.section + ")" : "");
}
function examTable(list) {
  return `<div class="table-wrap"><table>
    <thead><tr><th>Exam</th><th>Classes</th><th>Starts</th><th>Duration</th><th>Questions</th><th>Status</th><th>Actions</th></tr></thead>
    <tbody>${list.map((e) => { const s = examStatus(e); const start = fromServer(e.opens_at);
      const classes = (e.classes || []).map(classLabel).join(", ") || "No class";
      return `<tr data-id="${e.id}">
      <td><strong>${esc(e.title)}</strong></td><td>${esc(classes)}</td>
      <td>${start ? fmt(start) : "Not set"}</td><td>${e.duration_minutes} min</td>
      <td>${e.question_count} · ${Number(e.total_points) || 0} pts</td>
      <td><span class="pill ${s}">${s}</span></td>
      <td>${e.status === "archived"
        ? `<button type="button" class="btn small" data-act="unarchive">Unarchive</button>`
        : `<button type="button" class="btn small" data-act="edit">Edit</button><a class="btn small" href="/teacher/exams/${Number(e.id)}/monitor">Live monitor</a><button type="button" class="btn small" data-act="extensions">Extra time</button>${e.status === "published"
            ? `<button type="button" class="btn small" data-act="unpublish">Unpublish</button>` : ""}<button type="button" class="btn small" data-act="archive">Archive</button><button type="button" class="btn small danger" data-act="del">Delete</button>`}</td>
    </tr>`; }).join("")}</tbody></table></div>`;
}
const emptyExams = `<div class="empty" style="margin-top:12px"><p>You haven't created any exams yet.</p><button type="button" class="btn primary" data-act="new">+ Create your first exam</button></div>`;
const emptyFiltered = `<div class="empty" style="margin-top:12px"><p>No exams with this status.</p></div>`;
const emptyArchived = `<div class="empty" style="margin-top:12px"><p>No archived exams.</p></div>`;

async function loadExams() {
  $("today").textContent = new Date().toLocaleDateString([], { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  $("examList").innerHTML = `<div class="empty"><p>Loading…</p></div>`;
  const query = showArchived
    ? "?status=archived"
    : (examFilter ? "?status=" + encodeURIComponent(examFilter) : "");
  try {
    // The table shows the filtered list; the stat cards always count every non-archived exam.
    const [shown, all] = await Promise.all([
      api("/api/exams" + query),
      showArchived || examFilter ? api("/api/exams") : Promise.resolve(null)
    ]);
    exams = shown;
    allExams = all || shown;
  } catch (err) {
    $("examList").innerHTML = `<div class="empty"><p>${esc(err.message || "Could not load your exams.")}</p></div>`;
    return;
  }
  renderDashboard();
}
function renderFilterButtons() {
  document.querySelectorAll("#examFilters [data-filter]").forEach((b) => {
    const on = !showArchived && b.dataset.filter === examFilter;
    b.classList.toggle("on", on);
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.disabled = showArchived;
  });
  $("showArchived").checked = showArchived;
}
function renderDashboard() {
  const st = allExams.map(examStatus);
  const live = st.filter((s) => s === "Live").length;
  $("stTotal").textContent = allExams.length;
  $("stUpcoming").textContent = st.filter((s) => s === "Scheduled").length;
  $("stLive").textContent = live;
  $("stDraft").textContent = st.filter((s) => s === "Draft").length;
  $("navLiveCount").textContent = live + " Live";
  $("navLive").hidden = live === 0;
  const liveExam = exams.find((e) => examStatus(e) === "Live");
  const navMonitor = $("navMonitor");
  if (navMonitor) {
    navMonitor.href = liveExam ? `/teacher/exams/${Number(liveExam.id)}/monitor` : "#dashboard";
    navMonitor.title = liveExam ? `Open live monitor for ${liveExam.title}` : "No exam is live right now";
  }
  renderFilterButtons();
  $("examList").innerHTML = exams.length
    ? examTable(exams)
    : (showArchived ? emptyArchived : (allExams.length ? emptyFiltered : emptyExams));
}
function startNewExam() {
  if (onExtensionPage()) { location.href = "/teacher/dashboard#create"; return; }
  const inForm = !$("examView").hidden || !$("questionView").hidden;
  if (inForm && (form.title.value.trim() || questions.length) && !confirm("Start a new exam? What you typed so far will be cleared.")) return;
  draft = null; resetAll(); editingExamId = null; location.hash = "create";
  if (location.hash === "#create") route();
}
async function openExam(examId) {
  let data;
  try {
    data = await api(`/api/exams/${examId}`);
  } catch (err) {
    toast(err.message || "Could not open the exam.");
    return;
  }

  resetAll();
  editingExamId = data.id;
  loadedExam = data;
  form.title.value = data.title;
  form.duration.value = data.duration_minutes;
  form.start.value = toLocalInput(fromServer(data.opens_at));
  form.closes.value = toLocalInput(fromServer(data.closes_at));
  // A close time that isn't start + duration was set by hand: keep it when start changes.
  closeEdited = form.closes.value !== "" && form.closes.value !== defaultClose();
  // Tick the exam's classes. GET /api/exams/<id> doesn't list them, so use the
  // "classes" of this exam in the list the dashboard already loaded (GET /api/exams).
  const listed = exams.concat(allExams).find((x) => x.id === data.id);
  ((listed && listed.classes) || []).forEach((c) => selectedClassIds.add(c.id));
  loadedClassIds = [...selectedClassIds];
  // TODO: warn and notes are not stored by the API yet; they keep their defaults.

  const locked = data.locked_fields || [];
  form.duration.disabled = locked.includes("duration_minutes");
  form.start.disabled = locked.includes("opens_at");
  form.closes.disabled = locked.includes("closes_at");
  $("lockNote").hidden = locked.length === 0;

  questions = [];
  let testsFailed = false;
  for (const serverQuestion of data.questions || []) {
    const q = applyServerQuestion({ lang: "Python", topic: "", split: false, tests: [] },
                                  serverQuestion);
    try {
      const tests = await api(`/api/questions/${q.id}/tests`);
      q.tests = tests.map((t) => applyServerTest({ input: "", output: "", hidden: false }, t));
    } catch (err) {
      testsFailed = true;
    }
    questions.push(q);
  }
  if (testsFailed) toast("Some test cases could not be loaded.");

  location.hash = "create";
  route();
}
async function onExamTableClick(ev) {
  const b = ev.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "new") return startNewExam();
  const examId = Number(b.closest("tr").dataset.id);
  if (b.dataset.act === "edit") return openExam(examId);
  if (b.dataset.act === "extensions") return openExtensions(examId);
  if (b.dataset.act === "archive") {
    if (!confirm("Archive this exam? You can unarchive it later.")) return;
    b.disabled = true;
    try {
      await api(`/api/exams/${examId}/archive`, { method: "POST" });
      toast("Exam archived");
      loadExams();
    } catch (err) {
      toast(err.message || "Could not archive the exam.");
      b.disabled = false;
    }
    return;
  }
  if (b.dataset.act === "unpublish") {
    if (!confirm("Unpublish this exam? Students will no longer see it, and it goes back to drafts.")) return;
    b.disabled = true;
    try {
      await api(`/api/exams/${examId}/unpublish`, { method: "POST" });
      toast("Back to drafts");
      loadExams();
    } catch (err) {
      // 409 once students have started: the only way out then is archiving.
      toast(err.fields && err.fields.exam
        ? `${err.message} Archive it instead.`
        : (err.message || "Could not unpublish the exam."));
      b.disabled = false;
    }
    return;
  }
  if (b.dataset.act === "unarchive") {
    b.disabled = true;
    try {
      const data = await api(`/api/exams/${examId}/unarchive`, { method: "POST" });
      toast(data.status === "closed" ? "Moved to completed" : "Back to drafts");
      loadExams();
    } catch (err) {
      toast(err.message || "Could not unarchive the exam.");
      b.disabled = false;
    }
    return;
  }
  if (b.dataset.act !== "del") return;
  if (!confirm("Delete this exam and all its questions?")) return;
  b.disabled = true;
  try {
    await api(`/api/exams/${examId}`, { method: "DELETE" });
    toast("Exam deleted");
    loadExams();
  } catch (err) {
    toast(err.message || "Could not delete the exam.");
    b.disabled = false;
  }
}
$("examList").addEventListener("click", onExamTableClick);
$("examFilters").addEventListener("click", (e) => {
  const b = e.target.closest("[data-filter]"); if (!b) return;
  if (showArchived || b.dataset.filter === examFilter) return;
  examFilter = b.dataset.filter;
  loadExams();
});
$("showArchived").addEventListener("change", (e) => {
  showArchived = e.target.checked;
  if (showArchived) examFilter = "";
  loadExams();
});
document.addEventListener("click", (ev) => { if (ev.target.closest("[data-new]")) startNewExam(); });
$("newExamBtn").addEventListener("click", startNewExam);
const sideCreate = $("sideCreate");
if (sideCreate) sideCreate.addEventListener("click", startNewExam);
$("toDash").addEventListener("click", () => {
  if ((form.title.value.trim() || questions.length) && !confirm("Leave without saving this exam?")) return;
  location.hash = "dashboard";
});

/* ================= time extensions (US-09) ================= */
let extExamId = null;
function extStatus(row) {
  if (row.can_extend) return { label: "Active", cls: "active" };
  if (row.status === "not_started") return { label: "Not started", cls: "" };
  if (row.status === "submitted") return { label: "Submitted", cls: "submitted" };
  if (row.status === "expired") return { label: "Expired", cls: "ended" };
  return { label: "Ended", cls: "ended" };
}
function extSummary(row) {
  const parts = [];
  if (Number(row.time_multiplier) !== 1) parts.push(`${Number(row.time_multiplier)}× time`);
  if (Number(row.extra_minutes)) parts.push(`+${Number(row.extra_minutes)} min`);
  return parts.length ? parts.join(" and ") : "No extension yet";
}
function extensionUrl(examId) {
  return `/teacher/dashboard/extension?exam=${encodeURIComponent(examId)}`;
}
function onExtensionPage() {
  return location.pathname.replace(/\/+$/, "") === "/teacher/dashboard/extension";
}
function openExtensions(examId) {
  location.href = extensionUrl(examId);
}
async function loadExtensions(examId) {
  $("extError").textContent = "";
  $("extList").innerHTML = "";
  $("extLoading").hidden = false;
  let data;
  try {
    data = await api(`/api/exams/${examId}/sessions`);
  } catch (err) {
    if (extExamId !== examId) return;
    $("extLoading").hidden = true;
    $("extError").textContent = err.message || "Could not load students for this exam.";
    return;
  }
  if (extExamId !== examId) return;
  $("extLoading").hidden = true;
  const exam = data.exam || {};
  $("extExamName").textContent = exam.title || "Exam";
  $("extExamMeta").textContent = `${exam.duration_minutes || 0} min duration` +
    (exam.closes_at ? ` · closes ${fmt(fromServer(exam.closes_at))}` : "");
  renderExtensions(data.students || []);
}
function renderExtensions(students) {
  if (!students.length) {
    $("extList").innerHTML = `<div class="empty"><p>No students are in this exam's classes yet.</p></div>`;
    return;
  }
  $("extList").innerHTML = students.map((row) => {
    const st = extStatus(row);
    const deadline = row.deadline_at ? fmt(fromServer(row.deadline_at)) : null;
    const details = [];
    if (deadline) details.push(`Deadline ${deadline}`);
    details.push(extSummary(row));
    if (row.can_extend) details.push(`${Math.floor(row.seconds_left / 60)} min left`);
    const formHtml = row.can_extend
      ? `<form class="ext-form" data-session-id="${Number(row.session_id)}" data-student-name="${esc(row.name)}">
          <label>Time multiplier
            <input type="number" name="time_multiplier" min="1" max="10" step="0.05" value="${Number(row.time_multiplier)}" required>
          </label>
          <label>Extra minutes
            <input type="number" name="extra_minutes" min="0" max="1440" step="1" value="${Number(row.extra_minutes)}" required>
          </label>
          <button type="submit" class="btn small primary">Grant extension</button>
          <span class="error ext-row-error" role="alert"></span>
        </form>`
      : `<p class="ext-note">${row.session_id === null
          ? "Extra time can be granted once the student starts this exam."
          : "This session has ended; extra time can no longer be granted."}</p>`;
    return `<div class="ext-row" data-student-id="${Number(row.student_id)}">
      <div class="ext-info">
        <div class="ext-name"><strong>${esc(row.name)}</strong>
          <span class="muted">${esc(row.email)}</span>
          <span class="ext-status ${st.cls}">${st.label}</span>
        </div>
        <p class="ext-meta">${esc(details.join(" · "))}</p>
      </div>
      ${formHtml}
    </div>`;
  }).join("");
}
$("extList").addEventListener("submit", async (e) => {
  const formEl = e.target.closest(".ext-form");
  if (!formEl) return;
  e.preventDefault();
  const errorEl = formEl.querySelector(".ext-row-error");
  errorEl.textContent = "";
  const button = formEl.querySelector('button[type="submit"]');
  if (button) button.disabled = true;
  try {
    await api(`/api/sessions/${formEl.dataset.sessionId}/extension`, {
      method: "POST",
      body: JSON.stringify({
        time_multiplier: Number(formEl.elements.time_multiplier.value),
        extra_minutes: Number(formEl.elements.extra_minutes.value)
      })
    });
    toast(`Extra time granted to ${formEl.dataset.studentName || "student"}`);
    await loadExtensions(extExamId);
  } catch (err) {
    const fields = err.fields || {};
    errorEl.textContent = fields.time_multiplier || fields.extra_minutes || err.message || "Could not grant extra time.";
    if (button) button.disabled = false;
  }
});
$("extExamSelect").addEventListener("change", (e) => {
  const examId = Number(e.target.value);
  if (!examId) return;
  extExamId = examId;
  history.replaceState(null, "", extensionUrl(examId));
  loadExtensions(examId);
});
$("extRefresh").addEventListener("click", () => { if (extExamId) loadExtensions(extExamId); });
$("extBack").addEventListener("click", () => { location.href = "/teacher/dashboard"; });
async function initExtensionPage() {
  const requested = Number(new URLSearchParams(location.search).get("exam")) || null;
  let list;
  try {
    list = await api("/api/exams");
  } catch (err) {
    $("extLoading").hidden = true;
    $("extError").textContent = err.message || "Could not load your exams.";
    return;
  }
  if (!list.length) {
    $("extLoading").hidden = true;
    $("extError").textContent = "Create an exam first, then come back here to grant extra time.";
    return;
  }
  const select = $("extExamSelect");
  select.innerHTML = list.map((exam) => `<option value="${Number(exam.id)}">${esc(exam.title)}</option>`).join("");
  select.hidden = false;
  const chosen = list.some((exam) => exam.id === requested) ? requested : list[0].id;
  select.value = String(chosen);
  if (chosen !== requested) history.replaceState(null, "", extensionUrl(chosen));
  extExamId = chosen;
  loadExtensions(chosen);
}

/* ================= routing between the pages ================= */
const VIEWS = { dashboard: "dashView", exams: "dashView", create: "examView", question: "questionView" };
function route() {
  if (onExtensionPage()) return;
  let view = location.hash.slice(1) || "dashboard";
  if (view === "question" && !draft) { location.replace("#create"); return; }
  if (!VIEWS[view]) view = "dashboard";
  ["dashView", "examView", "questionView", "extensionsView"].forEach((id) => ($(id).hidden = id !== VIEWS[view]));
  const onDashboard = view === "dashboard";
  const onExams = view === "exams";
  $("navDashboard").classList.toggle("is-active", onDashboard);
  if (onDashboard) $("navDashboard").setAttribute("aria-current", "page");
  else $("navDashboard").removeAttribute("aria-current");
  const navExams = $("navExams");
  if (navExams) {
    navExams.classList.toggle("is-active", onExams);
    if (onExams) navExams.setAttribute("aria-current", "page");
    else navExams.removeAttribute("aria-current");
  }
  const sideCreate = $("sideCreate");
  if (sideCreate) sideCreate.classList.toggle("is-active", view === "create" || view === "question");
  if (view === "dashboard" || view === "exams") loadExams();
  if (view === "create") {
    renderRows();
    loadClasses();   // fresh list each time the form opens; the ticks are kept in selectedClassIds
    $("examPageTitle").textContent = editingExamId ? "Edit Exam" : "Create New Exam";
  }
  if (onExams) {
    const title = $("examsTitle");
    if (title) title.scrollIntoView();
  } else {
    window.scrollTo(0, 0);
  }
}
if (onExtensionPage()) {
  initExtensionPage();
} else {
  window.addEventListener("hashchange", route);
  route();
}

/* ================= publish (US-08) ================= */
function showProblems(list) {
  $("problemList").innerHTML = list.map((p) => `<li>${esc(p)}</li>`).join("");
  $("publishProblems").hidden = false;
  $("publishProblems").scrollIntoView({ behavior: "smooth", block: "center" });
}
function hideProblems() {
  $("publishProblems").hidden = true;
  $("problemList").innerHTML = "";
}
// The exam is already saved as a draft. Ask the server what still blocks it, then publish.
// The server's problems list decides; the page doesn't repeat those rules.
async function tryPublish(examId, note) {
  let check;
  try {
    check = await api(`/api/exams/${examId}/publish-check`);
  } catch (err) {
    showProblems([err.message || "Could not check the exam."]);
    return;
  }
  if (!check.can_publish) {
    showProblems(check.problems);
    if (note) toast(note);
    return;
  }
  try {
    const published = await api(`/api/exams/${examId}/publish`, { method: "POST" });
    const opens = fromServer(published.opens_at);
    toast(note || `Exam published. It opens at ${opens ? fmt(opens) : "its start time"}.`);
    resetAll();
    location.hash = "dashboard";
  } catch (err) {
    // 409: something changed since the check, or the exam is no longer a draft.
    const problems = err.problems || [];
    showProblems(problems.length ? problems : [err.message || "Could not publish the exam."]);
  }
}

/* ================= submit exam ================= */
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const status = e.submitter.dataset.status;
  const editing = editingExamId !== null;
  ["titleErr", "timeErr", "qErr"].forEach((id) => ($(id).textContent = ""));
  form.title.classList.remove("field-err");
  hideProblems();
  // "Schedule exam" saves, then publishes a draft. A published exam is only saved.
  const wantsPublish = status === "Scheduled" && (!editing || loadedExam.status === "draft");
  let ok = true;

  if (!form.title.value.trim()) {
    $("titleErr").textContent = "Enter a title so you can find this exam later.";
    form.title.classList.add("field-err"); ok = false;
  }
  // Early hints only. What blocks publishing (classes, times, questions, hidden tests)
  // comes from the server's publish-check after the save.
  if (wantsPublish) {
    const dur = Number(form.duration.value);
    if (form.start.value && !form.start.disabled && new Date(form.start.value) <= new Date()) {
      $("timeErr").textContent = "The start time must be in the future."; ok = false;
    } else if (!dur || dur < 5 || dur > 300) {
      $("timeErr").textContent = "Duration must be between 5 and 300 minutes."; ok = false;
    }
  }
  const closeProblem = closeTimeProblem();
  if (closeProblem && !$("timeErr").textContent) { $("timeErr").textContent = closeProblem; ok = false; }
  if (!ok) { (document.querySelector(".error:not(:empty)") || form).scrollIntoView({ behavior: "smooth", block: "center" }); return; }

  const exam = {
    id: editingExamId || null, title: form.title.value.trim(),
    start: form.start.value, duration: Number(form.duration.value),
    // TODO: not stored by the API yet
    warnAfter: Number(form.warn.value), notes: form.notes.value.trim(),
    questions: JSON.parse(JSON.stringify(questions))
  };

  // New exams are created on the server (US-02). Questions and test cases are
  // saved separately by US-04/US-05.
  let warning = "";
  let created = null;   // the new exam as POST /api/exams returned it
  if (editing) {
    const payload = {};
    const locked = loadedExam.locked_fields || [];
    const newTitle = form.title.value.trim();
    if (newTitle !== loadedExam.title) payload.title = newTitle;

    const newStart = form.start.value ? new Date(form.start.value) : null;
    const newDuration = Number(form.duration.value) || 0;
    const newClose = form.closes.value ? new Date(form.closes.value) : null;
    if (!locked.includes("duration_minutes") && newDuration !== Number(loadedExam.duration_minutes))
      payload.duration_minutes = newDuration;
    if (!locked.includes("opens_at") &&
        form.start.value !== toLocalInput(fromServer(loadedExam.opens_at)))
      payload.opens_at = newStart ? newStart.toISOString() : null;
    if (!locked.includes("closes_at") &&
        toLocalInput(newClose) !== toLocalInput(fromServer(loadedExam.closes_at)))
      payload.closes_at = newClose ? newClose.toISOString() : null;

    const saveClassList = classesChanged();
    if (!Object.keys(payload).length && !saveClassList && !wantsPublish) { toast("Nothing to change."); return; }

    const button = e.submitter;
    if (button) button.disabled = true;
    try {
      // 1. the exam itself
      if (Object.keys(payload).length) {
        const updated = await api(`/api/exams/${editingExamId}`,
                                  { method: "PATCH", body: JSON.stringify(payload) });
        loadedExam = { ...loadedExam, ...(updated || {}) };   // a retry only resends what's left
      }
    } catch (err) {
      showApiError(err);
      if (button) button.disabled = false;
      return;
    }
    // 2. its classes (the exam is already saved, so a failure here only warns)
    if (saveClassList) {
      try {
        await saveClasses(editingExamId);
      } catch (err) {
        $("timeErr").textContent = `Exam saved, but its classes were not: ${classError(err)}`;
        if (button) button.disabled = false;
        return;
      }
      loadedClassIds = [...selectedClassIds];
    }
    // 3. publish a draft ("Schedule exam")
    if (wantsPublish) {
      await tryPublish(editingExamId);
      if (button) button.disabled = false;
      return;
    }
    if (button) button.disabled = false;
    toast("Exam updated");
    resetAll();
    location.hash = "dashboard";
    return;
  }
  if (!editingExamId) {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const payload = {
      title: exam.title,
      duration_minutes: exam.duration,
      language: "python",   // Python only for now
      opens_at: exam.start ? new Date(exam.start).toISOString() : null,
      closes_at: form.closes.value ? new Date(form.closes.value).toISOString() : null
    };
    const button = e.submitter;
    if (button) button.disabled = true;
    try {
      const response = await fetch("/api/exams", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "Accept": "application/json",
          "X-CSRFToken": csrfMeta ? csrfMeta.content : ""
        },
        body: JSON.stringify(payload)
      });
      const data = await response.json().catch(() => ({}));
      if (response.status === 401) { location.href = "/login?next=/teacher/dashboard"; return; }
      if (!response.ok) { toast(data.message || "Could not save the exam. Check the details and try again."); return; }
      created = data;
      exam.id = data.id;
      exam.status = data.status === "draft" ? "Draft" : status;

      // Save the ticked classes (US-08), even an empty list for a draft.
      let classWarning = "";
      try {
        await saveClasses(exam.id);
        loadedClassIds = [...selectedClassIds];
      } catch (err) {
        classWarning = `Exam saved, but its classes were not: ${classError(err)}`;
      }

      // Upload the questions that were written before the exam had an id (US-04),
      // then their test cases (US-05).
      const failed = [];
      let failedTests = 0;
      for (const q of exam.questions) {
        try {
          if (!q.server) {
            const saved = await api(`/api/exams/${exam.id}/questions`,
                                    { method: "POST", body: JSON.stringify(questionBody(q)) });
            applyServerQuestion(q, saved);
          }
          failedTests += (await syncTests(q)).length;
        } catch (err) {
          failed.push(q.title || "Untitled question");
        }
      }
      if (failed.length) warning = `Exam saved, but ${failed.length} question(s) could not be saved: ${failed.join(", ")}`;
      else if (failedTests) warning = `Exam saved, but ${failedTests} test case(s) could not be saved.`;
      if (classWarning) warning = warning ? `${classWarning} ${warning}` : classWarning;
    } catch (err) {
      toast("Could not reach the server. The exam was not saved.");
      return;
    } finally {
      if (button) button.disabled = false;
    }
  }

  if (wantsPublish && created) {
    // From here the form edits the exam that now exists, so fixing a problem and
    // pressing "Schedule exam" again saves to it instead of creating a second one.
    editingExamId = created.id;
    loadedExam = created;
    questions = exam.questions;
    $("examPageTitle").textContent = "Edit Exam";
    renderRows();
    const button = e.submitter;
    if (button) button.disabled = true;
    await tryPublish(created.id, warning);
    if (button) button.disabled = false;
    return;
  }

  // The dashboard reloads the list from the server when it opens again.
  toast(warning || "Draft saved");
  resetAll();
  location.hash = "dashboard";
});
function resetAll() {
  form.reset();
  ["titleErr", "timeErr", "qErr"].forEach((id) => ($(id).textContent = ""));
  form.duration.disabled = false;
  form.start.disabled = false;
  form.closes.disabled = false;
  closeEdited = false;
  hideProblems();
  $("lockNote").hidden = true;
  loadedExam = null;
  questions = [];
  editingExamId = null;
  selectedClassIds.clear();
  loadedClassIds = [];
  renderClassList();
  renderRows();
}
$("cancelBtn").addEventListener("click", resetAll);
