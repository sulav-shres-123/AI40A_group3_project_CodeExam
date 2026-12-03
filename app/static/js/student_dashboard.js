/* ------------------------------------------------------------------
   DB / API INTEGRATION
   1. Set API_URL to your endpoint (or replace fetchOverview() with your own call).
   2. The endpoint should return JSON in this shape:

   {
     "student":  { "name": "..." },            // optional
     "term":     "...",                        // optional
     "courses":  [ { "code": "...", "credits": 0 } ],
     "upcomingExams": [ { "code": "...", "label": "..." } ],   // label e.g. "today", "Thu"
     "practice": { "solved": 0, "total": 0 }
   }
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
  examWorkspaceBtn.addEventListener("click", () => {
    window.location.href = "/student/exam-workspace";
  });
}

function renderOverview(d) {
  const courses = d.courses || [];
  const exams = d.upcomingExams || [];
  const p = d.practice || { solved: 0, total: 0 };

  $("subtitle").textContent = [d.term, d.student && d.student.name].filter(Boolean).join(" · ");

  $("courseCount").textContent = courses.length;
  $("courseList").textContent = courses.length ? courses.map((c) => c.code).join(", ") : "No courses yet";
  const credits = courses.reduce((s, c) => s + (Number(c.credits) || 0), 0);
  $("credits").textContent = courses.length ? credits + " credits" : "";

  $("examCount").textContent = exams.length;
  $("examList").textContent = exams.length
    ? exams.map((e) => e.label ? e.code + " (" + e.label + ")" : e.code).join(", ")
    : "No exams this week";

  const pct = p.total > 0 ? Math.round((p.solved / p.total) * 100) : 0;
  $("solved").textContent = p.solved;
  $("total").textContent = p.total;
  $("pct").textContent = p.total > 0 ? pct + "% solved" : "";
  $("barFill").style.width = pct + "%";
  $("barWrap").setAttribute("aria-valuenow", pct);

  $("stats").classList.remove("loading");
}

// No error banner: if the API is not ready, the cards just keep showing "–"
fetchOverview().then(renderOverview).catch((err) => {
  console.warn("Overview not loaded:", err.message);
  $("stats").classList.remove("loading");
});
