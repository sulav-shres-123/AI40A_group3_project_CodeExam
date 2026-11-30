// ===== 1. Sample data (kept in memory; refresh resets it) =====
const names = ["Aarav Sharma","Anisha Thapa","Bibek Adhikari","Binita Gurung","Bishal Karki","Dipesh Shrestha","Kritika Rai","Laxmi Pandey","Manish Bhandari","Nabin Tamang","Prakash Poudel","Pratiksha Basnet","Rajesh Maharjan","Rojina Limbu","Sabin Khadka","Samikshya Oli","Sandesh Neupane","Sarita Magar","Suman Dahal","Sunita Chaudhary","Suraj Bhattarai","Sushmita Joshi","Tej Rana","Ujjwal Koirala","Utsav Regmi","Yamuna Subedi","Yogesh Ghimire","Nirmala Sherpa","Roshan Acharya","Srijana Bista"];
// first 15 students are in section A, the rest in section B
let roster = names.map((n, i) => ({
  id: String(260100 + i),
  name: n,
  email: n.toLowerCase().replace(" ", ".") + "@softwarica.edu.np",
  section: i < 15 ? "CS200-A" : "CS200-B"
}));
let exams = [
  { id: 1, title: "Data Structures & Algorithms Midterm", course: "CS200-A", start: "Today, 10:00", duration: 120, status: "Live" },
  { id: 2, title: "Database Systems: SQL Lab Test", course: "CS200-B", start: "Today, 14:00", duration: 90, status: "Scheduled" },
  { id: 3, title: "Quiz 4: Object-Oriented Programming", course: "CS200-A", start: "Feb 24, 09:00", duration: 45, status: "Graded" },
  { id: 4, title: "Introduction to Programming: Quiz 1", course: "CS200-B", start: "Jan 20, 11:00", duration: 30, status: "Graded" },
  { id: 5, title: "Web Development Final Practical", course: "CS200-B", start: "Mar 18, 13:00", duration: 180, status: "Draft" }
];
let questions = [
  { id: 1, title: "Reverse a Linked List", body: "Read the numbers and print them in reverse order using a linked list.", level: "Easy", lang: "Python",
    tests: [{ input: "1 2 3 4", output: "4 3 2 1" }] },
  { id: 2, title: "Binary Search", body: "Given a sorted array and a target, print the index of the target or -1.", level: "Easy", lang: "Java",
    tests: [{ input: "1 3 5 7 9\n7", output: "3" }, { input: "2 4 6\n5", output: "-1" }] },
  { id: 3, title: "Balanced Brackets", body: "Use a stack to check if the brackets in a text are balanced.", level: "Medium", lang: "Python",
    tests: [{ input: "{[()]}", output: "Balanced" }, { input: "{[(])}", output: "Not balanced" }] },
  { id: 4, title: "Shortest Path in a Graph", body: "Use BFS to find the fewest steps from node 0 to the last node.", level: "Hard", lang: "C++",
    tests: [{ input: "4 3\n0 1\n1 2\n2 3", output: "3" }] },
  { id: 5, title: "Second Highest Marks", body: "Write a query that returns the second highest marks from the students table.", level: "Medium", lang: "SQL",
    tests: [{ input: "marks: 70, 85, 92, 85", output: "85" }] },
  { id: 6, title: "Palindrome Checker", body: "Check if a word reads the same forwards and backwards.", level: "Easy", lang: "JavaScript",
    tests: [{ input: "madam", output: "true" }, { input: "nepal", output: "false" }] },
  { id: 7, title: "Student Class with Grade", body: "Create a Student class with a method that returns A, B, C or F from the marks.", level: "Medium", lang: "Java", tests: [] }
];
let grading = [
  { id: 1, name: "Aarav Sharma", issue: "Answer is correct, but there is an extra blank line at the end of the output.", flag: false, safe: true },
  { id: 2, name: "Bishal Karki", issue: "Switched tabs 6 times, and the code is 85% similar to another student.", flag: true, safe: false },
  { id: 3, name: "Kritika Rai", issue: "Code ran for 1.05 seconds. The limit is 1 second.", flag: false, safe: true },
  { id: 4, name: "Dipesh Shrestha", issue: "Switched tabs 3 times during question 2.", flag: true, safe: false }
];
let extra = {};          // student id -> extra minutes
let editingQuestion = null;

// ===== 2. Small helpers =====
const $ = (id) => document.getElementById(id);
// escape text so user input cannot inject HTML
function esc(text) {
  const d = document.createElement("div");
  d.textContent = text;
  return d.innerHTML;
}
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 2500);
}

// ===== 3. Navigation (hash based) =====
function showView() {
  const name = location.hash.slice(1) || "dashboard";
  document.querySelectorAll(".view").forEach((v) => (v.hidden = v.id !== name));
  document.querySelectorAll(".sidebar a").forEach((a) => a.classList.toggle("active", a.dataset.view === name));
  $("sidebar").classList.remove("open");
}
window.addEventListener("hashchange", showView);
$("menuBtn").addEventListener("click", () => $("sidebar").classList.toggle("open"));

// ===== 4. Dialogs =====
document.querySelectorAll("[data-open]").forEach((btn) =>
  btn.addEventListener("click", () => {
    if (btn.dataset.open === "questionDialog") openQuestionForm(null);
    if (btn.dataset.open === "examDialog") openExamForm();
    $(btn.dataset.open).showModal();
  })
);
document.querySelectorAll("[data-close]").forEach((btn) =>
  btn.addEventListener("click", () => btn.closest("dialog").close())
);

// ===== 5. Render functions =====
function render() {
  renderExams();
  renderQuestions();
  renderGrading();
  renderRoster();
  renderMonitor();
  $("examCount").textContent = exams.length;
  $("qCount").textContent = questions.length;
  $("gCount").textContent = grading.length;
  $("overrideStat").textContent = grading.length;
  $("totalStudents").textContent = roster.length;
}

function examActions(e) {
  const main = { Live: "Monitor", Scheduled: "Edit", Graded: "Gradebook", Draft: "Resume edit" }[e.status];
  return `<button class="btn small" data-act="main" data-id="${e.id}">${main}</button>
          <button class="btn small danger" data-act="delExam" data-id="${e.id}">Delete</button>`;
}

function renderExams() {
  const text = $("examSearch").value.toLowerCase();
  const status = $("examStatus").value;
  const list = exams.filter((e) =>
    (e.title + e.course).toLowerCase().includes(text) && (!status || e.status === status));
  $("examBody").innerHTML = list.length
    ? list.map((e) => `<tr><td><strong>${esc(e.title)}</strong></td><td>${e.course}</td><td>${esc(e.start)}</td>
        <td>${e.duration} min</td><td><span class="pill ${e.status}">${e.status}</span></td><td>${examActions(e)}</td></tr>`).join("")
    : `<tr><td colspan="6">No exams match. Try a different filter.</td></tr>`;
  $("dashExams").innerHTML = exams.map((e) =>
    `<tr><td>${esc(e.title)}<br><span class="muted">${e.course} · ${esc(e.start)}</span></td><td><span class="pill ${e.status}">${e.status}</span></td></tr>`).join("");
}

function renderQuestions() {
  const text = $("qSearch").value.toLowerCase();
  const list = questions.filter((q) => q.title.toLowerCase().includes(text));
  $("questionList").innerHTML = list.length ? list.map((q) => `
    <article class="card">
      <h2>${esc(q.title)}</h2>
      <p class="muted">${q.level} · ${q.lang}</p>
      <p>${esc(q.body)}</p>
      <div class="tests">${q.tests.length
        ? q.tests.map((t, i) => `Sample ${i + 1}: ${esc(t.input)} → ${esc(t.output)}`).join("<br>")
        : "No visible sample tests yet"}</div>
      <p><button class="btn small" data-act="editQ" data-id="${q.id}">Edit</button>
         <button class="btn small danger" data-act="delQ" data-id="${q.id}">Delete</button></p>
    </article>`).join("") : `<p>No questions found. Click “Author Question” to add one.</p>`;
}

function renderGrading() {
  const html = grading.map((g) => `
    <li class="${g.flag ? "flag" : ""}">
      <div><strong>${esc(g.name)}</strong> ${g.flag ? '<span class="pill high">Check closely</span>' : ""}
        <p class="muted">${esc(g.issue)}</p></div>
      <div><button class="btn small primary" data-act="approve" data-id="${g.id}">Approve</button>
        <button class="btn small" data-act="override" data-id="${g.id}">Override score</button></div>
    </li>`).join("");
  $("gradingList").innerHTML = html || "<li>All done. Nothing left to review.</li>";
  $("dashGrading").innerHTML = html ? grading.map((g) =>
    `<li class="${g.flag ? "flag" : ""}"><span><strong>${esc(g.name)}</strong><br><span class="muted">${esc(g.issue)}</span></span></li>`).join("")
    : "<li>Nothing to review right now.</li>";
}

function renderRoster() {
  $("rosterBody").innerHTML = roster.map((s) =>
    `<tr><td>${esc(s.id)}</td><td>${esc(s.name)}</td><td>${esc(s.email)}</td><td>${esc(s.section)}</td></tr>`).join("");
  $("timeStudent").innerHTML = roster.map((s) => `<option value="${esc(s.id)}">${esc(s.name)}</option>`).join("");
}

function renderMonitor() {
  // only students of section A are writing the live exam
  const tabSwitches = { "Bishal Karki": 6, "Dipesh Shrestha": 3 };
  const progress = [60, 40, 85, 70, 25];
  $("monitorBody").innerHTML = roster.filter((s) => s.section === "CS200-A").map((s, i) => {
    const switches = tabSwitches[s.name] || 0;
    const flagged = switches >= 3;
    return `<tr><td>${esc(s.name)}</td><td><span class="pill ${flagged ? "high" : "ok"}">${flagged ? "Needs a look" : "Writing"}</span></td>
      <td>${progress[i % 5]}%</td><td>${switches}</td><td>${extra[s.id] ? "+" + extra[s.id] + " min" : "—"}</td></tr>`;
  }).join("");
}

// ===== 6. Table / card button clicks (event delegation) =====
document.addEventListener("click", (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const id = Number(btn.dataset.id);
  const act = btn.dataset.act;
  if (act === "delExam" && confirm("Delete this exam?")) { exams = exams.filter((x) => x.id !== id); toast("Exam deleted"); }
  if (act === "main") { const ex = exams.find((x) => x.id === id); if (ex.status === "Live") location.hash = "monitor"; else toast("Opening " + ex.title); }
  if (act === "delQ" && confirm("Delete this question?")) { questions = questions.filter((x) => x.id !== id); toast("Question deleted"); }
  if (act === "editQ") { openQuestionForm(questions.find((x) => x.id === id)); $("questionDialog").showModal(); }
  if (act === "approve") { grading = grading.filter((x) => x.id !== id); toast("Result approved"); }
  if (act === "override") {
    const score = prompt("Enter new score (0-100):");
    if (score !== null && score >= 0 && score <= 100 && score !== "") { grading = grading.filter((x) => x.id !== id); toast("Score set to " + score); }
  }
  render();
});
$("approveSafe").addEventListener("click", () => { grading = grading.filter((g) => !g.safe); toast("Safe items approved"); render(); });
$("examSearch").addEventListener("input", renderExams);
$("examStatus").addEventListener("change", renderExams);
$("qSearch").addEventListener("input", renderQuestions);

// ===== 7. Create exam (US 2) =====
function openExamForm() {
  $("examForm").reset();
  $("examError").textContent = "";
  $("examQuestions").innerHTML = questions.map((q) =>
    `<label class="check"><input type="checkbox" name="q" value="${q.id}"> ${esc(q.title)}</label>`).join("") || "<p class='muted'>Add questions first.</p>";
}
$("examForm").addEventListener("submit", (e) => {
  const status = e.submitter.dataset.status;
  const form = e.target;
  const picked = form.querySelectorAll('input[name="q"]:checked').length;
  if (status === "Scheduled" && picked === 0) {
    e.preventDefault();
    $("examError").textContent = "Pick at least one question to schedule the exam, or save it as a draft.";
    return;
  }
  exams.push({ id: Date.now(), title: form.title.value.trim(), course: form.course.value,
    start: form.start.value.replace("T", " "), duration: Number(form.duration.value), status });
  toast(status === "Draft" ? "Draft saved" : "Exam scheduled");
  render();
});

// ===== 8. Author question + visible sample tests (US 4, US 5) =====
function addSampleRow(input = "", output = "") {
  const row = document.createElement("div");
  row.className = "sample";
  row.innerHTML = `<textarea rows="2" placeholder="Input" aria-label="Sample input"></textarea>
    <textarea rows="2" placeholder="Expected output" aria-label="Expected output"></textarea>
    <button type="button" class="btn small danger" aria-label="Remove sample">✕</button>`;
  row.children[0].value = input;
  row.children[1].value = output;
  row.children[2].addEventListener("click", () => row.remove());
  $("sampleTests").appendChild(row);
}
$("addSample").addEventListener("click", () => addSampleRow());

function openQuestionForm(q) {
  editingQuestion = q;
  const f = $("questionForm");
  f.reset();
  $("qError").textContent = "";
  $("sampleTests").innerHTML = "";
  $("qDialogTitle").textContent = q ? "Edit Question" : "Author Question";
  if (q) {
    f.title.value = q.title; f.body.value = q.body; f.level.value = q.level; f.lang.value = q.lang;
    q.tests.forEach((t) => addSampleRow(t.input, t.output));
  } else {
    addSampleRow();
  }
}
$("questionForm").addEventListener("submit", (e) => {
  const f = e.target;
  const tests = [];
  let incomplete = false;
  document.querySelectorAll("#sampleTests .sample").forEach((row) => {
    const input = row.children[0].value.trim();
    const output = row.children[1].value.trim();
    if (!input && !output) return;           // skip empty rows
    if (!input || !output) incomplete = true; // half-filled row
    tests.push({ input, output });
  });
  if (incomplete) {
    e.preventDefault();
    $("qError").textContent = "Each sample test needs both an input and an expected output.";
    return;
  }
  const data = { title: f.title.value.trim(), body: f.body.value.trim(), level: f.level.value, lang: f.lang.value, tests };
  if (editingQuestion) { Object.assign(editingQuestion, data); toast("Question updated"); }
  else { questions.push({ id: Date.now(), ...data }); toast("Question added"); }
  render();
});

// ===== 9. Time extension =====
$("timeForm").addEventListener("submit", (e) => {
  const id = e.target.student.value;
  extra[id] = (extra[id] || 0) + Number(e.target.mins.value);
  toast("Extension granted: +" + e.target.mins.value + " min");
  render();
});

// ===== 10. Import roster CSV =====
$("rosterForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const file = $("csvFile").files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    const lines = reader.result.split(/\r?\n/).filter((l) => l.trim());
    if (lines[0].toLowerCase().startsWith("id")) lines.shift(); // remove header row
    const added = lines.map((l) => l.split(",").map((c) => c.trim()))
      .filter((c) => c.length >= 4 && c[0])
      .map((c) => ({ id: c[0], name: c[1], email: c[2], section: c[3] }));
    if (!added.length) { $("csvError").textContent = "We could not find any students. Check that the file has: id, name, email, section."; return; }
    // skip students who are already in the list
    const fresh = added.filter((a) => !roster.some((r) => r.id === a.id));
    roster = roster.concat(fresh);
    $("rosterDialog").close();
    $("rosterForm").reset();
    $("csvError").textContent = "";
    toast(fresh.length + " new students added");
    render();
  };
  reader.readAsText(file);
});

// ===== 11. Live countdown =====
let seconds = 38 * 60 + 14;
setInterval(() => {
  if (seconds > 0) seconds--;
  const text = Math.floor(seconds / 60) + "m " + String(seconds % 60).padStart(2, "0") + "s";
  $("timeLeft").textContent = text;
  $("timeLeft2").textContent = text;
}, 1000);

// ===== Start =====
render();
showView();
