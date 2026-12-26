const $ = (id) => document.getElementById(id);
const form = $("examForm");
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function toast(msg) { const t = $("toast"); t.textContent = msg; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2500); }
const icon = (name, cls) => `<svg class="${cls || "icon"}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const pad2 = (n) => String(n).padStart(2, "0");
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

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
  $("classList").innerHTML = `<p class="muted small">Loading your classes…</p>`;
  try {
    teacherClasses = await api("/api/classes");
  } catch (err) {
    teacherClasses = null;
    $("classList").innerHTML = `<p class="error-text">${esc(err.message || "Could not load your classes.")}</p>`;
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
        return `<label class="check class-option"><input type="checkbox" name="class_ids" value="${Number(c.id)}" ${selectedClassIds.has(c.id) ? "checked" : ""}>
          ${esc(c.name)} ${esc(c.section)} <span class="muted small">${n} ${n === 1 ? "student" : "students"}</span></label>`;
      }).join("")
    : `<p class="muted small">You have no classes yet. Ask an admin to create one.</p>`;
  if (typeof examLocked === "function" && examLocked())
    $("classList").querySelectorAll("input").forEach((box) => { box.disabled = true; });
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
// tiny Markdown preview: **bold**, `code`, line breaks (everything else is escaped)
const md = (text) => esc(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>").replace(/`(.+?)`/g, "<code>$1</code>").replace(/\n/g, "<br>") || '<span class="muted">Nothing to preview yet.</span>';

/* ================= PAGE 1: exam + question list ================= */
function testsCell(q) {
  const t = goodTests(q), vis = t.filter((x) => !x.hidden).length, hid = t.length - vis;
  if (!t.length) return `<span class="tag tag-warn">No test cases yet</span>`;
  if (!hid) return `<span class="tag tag-warn">No hidden test</span>`;
  const cells = t.map((x) => `<i class="${x.hidden ? "h" : "p"}"></i>`).join("");
  const label = `${vis} sample, ${hid} hidden`;
  return `<span class="strip-row"><span class="strip" role="img" aria-label="${label}">${cells}</span><span class="small">${label}</span></span>`;
}
function renderRows() {
  $("qRows").innerHTML = questions.length ? `<div class="table-wrap"><table class="stack-table">
    <thead><tr><th>Question</th><th class="num">Points</th><th>Tests</th><th><span class="sr-only">Actions</span></th></tr></thead>
    <tbody>${questions.map((q, i) => `
    <tr class="qrow" data-id="${q.id}">
      <td class="first"><span class="title">${esc(q.title)}</span><span class="sub">Question ${i + 1}${q.topic ? ", " + esc(q.topic) : ""}</span></td>
      <td class="num" data-label="Points">${Number(q.points) || 0}</td>
      <td data-label="Tests">${testsCell(q)}</td>
      <td class="cell-actions">${examLocked()
        ? `<button type="button" class="btn btn-sm btn-ghost" data-act="edit">Edit text</button>`
        : `<button type="button" class="btn btn-sm btn-ghost btn-icon q-up" data-act="up" ${i === 0 ? "disabled" : ""} aria-label="Move ${esc(q.title)} up">${icon("chev-d")}</button>
        <button type="button" class="btn btn-sm btn-ghost btn-icon" data-act="down" ${i === questions.length - 1 ? "disabled" : ""} aria-label="Move ${esc(q.title)} down">${icon("chev-d")}</button>
        <button type="button" class="btn btn-sm btn-ghost" data-act="edit">Edit</button>
        <button type="button" class="btn btn-sm btn-ghost btn-icon" data-act="del" aria-label="Remove ${esc(q.title)}">${icon("trash")}</button>`}
      </td>
    </tr>`).join("")}</tbody></table></div>`
    : `<div class="empty"><span class="empty-icon">${icon("code")}</span><p class="empty-title">No questions yet</p><p>Add a question with sample and hidden tests. Students only ever see the samples.</p><button type="button" class="btn btn-primary" data-act="add">Add question</button></div>`;
  renderSummary();
}
// "Tue 22 Dec, 09:00" in the teacher's own time zone, as everywhere else in CodeExam.
const fmt = (d) => `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}, ${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
function renderSummary() {
  const dur = Number(form.duration.value) || 0;
  const picked = pickedClasses();
  $("sClasses").textContent = picked.length
    ? picked.map((c) => `${c.name} ${c.section}`).join(", ")
    : "None yet";
  $("sStudents").textContent = picked.reduce((s, c) => s + (Number(c.student_count) || 0), 0);
  $("sDur").textContent = dur;
  $("sCount").textContent = questions.length;
  $("sPoints").textContent = questions.reduce((s, q) => s + (Number(q.points) || 0), 0);
  const start = form.start.value ? new Date(form.start.value) : null;
  const closes = form.closes.value ? new Date(form.closes.value) : null;
  $("sStart").textContent = start ? fmt(start) : "Not set";
  $("sEnd").textContent = closes ? fmt(closes) : "Not set";
  $("sPicked").innerHTML = questions.map((q) => `<li>${esc(q.title)} (${q.points})</li>`).join("");
  // What publishing needs, ticked off as the form fills in. The server's publish-check decides.
  const checks = [
    ["A class is assigned", selectedClassIds.size > 0],
    ["A question has a hidden test", questions.some((q) => goodTests(q).some((t) => t.hidden))]
  ];
  // The window only shows up here when something is wrong with it.
  if (!form.start.value || !form.closes.value) checks.push(["Opens and Closes are set", false]);
  else if (closeTimeProblem()) checks.push(["Closes is after Opens", false]);
  $("sChecklist").innerHTML = checks.map(([text, ok]) =>
    `<li>${icon(ok ? "check" : "x", "icon " + (ok ? "ok" : "no"))}<span>${text}</span></li>`).join("");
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
  $("qPageTitle").textContent = q ? "Edit question" : "Add question";
  $("backLabel").textContent = form.title.value.trim() || "Back to exam";
  renderEditor();
  location.hash = "question";
}
$("addQ").addEventListener("click", () => openEditor(null));
$("qRows").addEventListener("click", async (e) => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "add") return openEditor(null);
  const row = b.closest(".qrow");
  if (!row) return;
  const i = questions.findIndex((q) => q.id === Number(row.dataset.id));
  if (b.dataset.act === "edit") return openEditor(questions[i]);
  if (b.dataset.act === "del" && await confirmAction({ title: "Delete this question?", body: "Its test cases are deleted with it.", confirm: "Delete question", danger: true })) {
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
function testRow(t, i, locked) {
  const n = i + 1;
  const ro = locked ? " readonly" : "";
  return `<tr class="test" data-t="${i}">
    <td class="num">${n}</td>
    <td><textarea class="mono" rows="1" data-tf="input" placeholder="2 3" aria-label="Input for test ${n}"${ro}>${esc(t.input)}</textarea></td>
    <td><textarea class="mono" rows="1" data-tf="output" placeholder="5" aria-label="Expected output for test ${n}"${ro}>${esc(t.output)}</textarea></td>
    <td><input type="checkbox" data-tf="hidden" ${t.hidden ? "checked" : ""} aria-label="Test ${n} hidden"${locked ? " disabled" : ""}></td>
    <td>${locked ? "" : `<button type="button" class="btn btn-ghost btn-sm btn-icon" data-act="delTest" aria-label="Remove test ${n}">${icon("trash")}</button>`}</td>
  </tr>`;
}
function renderEditor() {
  const q = draft;
  const testsLocked = examLocked() && Boolean(editingId);
  $("qForm").innerHTML = `
    <div class="alert alert-err editor-error" id="editorErr" role="alert"></div>
    <div class="form-grid">
      <div class="field full"><label for="qTitle">Title</label><input id="qTitle" type="text" data-f="title" value="${esc(q.title)}" maxlength="100" autocomplete="off"></div>
      <div class="field"><label for="qTopic">Topic</label><input id="qTopic" type="text" data-f="topic" value="${esc(q.topic)}" placeholder="e.g. Strings"></div>
      <div class="field"><label for="qDifficulty">Difficulty</label><select id="qDifficulty" data-f="difficulty">
        ${["Easy", "Medium", "Hard"].map((level) => `<option value="${level}" ${q.difficulty === level ? "selected" : ""}>${level}</option>`).join("")}
      </select></div>
      <div class="field"><label for="qPoints">Points</label><input id="qPoints" type="number" data-f="points" min="1" max="100" value="${q.points}"${examLocked() && editingId ? " disabled" : ""}></div>
      <div class="field"><label for="qLang">Language</label><input id="qLang" type="text" value="Python 3" readonly></div>
      <div class="field full"><label for="qStatement">Problem statement</label>
        <textarea id="qStatement" data-f="body" rows="7" placeholder="Describe the task, the input and output format, and any constraints." aria-describedby="qStatementHint">${esc(q.body)}</textarea>
        <span class="hint" id="qStatementHint">You can use **bold** and \`code\`.</span>
        <details class="statement-preview"${q.split ? " open" : ""}><summary>Preview</summary><div class="preview" id="preview">${md(q.body)}</div></details>
      </div>
      <div class="field full"><span class="label section-label" id="qStarterLabel">Starter code</span>
        <div class="starter"><textarea class="code starter-input" data-f="starter" rows="8" spellcheck="false" aria-labelledby="qStarterLabel" aria-describedby="qStarterHint">${esc(q.starter)}</textarea></div>
        <span class="hint" id="qStarterHint">Students see this code in their editor when they open the question.</span>
      </div>
    </div>
    <fieldset class="stack-s test-fieldset">
      <legend class="label section-label">Test cases</legend>
      <div class="table-wrap"><table class="author-tests"><thead><tr><th>#</th><th>Input</th><th>Expected output</th><th>Hidden</th><th><span class="sr-only">Remove</span></th></tr></thead>
        <tbody>${q.tests.map((t, i) => testRow(t, i, testsLocked)).join("")}</tbody></table></div>
      <p class="muted small">${testsLocked
        ? "Students have started this exam, so points and test cases are fixed. You can still correct the title, statement and starter code."
        : "Trailing spaces and blank lines at the end are ignored when outputs are compared."}</p>
      ${testsLocked ? "" : `<div><button type="button" class="btn btn-sm" data-act="addTest">${icon("plus")}Add test case</button></div>`}
    </fieldset>
    <div class="form-actions">
      <button type="submit" class="btn btn-primary">${editingId ? "Save changes" : "Save question"}</button>
      <button type="button" class="btn btn-ghost" data-act="cancel">Cancel</button>
    </div>`;
}
$("qForm").addEventListener("input", (e) => {
  const f = e.target.dataset.f, tf = e.target.dataset.tf;
  if (tf) {
    const t = draft.tests[Number(e.target.closest(".test").dataset.t)];
    if (tf === "hidden") t.hidden = e.target.checked; else t[tf] = e.target.value;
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
  if (e.key === "Tab" && !e.shiftKey && e.target.dataset.f === "starter") {
    e.preventDefault();
    e.target.setRangeText("    ", e.target.selectionStart, e.target.selectionEnd, "end");
    e.target.dispatchEvent(new Event("input", { bubbles: true }));
  }
});
$("qForm").addEventListener("toggle", (e) => {
  if (draft && e.target.classList && e.target.classList.contains("statement-preview")) draft.split = e.target.open;
}, true);
$("qForm").addEventListener("click", (e) => {
  const b = e.target.closest("[data-act]"); if (!b) return;
  const act = b.dataset.act;
  if (act === "cancel") return leaveEditor();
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
$("backBtn").addEventListener("click", async () => {
  if (!draft || await confirmAction({ title: "Leave without saving?", body: "What you typed for this question will be lost.", confirm: "Leave", danger: true })) leaveEditor();
});
function leaveEditor() { draft = null; editingId = null; location.hash = "create"; }

/* ================= exams (loaded from the server) ================= */
let exams = [];          // the list currently shown in the table (filtered)
let allExams = [];       // every non-archived exam, for the stat cards
let examFilter = "";     // "" = All; otherwise draft, published or closed
let showArchived = false; // the table shows archived exams only
let editingExamId = null;
let loadedExam = null;   // the exam as the server returned it while editing
// #55: once students have started, the server refuses class, question and test changes,
// so the editor doesn't offer them
const examLocked = () => Boolean(loadedExam && loadedExam.can_delete === false);
function applyExamLock() {
  const locked = examLocked();
  $("importBtn").hidden = locked;
  $("addQ").hidden = locked;
  $("cancelBtn").hidden = locked;
  const schedule = form.querySelector('[data-status="Scheduled"]');
  const draftBtn = form.querySelector('[data-status="Draft"]');
  if (schedule) schedule.hidden = locked;
  if (draftBtn) draftBtn.textContent = locked ? "Save changes" : "Save draft";
  if (draftBtn) draftBtn.classList.toggle("btn-primary", locked);
  const checklist = $("sChecklist");
  if (checklist && checklist.parentElement) checklist.parentElement.hidden = locked;
  $("classList").querySelectorAll("input").forEach((box) => { box.disabled = locked; });
}
const fromServer = (s) => (s ? new Date(s + "Z") : null);
function toLocalInput(date) {
  if (!date) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function examStatus(e) {
  if (e.status === "draft") return "Draft";
  if (e.status === "archived") return "Archived";
  if (e.status === "closed") return "Closed";
  // published: the browser clock only picks the label, the server owns the window.
  const opens = fromServer(e.opens_at), closes = fromServer(e.closes_at), now = Date.now();
  if (opens && now < opens.getTime()) return "Scheduled";
  if (closes && now >= closes.getTime()) return "Closed";
  return "Live";
}
function classLabel(c) {
  return c.name + (c.section ? " " + c.section : "");
}
const STATUS_TAGS = { Live: "tag tag-ok", Scheduled: "tag tag-info", Draft: "tag", Closed: "tag", Archived: "tag" };
function studentsCell(e, s) {
  const n = e.sessions || { students: 0, started: 0, submitted: 0 };
  if (s === "Draft" || s === "Archived") return `<span class="muted">${s === "Draft" ? "Not published" : "Archived"}</span>`;
  if (s === "Closed") return `<span class="num">${n.submitted} / ${n.students}</span><span class="sub">submitted</span>`;
  return `<span class="num">${n.started} / ${n.students}</span>${s === "Live" ? `<span class="sub">started</span>` : ""}`;
}
function examTable(list) {
  return `<div class="table-wrap"><table class="stack-table exam-table">
    <thead><tr><th>Exam</th><th>Window</th><th>Students</th><th>Status</th><th><span class="sr-only">Actions</span></th></tr></thead>
    <tbody>${list.map((e) => { const s = examStatus(e); const start = fromServer(e.opens_at); const end = fromServer(e.closes_at);
      const classes = (e.classes || []).map(classLabel).join(", ") || "No class";
      const id = Number(e.id);
      const primary = e.status === "archived"
        ? `<button type="button" class="btn btn-sm" data-act="unarchive">Unarchive</button>`
        : s === "Live" ? `<a class="btn btn-sm" href="/teacher/exams/${id}/monitor">Monitor</a>`
        : s === "Closed" ? `<a class="btn btn-sm" href="/teacher/grading?exam_id=${id}">Check answers</a>`
        : `<button type="button" class="btn btn-sm" data-act="edit">${s === "Draft" ? "Continue editing" : "Edit"}</button>`;
      const menu = e.status === "archived" ? "" : `<details class="menu"><summary class="btn btn-sm btn-ghost btn-icon" aria-label="More actions for ${esc(e.title)}">${icon("more")}</summary><div class="menu-list" role="menu">${s !== "Live" ? `<a href="/teacher/exams/${id}/monitor" role="menuitem">Live monitor</a>` : ""}<a href="/teacher/exams/${id}/results" role="menuitem">Results</a>${s === "Live" ? `<a href="/teacher/grading?exam_id=${id}" role="menuitem">Check answers</a>` : ""}<button type="button" role="menuitem" data-act="extensions">Time extensions</button>${s === "Live" || s === "Closed" ? `<button type="button" role="menuitem" data-act="edit">View details</button>` : ""}<hr>${e.status === "published" && !e.has_started
            ? `<button type="button" class="btn small" data-act="unpublish">Unpublish</button>` : ""}<button type="button" role="menuitem" data-act="archive">Archive</button>${e.has_started
            ? "" : `<button type="button" class="btn small danger" data-act="del">Delete</button>`}</div></details>`;
      return `<tr data-id="${id}"${s === "Live" ? ' class="is-live"' : ""}>
      <td class="first"><span class="title">${esc(e.title)}</span><span class="sub">${esc(classes)}, ${e.question_count} question${e.question_count === 1 ? "" : "s"}, ${e.duration_minutes} min</span></td>
      <td data-label="Window">${start ? fmt(start) : "Not set"}${end ? " to " + fmt(end) : ""}</td>
      <td data-label="Students">${studentsCell(e, s)}</td>
      <td data-label="Status"><span class="${STATUS_TAGS[s] || "tag"}">${s}</span></td>
      <td class="cell-actions">${primary} ${menu}</td>
    </tr>`; }).join("")}</tbody></table></div>`;
}
const emptyExams = `<div class="empty"><span class="empty-icon">${icon("exam")}</span><p class="empty-title">You haven't created an exam yet</p><p>Create an exam, add questions with sample and hidden tests, assign a class, then schedule it.</p><button type="button" class="btn btn-primary" data-act="new">Create exam</button></div>`;
const emptyFiltered = `<div class="empty"><span class="empty-icon">${icon("exam")}</span><p class="empty-title">No exams with this status</p><p>Choose another tab to see the rest of your exams.</p></div>`;
const emptyArchived = `<div class="empty"><span class="empty-icon">${icon("exam")}</span><p class="empty-title">No archived exams</p><p>Archived exams are kept here with their results.</p></div>`;

async function loadExams() {
  $("examLoading").hidden = false;
  $("examList").innerHTML = "";
  try {
    // Every non-archived exam is loaded once; the tabs filter it here. Archived exams are separate.
    const [all, archived] = await Promise.all([
      api("/api/exams"),
      showArchived ? api("/api/exams?status=archived") : Promise.resolve(null)
    ]);
    allExams = all;
    exams = showArchived ? archived : (examFilter ? all.filter((e) => examStatus(e) === examFilter) : all);
  } catch (err) {
    $("examLoading").hidden = true;
    $("examList").innerHTML = `<div class="alert alert-err exam-error" role="alert">${icon("alert")}<div>${esc(err.message || "Could not load your exams.")}</div></div>`;
    return;
  }
  $("examLoading").hidden = true;
  renderDashboard();
}
function renderFilterButtons() {
  const counts = { "": allExams.length };
  allExams.forEach((e) => { const s = examStatus(e); counts[s] = (counts[s] || 0) + 1; });
  document.querySelectorAll("#examFilters [data-filter]").forEach((b) => {
    const on = !showArchived && b.dataset.filter === examFilter;
    b.setAttribute("aria-selected", on ? "true" : "false");
    b.tabIndex = on || (showArchived && b.dataset.filter === "") ? 0 : -1;
    b.disabled = showArchived;
    const count = b.querySelector("[data-count]");
    if (count) count.textContent = counts[b.dataset.filter] || 0;
  });
  $("showArchived").checked = showArchived;
}
// "4d 04h", "3h 12m" or "12m" until the given time.
function untilText(date) {
  const minutes = Math.max(0, Math.round((date.getTime() - Date.now()) / 60000));
  const d = Math.floor(minutes / 1440), h = Math.floor((minutes % 1440) / 60), m = minutes % 60;
  if (d) return `${d}d ${pad2(h)}h`;
  return h ? `${h}h ${pad2(m)}m` : `${m}m`;
}
function renderLiveCard(liveExam) {
  const card = $("liveCard");
  if (!liveExam) { card.hidden = true; return; }
  const n = liveExam.sessions || { students: 0, started: 0, submitted: 0 };
  const running = Math.max(0, n.started - n.submitted), waiting = Math.max(0, n.students - n.started);
  const pct = (x) => (n.students ? Math.round((x / n.students) * 100) : 0) + "%";
  const closes = fromServer(liveExam.closes_at);
  const classes = (liveExam.classes || []).map(classLabel).join(", ") || "No class";
  $("liveTitle").textContent = liveExam.title;
  $("liveMeta").textContent = `${classes}, ${n.students} student${n.students === 1 ? "" : "s"}.` + (closes ? ` Closes ${fmt(closes)}.` : "");
  $("liveMeterOk").style.width = pct(n.submitted);
  $("liveMeterRun").style.width = pct(running);
  $("liveMeter").setAttribute("aria-label", `${n.submitted} submitted, ${running} in progress, ${waiting} not started`);
  $("liveDone").textContent = `${n.submitted} submitted, ${running} in progress`;
  $("liveWaiting").textContent = `${waiting} not started`;
  $("liveCloses").textContent = closes ? untilText(closes) : "No close time";
  $("liveMonitor").href = `/teacher/exams/${Number(liveExam.id)}/monitor`;
  card.hidden = false;
}
function renderDashboard() {
  const st = allExams.map(examStatus);
  const live = st.filter((s) => s === "Live").length;
  $("navLiveCount").textContent = live + " live";
  $("navLive").hidden = live === 0;
  // the card features a live exam someone is still sitting or can still start (#66):
  // once every student has submitted there is nothing left to watch
  const liveExams = allExams.filter((e) => examStatus(e) === "Live");
  const stillRunning = (e) => {
    const n = e.sessions;
    return !n || !n.students || n.submitted < n.students;
  };
  const liveExam = liveExams.find(stillRunning) || null;
  renderLiveCard(liveExam);
  const navMonitor = $("navMonitor");
  const monitored = liveExam || liveExams[0];
  if (navMonitor && monitored) {
    navMonitor.href = `/teacher/exams/${Number(monitored.id)}/monitor`;
    navMonitor.title = `Open live monitor for ${monitored.title}`;
  }
  renderFilterButtons();
  $("examList").innerHTML = exams.length
    ? examTable(exams)
    : (showArchived ? emptyArchived : (allExams.length ? emptyFiltered : emptyExams));
}
async function startNewExam() {
  if (onExtensionPage()) { location.href = "/teacher/dashboard#create"; return; }
  const inForm = !$("examView").hidden || !$("questionView").hidden;
  if (inForm && (form.title.value.trim() || questions.length) && !(await confirmAction({ title: "Start a new exam?", body: "What you typed so far will be cleared.", confirm: "Start new exam", danger: true }))) return;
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
  form.warn.value = String(data.tab_warning_after ?? 3);
  form.notes.value = data.instructions || "";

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
  applyExamLock();
  renderRows();

  location.hash = "create";
  route();
}
async function onExamTableClick(ev) {
  const b = ev.target.closest("[data-act]"); if (!b) return;
  if (b.dataset.act === "new") return startNewExam();
  const examRow = b.closest("tr[data-id]");
  if (!examRow) return;
  const examId = Number(examRow.dataset.id);
  if (b.dataset.act === "edit") return openExam(examId);
  if (b.dataset.act === "extensions") return openExtensions(examId);
  if (b.dataset.act === "archive") {
    const archived = exams.find((e) => e.id === examId);
    const live = archived && examStatus(archived) === "Live";
    const ok = await confirmAction(live ? {
      title: "Archive a live exam?",
      body: "This exam is open now. Students who have not started can no longer start it. Students already writing keep their time and are submitted at their deadline.",
      confirm: "Archive live exam", danger: true
    } : {
      title: "Archive this exam?",
      body: "It moves to the archived list with its results. You can unarchive it later.",
      confirm: "Archive"
    });
    if (!ok) return;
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
    if (!(await confirmAction({ title: "Unpublish this exam?", body: "Students will no longer see it, and it goes back to drafts.", confirm: "Unpublish" }))) return;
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
      toast({ published: "Exam restored. It is published again.", closed: "Exam restored as closed.",
              draft: "Exam restored to drafts." }[data.status] || "Exam restored.");
      loadExams();
    } catch (err) {
      toast(err.message || "Could not unarchive the exam.");
      b.disabled = false;
    }
    return;
  }
  if (b.dataset.act !== "del") return;
  if (!(await confirmAction({ title: "Delete this exam?", body: "The exam and all its questions are deleted. This can't be undone.", confirm: "Delete exam", danger: true }))) return;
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
  exams = examFilter ? allExams.filter((x) => examStatus(x) === examFilter) : allExams;
  renderDashboard();
});
// Arrow keys move between the status tabs, as in every tab list.
$("examFilters").addEventListener("keydown", (e) => {
  if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
  const tabs = [...document.querySelectorAll("#examFilters [data-filter]")];
  const at = tabs.indexOf(document.activeElement);
  if (at < 0) return;
  const next = tabs[(at + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
  next.focus(); next.click(); e.preventDefault();
});
// One open "more" menu at a time; a click elsewhere closes it.
document.addEventListener("click", (e) => {
  document.querySelectorAll("#examList details.menu[open]").forEach((menu) => {
    if (!menu.contains(e.target) || e.target.closest("[data-act], a")) menu.open = false;
  });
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
$("toDash").addEventListener("click", async () => {
  if ((form.title.value.trim() || questions.length) && !(await confirmAction({ title: "Leave without saving?", body: "What you typed for this exam will be lost.", confirm: "Leave", danger: true }))) return;
  location.hash = "dashboard";
});

/* ================= time extensions (US-09) ================= */
let extExamId = null;
// The same words, colours and icons as the live monitor.
function extStatus(row) {
  if (row.can_extend) return { label: "In progress", cls: "active", icon: "clock" };
  if (row.status === "not_started") return { label: "Not started", cls: "", icon: "" };
  if (row.status === "submitted") return { label: "Submitted", cls: "submitted", icon: "check" };
  return { label: "Time is up", cls: "ended", icon: "alert" };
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
  $("extError").textContent = "";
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
    (exam.closes_at ? `, closes ${fmt(fromServer(exam.closes_at))}` : "");
  renderExtensions(data.students || []);
}
function clockText(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  return h ? `${h}:${pad2(m)}:${pad2(r)}` : `${pad2(m)}:${pad2(r)}`;
}
const EXT_TAGS = { active: "tag tag-info", submitted: "tag tag-ok", ended: "tag tag-warn", "": "tag" };
function renderExtensions(students) {
  if (!students.length) {
    $("extList").innerHTML = `<div class="empty"><span class="empty-icon">${icon("clock")}</span><p class="empty-title">No students in this exam's classes yet</p><p>Assign a class to the exam to set extra time for its students.</p></div>`;
    return;
  }
  $("extList").innerHTML = `<div class="table-wrap"><table class="stack-table ext-table">
    <thead><tr><th>Student</th><th>Status</th><th>Deadline</th><th class="num">Time left</th><th>Extra time</th><th><span class="sr-only">Apply</span></th></tr></thead>
    <tbody>${students.map((row) => {
    const st = extStatus(row);
    const sid = Number(row.session_id);
    const deadline = row.deadline_at ? fmt(fromServer(row.deadline_at)) : "–";
    const summary = extSummary(row);
    const formId = `extForm${sid}`;
    // Not started yet: the time is set now and applies when the student presses Start.
    const planning = !row.can_extend && row.can_plan;
    const editable = row.can_extend || planning;
    const fieldsId = `extFields${Number(row.student_id)}`;
    const fields = editable
      ? `<span class="ext-fields" id="${fieldsId}"><label class="ext-field">Time multiplier <input type="number" name="time_multiplier" form="${formId}" min="1" max="10" step="0.05" value="${Number(row.time_multiplier)}" required></label>
          <label class="ext-field">Total extra minutes <input type="number" name="extra_minutes" form="${formId}" min="0" max="1440" step="1" value="${Number(row.extra_minutes)}" required></label></span>
          <span class="ext-now">${summary === "No extension yet" ? "No extra time" : "Now: " + esc(summary)}${planning && summary !== "No extension yet" ? ", from the start" : ""}</span>`
      : `<span class="muted small ext-note">${summary !== "No extension yet" ? "Had " + esc(summary) + ". " : ""}This session has ended; extra time can no longer be given.</span>`;
    const action = editable
      ? `<form class="ext-form" id="${formId}" data-session-id="${row.can_extend ? sid : ""}" data-student-id="${Number(row.student_id)}" data-student-name="${esc(row.name)}">
          <button type="submit" class="btn btn-sm" aria-describedby="${fieldsId}">${planning ? "Set before start" : "Save extra time"}</button>
          <span class="error-text ext-row-error" role="alert"></span>
        </form>`
      : "";
    return `<tr data-student-id="${Number(row.student_id)}">
      <td class="first"><span class="title">${esc(row.name)}</span><span class="sub">${esc(row.email)}</span></td>
      <td data-label="Status"><span class="${EXT_TAGS[st.cls] || "tag"}">${st.icon ? icon(st.icon) : ""}${st.label}</span></td>
      <td data-label="Deadline" class="nowrap">${deadline}</td>
      <td class="num" data-label="Time left">${row.can_extend ? clockText(row.seconds_left) : "–"}</td>
      <td data-label="Extra time">${fields}</td>
      <td class="cell-actions">${action}</td>
    </tr>`;
  }).join("")}</tbody></table></div>`;
}
$("extList").addEventListener("submit", async (e) => {
  const formEl = e.target.closest(".ext-form");
  if (!formEl) return;
  e.preventDefault();
  const errorEl = formEl.querySelector(".ext-row-error");
  errorEl.textContent = "";
  const button = formEl.querySelector('button[type="submit"]');
  if (button) button.disabled = true;
  const body = JSON.stringify({
    time_multiplier: Number(formEl.elements.time_multiplier.value),
    extra_minutes: Number(formEl.elements.extra_minutes.value)
  });
  try {
    if (formEl.dataset.sessionId) {
      await api(`/api/sessions/${formEl.dataset.sessionId}/extension`, { method: "POST", body });
      toast(`Extra time saved for ${formEl.dataset.studentName || "the student"}. Their deadline is updated.`);
    } else {
      await api(`/api/exams/${extExamId}/students/${formEl.dataset.studentId}/extra-time`, { method: "POST", body });
      toast(`Extra time set for ${formEl.dataset.studentName || "the student"}. It applies when they start.`);
    }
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
const VIEWS = { dashboard: "dashView", create: "examView", question: "questionView" };
function route() {
  if (onExtensionPage()) return;
  let view = location.hash.slice(1) || "dashboard";
  if (view === "question" && !draft) { location.replace("#create"); return; }
  if (!VIEWS[view]) view = "dashboard";
  ["dashView", "examView", "questionView", "extensionsView"].forEach((id) => ($(id).hidden = id !== VIEWS[view]));
  const onDashboard = view === "dashboard";
  $("navDashboard").classList.toggle("is-active", onDashboard);
  if (onDashboard) $("navDashboard").setAttribute("aria-current", "page");
  else $("navDashboard").removeAttribute("aria-current");
  const sideCreate = $("sideCreate");
  if (sideCreate) sideCreate.classList.toggle("is-active", view === "create" || view === "question");
  if (view === "dashboard") loadExams();
  if (view === "question" && $("backLabel")) $("backLabel").textContent = form.title.value.trim() || "Back to exam";
  if (view === "create") {
    renderRows();
    loadClasses();   // fresh list each time the form opens; the ticks are kept in selectedClassIds
    $("examPageTitle").textContent = editingExamId ? "Edit exam" : "Create exam";
  }
  window.scrollTo(0, 0);
}
if (onExtensionPage()) {
  initExtensionPage();
} else {
  window.addEventListener("hashchange", route);
  route();
  // #25: the Question Bank's "Open exam" link is /teacher/dashboard?edit=<exam id>
  const editRequest = Number(new URLSearchParams(location.search).get("edit")) || null;
  if (editRequest) {
    history.replaceState(null, "", location.pathname + location.hash);
    loadExams().then(() => openExam(editRequest));
  }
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
    if (exam.notes !== (loadedExam.instructions || "")) payload.instructions = exam.notes;
    if (exam.warnAfter !== Number(loadedExam.tab_warning_after ?? 3))
      payload.tab_warning_after = exam.warnAfter;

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
    if (!Object.keys(payload).length && !saveClassList && !wantsPublish) {
      toast(examLocked() ? "No changes to save. Change the title, notes or warning first."
        : "No changes to save yet.");
      return;
    }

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
      closes_at: form.closes.value ? new Date(form.closes.value).toISOString() : null,
      instructions: exam.notes,
      tab_warning_after: exam.warnAfter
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
    $("examPageTitle").textContent = "Edit exam";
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
  applyExamLock();
  renderClassList();
  renderRows();
}
$("cancelBtn").addEventListener("click", resetAll);
