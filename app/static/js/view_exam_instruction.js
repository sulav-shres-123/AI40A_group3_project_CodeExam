
const SKEW = 7000, MIN = 60000, HOUR = 3600000;
const Server = (() => {
  const T = Date.now() + SKEW;
  const student = { id: "stu_42", name: "Asha Gurung", classIds: ["c_ai", "c_ml"] };
  const aiQ = [
    { id: 1, type: "mcq", points: 2, text: "Which search strategy is guaranteed to find the shortest path when every step costs the same?", options: ["Depth-first search", "Breadth-first search", "Greedy best-first search", "Hill climbing"] },
    { id: 2, type: "mcq", points: 2, text: "In A* search, the evaluation function f(n) equals which of the following?", options: ["g(n) only", "h(n) only", "g(n) + h(n)", "g(n) - h(n)"] },
    { id: 3, type: "mcq", points: 3, text: "What does a rational agent try to do?", options: ["Copy human behaviour exactly", "Choose the action expected to maximise its performance measure", "Always pick the fastest action", "Ignore knowledge of its environment"] },
    { id: 4, type: "text", points: 5, text: "Explain the difference between informed and uninformed search. Give one example algorithm of each." },
    { id: 5, type: "text", points: 8, text: "An e-commerce site wants an AI assistant that recommends products. Describe how it could work and name one risk to plan for." }
  ];
  const mlQ = [
    { id: 1, type: "mcq", points: 2, text: "Which type of learning trains a model using labelled examples?", options: ["Supervised learning", "Unsupervised learning", "Reinforcement learning", "Clustering"] },
    { id: 2, type: "mcq", points: 3, text: "A model scores 99% on training data but 62% on unseen data. This is most likely...", options: ["Underfitting", "Overfitting", "Perfect generalisation", "Data leakage prevention"] },
    { id: 3, type: "mcq", points: 3, text: "Only 2% of orders are fraudulent. Which metric is most informative for a fraud classifier?", options: ["Accuracy", "F1-score", "Mean squared error", "Number of features"] },
    { id: 4, type: "text", points: 5, text: "Why do we split data into training and test sets? What goes wrong if we skip this step?" },
    { id: 5, type: "text", points: 7, text: "Outline a machine learning approach to predict whether an online order will be returned: features, model and evaluation." }
  ];
  const exams = [
    { id: "ex_ai", title: "Introduction to Artificial Intelligence", classId: "c_ai", cls: "BSc (Hons) Computer Science with AI · Year 1", durationMin: 60, opensAt: T - HOUR, closesAt: T + 5 * HOUR, questions: aiQ },
    { id: "ex_ml", title: "Machine Learning", classId: "c_ml", cls: "BSc (Hons) Computer Science with AI · Year 2", durationMin: 45, opensAt: T - 2 * HOUR, closesAt: T + 12 * MIN, questions: mlQ },
    { id: "ex_other", title: "Ethical Hacking Fundamentals", classId: "c_eh", cls: "BSc Ethical Hacking and Cybersecurity · Year 1", durationMin: 60, opensAt: T - HOUR, closesAt: T + HOUR, questions: aiQ } // not my class: never listed
  ];
  const ext = { "stu_42:ex_ai": 1.25 }; // approved time extension
  const KEY = "codeexam_sessions_v3";
  let mem = {};
  const load = () => { try { return JSON.parse(localStorage.getItem(KEY)) || mem; } catch { return mem; } };
  const save = s => { mem = s; try { localStorage.setItem(KEY, JSON.stringify(s)); } catch {} };
  const now = () => Date.now() + SKEW;
  const key = id => student.id + ":" + id;
  const mine = () => exams.filter(e => student.classIds.includes(e.classId));
  const mult = id => ext[key(id)] || 1;
  const status = (e, s) => s ? (s.submitted || now() >= Date.parse(s.deadline_at) ? "done" : "prog") : now() < e.opensAt ? "soon" : now() >= e.closesAt ? "closed" : "open";
  const wait = v => new Promise(r => setTimeout(() => r(v), 120));
  return {
    student, now,
    // Read-only: listing never creates a session or starts a timer
    list: () => wait(mine().map(e => ({ id: e.id, title: e.title, cls: e.cls, durationMin: e.durationMin, opensAt: e.opensAt, closesAt: e.closesAt, status: status(e, load()[key(e.id)]) }))),
    details: id => { const e = mine().find(x => x.id === id); if (!e) return wait(null);
      return wait({ id, title: e.title, cls: e.cls, durationMin: e.durationMin, mult: mult(id), count: e.questions.length, points: e.questions.reduce((n, q) => n + q.points, 0), status: status(e, load()[key(id)]), session: load()[key(id)] || null }); },
    start: (id, confirmed) => {
      const e = mine().find(x => x.id === id);
      if (!e) return wait({ ok: false, code: 404, error: "This exam is not assigned to you." });
      const all = load();
      if (all[key(id)]) return wait({ ok: false, code: 409, error: "You have already started this exam. A second session is not allowed." });
      if (!confirmed) return wait({ ok: false, code: 400, error: "Please tick the confirmation first." });
      const t = now();
      if (t < e.opensAt) return wait({ ok: false, code: 403, error: "This exam has not opened yet." });
      if (t >= e.closesAt) return wait({ ok: false, code: 403, error: "This exam has closed." });
      // Deadline = earlier of (start + duration x multiplier) and exam close time
      const deadline = Math.min(t + e.durationMin * MIN * mult(id), e.closesAt);
      all[key(id)] = { id: "ses_" + Math.random().toString(36).slice(2, 9), exam_id: id, started_at: new Date(t).toISOString(), deadline_at: new Date(deadline).toISOString(), events: [], answers: {}, submitted: false };
      save(all);
      return wait({ ok: true, code: 201, session: all[key(id)] });
    },
    reset() { save({}); }
  };
})();

/* ---------- UI ---------- */
const app = document.getElementById("app");
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const when = ms => new Date(ms).toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
const LABEL = { open: "Open", prog: "In progress", done: "Finished", closed: "Closed", soon: "Not open yet" };
let ticker = null, cleanup = [];
const leave = () => { clearInterval(ticker); cleanup.forEach(f => f()); cleanup = []; };
const toast = m => { const t = document.createElement("div"); t.className = "toast"; t.textContent = m; document.body.appendChild(t); setTimeout(() => t.remove(), 3000); };
$("reset").onclick = () => { Server.reset(); showList(); };

/* Step 1: exam list */
async function showList() {
  leave();
  app.innerHTML = `<h1>My exams</h1><p class="sub">Your timer starts only when you press Start.</p><div id="list">Loading…</div>`;
  const exams = await Server.list();
  $("list").innerHTML = exams.length ? "" : "No exams are assigned to your classes.";
  exams.forEach(e => {
    const el = document.createElement("article");
    el.className = "card";
    el.innerHTML = `<div><h2>${esc(e.title)}</h2><p>${esc(e.cls)}</p>
      <p class="meta">${e.durationMin} min · Opens ${when(e.opensAt)} · Closes ${when(e.closesAt)}</p></div>
      <div class="side"><span class="badge ${e.status}">${LABEL[e.status]}</span>
      <button class="btn ${e.status === "open" ? "" : "light"}">${e.status === "prog" ? "View details" : e.status === "open" ? "View instructions" : "Details"}</button></div>`;
    el.querySelector("button").onclick = () => showInstructions(e.id);
    $("list").appendChild(el);
  });
}

/* Step 2: instructions + confirmed Start */
async function showInstructions(id) {
  leave();
  const x = await Server.details(id);
  if (!x) return showList();
  const canStart = x.status === "open";
  app.innerHTML = `
    <button class="link" id="back">‹ Back</button>
    <h1>${esc(x.title)}</h1><p class="sub">${esc(x.cls)}</p>
    <div class="stats">
      <div><b>${x.count}</b><span>questions</span></div>
      <div><b>${x.points}</b><span>total points</span></div>
      <div><b>${Math.round(x.durationMin * x.mult)} min</b><span>${x.mult > 1 ? "with your extension" : "time allowed"}</span></div>
    </div>
    <h3>What is logged</h3>
    <ul><li>Tab switches</li><li>Full-screen exits</li><li>Paste attempts</li></ul>
    <p class="note">Your deadline is the earlier of your time allowed and the exam closing time. You can start only once.</p>
    <div id="msg"></div>
    ${canStart ? `<label class="confirm"><input type="checkbox" id="ok"><span>I have read the instructions and understand the timer starts when I press Start.</span></label>
      <button class="btn" id="start" disabled>Start exam</button>`
      : `<div class="msg">${{ prog: "You have already started this exam.", soon: "This exam has not opened yet.", closed: "This exam has closed.", done: "You have finished this exam." }[x.status]}</div>${x.session ? `<p class="note" style="margin:0">Started ${when(Date.parse(x.session.started_at))} · Deadline ${when(Date.parse(x.session.deadline_at))}</p>` : ""}`}`;
  $("back").onclick = showList;
  if (!canStart) return;
  const ok = $("ok"), btn = $("start");
  ok.onchange = () => btn.disabled = !ok.checked;
  btn.onclick = async () => {
    btn.disabled = true;
    const r = await Server.start(id, ok.checked);
    if (!r.ok) {
      $("msg").innerHTML = `<div class="msg">${esc(r.error)}</div>` + (r.code === 409 ? `<button class="btn light" id="res">Back to my exams</button>` : "");
      if (r.code === 409) $("res").onclick = showList; else btn.disabled = !ok.checked;
      return;
    }
    toast("Exam started. Your timer is running."); showList();
  };
}

showList();
