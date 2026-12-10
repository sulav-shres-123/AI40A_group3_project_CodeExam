/* ------------------------------------------------------------------
   Student dashboard. Two endpoints:
   - /api/student/overview : name, courses and practice progress
   - /api/student/exams    : published exams assigned to my classes (US-12)
   ------------------------------------------------------------------ */
const API_URL = "/api/student/overview";

async function fetchOverview() {
  const res = await fetch(API_URL, { headers: { "Accept": "application/json" }, credentials: "include" });
  if (!res.ok) throw new Error("Request failed (" + res.status + ")");
  return res.json();
}

const $ = (id) => document.getElementById(id);

// Exam workspace navigation button
const examWorkspaceBtn = document.getElementById("exam-workspace-btn");
if (examWorkspaceBtn) {
  const openWorkspace = () => {
    window.location.href = "/student/exam-workspace";
  };
  examWorkspaceBtn.addEventListener("click", openWorkspace);
  examWorkspaceBtn.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    openWorkspace();
  });
}

function renderOverview(d) {
  const courses = d.courses || [];
  const p = d.practice || { solved: 0, total: 0 };

  $("subtitle").textContent = [d.term, d.student && d.student.name].filter(Boolean).join(" · ");

  $("courseCount").textContent = courses.length;
  $("courseList").textContent = courses.length ? courses.map((c) => c.code).join(", ") : "No courses yet";
  const credits = courses.reduce((s, c) => s + (Number(c.credits) || 0), 0);
  $("credits").textContent = courses.length ? credits + " credits" : "";

  const pct = p.total > 0 ? Math.round((p.solved / p.total) * 100) : 0;
  $("solved").textContent = p.solved;
  $("total").textContent = p.total;
  $("pct").textContent = p.total > 0 ? pct + "% solved" : "";
  $("barFill").style.width = pct + "%";
  $("barWrap").setAttribute("aria-valuenow", pct);

  $("stats").classList.remove("loading");
}

/* ------------------------------------------------------------------
   US-12: the student's available exams.
   GET /api/student/exams lists only published exams assigned to the
   student's classes. It never creates a session, so the timer does not
   start until Start is pressed on the instructions page.
   ------------------------------------------------------------------ */
const EXAMS_URL = "/api/student/exams";

const EXAM_STATE_LABELS = {
  upcoming: "Opens later",
  open: "Open",
  in_progress: "In progress",
  closed: "Closed",
  submitted: "Submitted"
};

function examTime(iso) {
  if (!iso) return "";
  // The API sends naive UTC timestamps; show them in Nepal time (NPT, UTC+5:45).
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    timeZone: "Asia/Kathmandu"
  }).format(date);
}

function examWindow(exam) {
  if (!exam.opens_at && !exam.closes_at) return "Open any time";
  if (!exam.opens_at) return "Closes " + examTime(exam.closes_at);
  if (!exam.closes_at) return "Opens " + examTime(exam.opens_at);
  return "Opens " + examTime(exam.opens_at) + " · Closes " + examTime(exam.closes_at);
}

function node(tag, cls, text) {
  const element = document.createElement(tag);
  if (cls) element.className = cls;
  if (text !== undefined) element.textContent = text;
  return element;
}

function renderExamRow(exam) {
  const row = node("article", "exam-row");
  const main = node("div", "exam-main");
  main.append(node("h3", null, exam.title));
  const points = Number(exam.total_points) || 0;
  main.append(node("p", "exam-meta",
    exam.duration_minutes + " min · " + exam.question_count + " questions · " +
    points + " pts"));
  main.append(node("p", "exam-window", examWindow(exam)));

  const side = node("div", "exam-side");
  side.append(node("span", "exam-badge state-" + exam.state,
    EXAM_STATE_LABELS[exam.state] || exam.state));
  const resuming = exam.state === "in_progress" && exam.session_id;
  const link = node("a", "btn btn-secondary", resuming ? "Resume exam" : "View instructions");
  link.href = resuming
    ? "/student/sessions/" + exam.session_id + "/workspace"
    : "/student/exams/" + exam.id + "/instructions";
  side.append(link);

  row.append(main, side);
  return row;
}

function renderExams(exams) {
  $("examsLoading").hidden = true;
  const active = exams.filter((exam) => ["open", "upcoming", "in_progress"].includes(exam.state));
  $("examCount").textContent = active.length;
  $("examList").textContent = active.length
    ? active.map((exam) => exam.title).join(", ")
    : "No exams this week";
  if (!exams.length) {
    $("examsEmpty").hidden = false;
    return;
  }
  const fragment = document.createDocumentFragment();
  exams.forEach((exam) => fragment.append(renderExamRow(exam)));
  $("examRows").replaceChildren(fragment);
}

async function loadExams() {
  try {
    const response = await fetch(EXAMS_URL, {
      headers: { "Accept": "application/json" },
      credentials: "include"
    });
    if (response.status === 401) {
      location.href = "/login?next=/student/dashboard";
      return;
    }
    if (!response.ok) throw new Error("Request failed (" + response.status + ")");
    renderExams(await response.json());
  } catch (err) {
    $("examsLoading").hidden = true;
    $("examsError").hidden = false;
    $("examsError").textContent = "Could not load your exams. Refresh the page to try again.";
    console.warn("Exams not loaded:", err.message);
  }
}

loadExams();

// No error banner: if the API is not ready, the cards just keep showing "–"
fetchOverview().then(renderOverview).catch((err) => {
  console.warn("Overview not loaded:", err.message);
  $("stats").classList.remove("loading");
});
