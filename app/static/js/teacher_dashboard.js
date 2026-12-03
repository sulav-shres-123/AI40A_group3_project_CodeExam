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
  if (!response.ok) throw new Error((data && data.message) || "The server could not save this.");
  return data;
}
function questionBody(q) {
  return {
    title: q.title,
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

const sectionSize = { "CS200-A": 15, "CS200-B": 15 };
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
  return { id: ++nextId, title: "", topic: "", points: 10, body: "", cpu: 1000, mem: 256, lang: "Python",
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
  $("sCourse").textContent = form.course.value;
  $("sStudents").textContent = sectionSize[form.course.value];
  $("sDur").textContent = dur + " min";
  $("sCount").textContent = questions.length;
  $("sPoints").textContent = questions.reduce((s, q) => s + (Number(q.points) || 0), 0);
  const start = form.start.value ? new Date(form.start.value) : null;
  $("sStart").textContent = start ? fmt(start) : "Not set";
  $("sEnd").textContent = start && dur ? fmt(new Date(start.getTime() + dur * 60000)) : "—";
  $("sPicked").innerHTML = questions.map((q) => `<li>${esc(q.title)} (${q.points})</li>`).join("");
}
form.addEventListener("input", renderSummary);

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
  persistQuestions();
  renderRows();
});

/* ================= PAGE 2: question editor ================= */
function testRow(t, i) {
  return `<div class="test" data-t="${i}">
    <textarea rows="2" data-tf="input" placeholder="Input" aria-label="Test input">${esc(t.input)}</textarea>
    <textarea rows="2" data-tf="output" placeholder="Expected output" aria-label="Expected output">${esc(t.output)}</textarea>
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
      <div class="tests">${q.tests.map(testRow).join("")}</div>
      <button type="button" class="btn small" data-act="addTest" style="margin-top:8px">+ Add test case</button>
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
  persistQuestions();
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

/* ================= exams (saved in this browser) ================= */
let exams = [];
let editingExamId = null;
try { exams = JSON.parse(localStorage.getItem("codeexam_exams") || "[]"); } catch (err) { exams = []; }
exams.forEach((exam) => (exam.questions || []).forEach((q) => { q.lang = "Python"; }));
exams.forEach((x) => x.questions.forEach((q) => { nextId = Math.max(nextId, q.id); }));
function persist() { try { localStorage.setItem("codeexam_exams", JSON.stringify(exams)); } catch (err) { /* storage unavailable */ } }
// Keep the saved exam copy in sync when a question is saved/removed on its own,
// so a reload still knows the server ids instead of re-creating questions.
function persistQuestions() {
  if (!editingExamId) return;
  const exam = exams.find((x) => x.id === editingExamId);
  if (exam) { exam.questions = JSON.parse(JSON.stringify(questions)); persist(); }
}

function examStatus(e) {
  if (e.status === "Draft") return "Draft";
  const s = new Date(e.start).getTime(), end = s + e.duration * 60000, now = Date.now();
  return now < s ? "Scheduled" : now < end ? "Live" : "Completed";
}
function examTable(list) {
  return `<div class="table-wrap"><table>
    <thead><tr><th>Exam</th><th>Course</th><th>Starts</th><th>Duration</th><th>Questions</th><th>Status</th><th>Actions</th></tr></thead>
    <tbody>${list.map((e) => { const s = examStatus(e); return `<tr data-id="${e.id}">
      <td><strong>${esc(e.title)}</strong></td><td>${esc(e.course)}</td>
      <td>${e.start ? fmt(new Date(e.start)) : "Not set"}</td><td>${e.duration} min</td>
      <td>${e.questions.length} · ${e.questions.reduce((t, q) => t + (Number(q.points) || 0), 0)} pts</td>
      <td><span class="pill ${s}">${s}</span></td>
      <td><button type="button" class="btn small" data-act="edit">Edit</button><button type="button" class="btn small danger" data-act="del">Delete</button></td>
    </tr>`; }).join("")}</tbody></table></div>`;
}
const emptyExams = `<div class="empty" style="margin-top:12px"><p>You haven't created any exams yet.</p><button type="button" class="btn primary" data-act="new">+ Create your first exam</button></div>`;

function renderDashboard() {
  $("today").textContent = new Date().toLocaleDateString([], { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const st = exams.map(examStatus);
  $("stTotal").textContent = exams.length;
  $("stUpcoming").textContent = st.filter((s) => s === "Scheduled").length;
  $("stLive").textContent = st.filter((s) => s === "Live").length;
  $("stDraft").textContent = st.filter((s) => s === "Draft").length;
  $("examList").innerHTML = exams.length
    ? examTable(exams)
    : emptyExams;
}
function startNewExam() {
  const inForm = !$("examView").hidden || !$("questionView").hidden;
  if (inForm && (form.title.value.trim() || questions.length) && !confirm("Start a new exam? What you typed so far will be cleared.")) return;
  draft = null; resetAll(); editingExamId = null; location.hash = "create";
  if (location.hash === "#create") route();
}
function openExam(e) {
  resetAll();
  editingExamId = e.id;
  form.title.value = e.title; form.course.value = e.course; form.duration.value = e.duration;
  form.start.value = e.start; form.warn.value = String(e.warnAfter); form.notes.value = e.notes;
  questions = JSON.parse(JSON.stringify(e.questions));
  location.hash = "create";
  route();
}
function onExamTableClick(ev) {
  const b = ev.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "new") return startNewExam();
  const ex = exams.find((x) => x.id === Number(b.closest("tr").dataset.id));
  if (b.dataset.act === "edit") return openExam(ex);
  if (b.dataset.act === "del" && confirm("Delete this exam?")) { exams = exams.filter((x) => x !== ex); persist(); toast("Exam deleted"); route(); }
}
$("examList").addEventListener("click", onExamTableClick);
document.addEventListener("click", (ev) => { if (ev.target.closest("[data-new]")) startNewExam(); });
$("newExamBtn").addEventListener("click", startNewExam);
$("sideCreate").addEventListener("click", startNewExam);
function goClasses() { location.hash = "classes"; if (location.hash === "#classes") route(); }
$("classesBtn").addEventListener("click", goClasses);
$("sideClasses").addEventListener("click", goClasses);
$("classesToDash").addEventListener("click", () => { location.hash = "dashboard"; if (location.hash === "#dashboard") route(); });
$("menuBtn").addEventListener("click", () => $("sidebar").classList.toggle("open"));
$("toDash").addEventListener("click", () => {
  if ((form.title.value.trim() || questions.length) && !confirm("Leave without saving this exam?")) return;
  location.hash = "dashboard";
});

/* ================= routing between the pages ================= */
const VIEWS = { dashboard: "dashView", create: "examView", question: "questionView", classes: "classesView" };
function route() {
  let view = location.hash.slice(1) || "dashboard";
  if (view === "question" && !draft) { location.replace("#create"); return; }
  if (!VIEWS[view]) view = "dashboard";
  ["dashView", "examView", "questionView", "classesView"].forEach((id) => ($(id).hidden = id !== VIEWS[view]));
  document.querySelectorAll(".sidebar a").forEach((a) => a.classList.toggle("active", a.dataset.view === view));
  $("sideCreate").classList.toggle("active", view === "create" || view === "question");
  $("sideClasses").classList.toggle("active", view === "classes");
  $("sidebar").classList.remove("open");
  if (view === "dashboard") renderDashboard();
  if (view === "classes") loadRosterClasses();
  if (view === "create") { renderRows(); $("examPageTitle").textContent = editingExamId ? "Edit Exam" : "Create New Exam"; }
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", route);

/* ================= submit exam ================= */
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const status = e.submitter.dataset.status;
  ["titleErr", "timeErr", "qErr"].forEach((id) => ($(id).textContent = ""));
  form.title.classList.remove("field-err");
  let ok = true;

  if (!form.title.value.trim()) {
    $("titleErr").textContent = "Enter a title so you can find this exam later.";
    form.title.classList.add("field-err"); ok = false;
  }
  if (status === "Scheduled") {
    const dur = Number(form.duration.value);
    if (!form.start.value) { $("timeErr").textContent = "Choose a start date and time to schedule the exam."; ok = false; }
    else if (new Date(form.start.value) <= new Date()) { $("timeErr").textContent = "The start time must be in the future."; ok = false; }
    else if (!dur || dur < 5 || dur > 300) { $("timeErr").textContent = "Duration must be between 5 and 300 minutes."; ok = false; }
    if (!questions.length) { $("qErr").textContent = "Add at least one question to schedule the exam, or save it as a draft."; ok = false; }
  }
  if (!ok) { (document.querySelector(".error:not(:empty)") || form).scrollIntoView({ behavior: "smooth", block: "center" }); return; }

  const exam = {
    id: editingExamId || null, title: form.title.value.trim(), course: form.course.value,
    start: form.start.value, duration: Number(form.duration.value),
    status, warnAfter: Number(form.warn.value), notes: form.notes.value.trim(),
    questions: JSON.parse(JSON.stringify(questions))
  };

  // New exams are created on the server (US-02). Questions and test cases are
  // saved separately by US-04/US-05. Editing an existing exam still updates the
  // local copy only until US-06 adds an update endpoint.
  let warning = "";
  if (!editingExamId) {
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const payload = {
      title: exam.title,
      duration_minutes: exam.duration,
      language: "python",   // Python only for now
      opens_at: exam.start ? new Date(exam.start).toISOString() : null,
      closes_at: exam.start
        ? new Date(new Date(exam.start).getTime() + exam.duration * 60000).toISOString()
        : null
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
      exam.id = data.id;
      exam.status = data.status === "draft" ? "Draft" : status;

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
    } catch (err) {
      toast("Could not reach the server. The exam was not saved.");
      return;
    } finally {
      if (button) button.disabled = false;
    }
  }

  const at = exams.findIndex((x) => x.id === exam.id);
  if (at >= 0) exams[at] = exam; else exams.unshift(exam);
  persist();
  toast(warning || (exam.status === "Draft" ? "Draft saved" : at >= 0 ? "Exam updated" : "Exam scheduled"));
  resetAll();
  location.hash = "dashboard";
});
function resetAll() {
  form.reset();
  ["titleErr", "timeErr", "qErr"].forEach((id) => ($(id).textContent = ""));
  questions = [];
  editingExamId = null;
  renderRows();
}
$("cancelBtn").addEventListener("click", resetAll);

/* ---------- US-07: class roster upload ---------- */
async function loadRosterClasses() {
  const select = $("rosterClass");
  if (!select) return;
  try {
    const classes = await api("/api/classes");
    if (!classes.length) {
      select.innerHTML = '<option value="">No classes yet</option>';
      return;
    }
    select.innerHTML = classes.map((c) =>
      `<option value="${c.id}">${esc(c.name)} · Section ${esc(c.section)} (${c.student_count} students)</option>`
    ).join("");
  } catch (err) {
    select.innerHTML = '<option value="">Could not load classes</option>';
  }
}

async function uploadRoster() {
  const select = $("rosterClass");
  const input = $("rosterFile");
  const result = $("rosterResult");
  const button = $("rosterUpload");
  result.innerHTML = "";
  if (!select.value) { toast("Choose a class first."); return; }
  if (!input.files || !input.files.length) { toast("Choose a CSV file first."); return; }

  const data = new FormData();
  data.append("file", input.files[0]);
  button.disabled = true;
  try {
    const response = await fetch(`/api/classes/${select.value}/roster`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Accept": "application/json", "X-CSRFToken": csrfToken() },
      body: data
    });
    const body = await response.json().catch(() => ({}));
    if (response.status === 401) { location.href = "/login?next=/teacher/dashboard"; return; }
    if (!response.ok) throw new Error(body.message || "The roster could not be uploaded.");

    const errors = (body.errors || []).map((e) =>
      `<li>Row ${e.row}: ${esc(e.reason)}${e.name ? ` — ${esc(e.name)}` : ""}${e.email ? ` &lt;${esc(e.email)}&gt;` : ""}</li>`
    ).join("");
    result.innerHTML = `
      <div class="roster-summary">
        <span class="badge ok">Added ${body.added}</span>
        <span class="badge ok">Linked ${body.linked}</span>
        <span class="badge warn">Skipped ${body.skipped}</span>
      </div>
      ${errors ? `<p class="muted">Skipped rows</p><ul class="roster-errors">${errors}</ul>` : ""}`;
    input.value = "";
    toast(`Roster imported: ${body.added} added, ${body.linked} linked, ${body.skipped} skipped.`);
    loadRosterClasses();
  } catch (err) {
    result.innerHTML = `<p class="error">${esc(err.message)}</p>`;
  } finally {
    button.disabled = false;
  }
}

if ($("rosterUpload")) $("rosterUpload").addEventListener("click", uploadRoster);
if ($("rosterClass")) loadRosterClasses();

route();
