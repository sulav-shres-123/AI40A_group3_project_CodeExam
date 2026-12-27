/* ------------------------------------------------------------------
   Student dashboard. Two endpoints, both read-only:
   - /api/student/exams    : published exams assigned to my classes (US-12). Reading it never
                             starts a session, so the timer only starts on the instructions page.
   - /api/student/overview : my classes, homework progress and my latest results
   The open exam (or the attempt in progress) is the dark card; homework and the other exams
   are listed under "Coming up"; the latest exam score and practice attempt under "Recent results".
   ------------------------------------------------------------------ */
const EXAMS_URL = "/api/student/exams";
const OVERVIEW_URL = "/api/student/overview";
const TZ = "Asia/Kathmandu";        // the API sends naive UTC; the college works in Nepal time

const $ = (id) => document.getElementById(id);

function toDate(iso) {
  if (!iso) return null;
  const date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
  return Number.isNaN(date.getTime()) ? null : date;
}

// "Tue 22 Dec, 09:00"; with the year: "Thu 24 Dec 2026, 23:59"
function when(iso, withYear) {
  const date = toDate(iso);
  if (!date) return "";
  const parts = new Intl.DateTimeFormat("en-GB", {
    weekday: "short", day: "numeric", month: "short", year: withYear ? "numeric" : undefined,
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: TZ
  }).formatToParts(date);
  const get = (type) => (parts.find((p) => p.type === type) || {}).value || "";
  const day = get("weekday") + " " + get("day") + " " + get("month") + (withYear ? " " + get("year") : "");
  return day + ", " + get("hour") + ":" + get("minute");
}

// "4d 04h", "3h 12m", "12m"
function countdown(ms) {
  const minutes = Math.max(0, Math.floor(ms / 60000));
  const days = Math.floor(minutes / 1440);
  const hours = Math.floor((minutes % 1440) / 60);
  const mins = minutes % 60;
  const two = (n) => String(n).padStart(2, "0");
  if (days > 0) return days + "d " + two(hours) + "h";
  if (hours > 0) return hours + "h " + two(mins) + "m";
  return mins + "m";
}

// whole days from today to a date, counted in Nepal time
function daysUntil(iso) {
  const date = toDate(iso);
  if (!date) return null;
  const dayOf = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);
  return Math.round((new Date(dayOf(date)) - new Date(dayOf(new Date()))) / 86400000);
}

function points(n) {
  const value = Number(n) || 0;
  return Number.isInteger(value) ? String(value) : String(+value.toFixed(2));
}

function node(tag, cls, text) {
  const element = document.createElement(tag);
  if (cls) element.className = cls;
  if (text !== undefined) element.textContent = text;
  return element;
}

function tag(kind, text) {
  return node("span", "tag" + (kind ? " tag-" + kind : ""), text);
}

function classNames(exam) {
  return (exam.classes || []).map((c) => c.name + " " + c.section).join(", ");
}

function examLink(exam) {
  return exam.state === "in_progress" && exam.session_id
    ? "/student/sessions/" + exam.session_id + "/workspace"
    : "/student/exams/" + exam.id + "/instructions";
}

/* ---------- the dark card ---------- */
function renderFeature(exam) {
  const now = Date.now();
  const opens = toDate(exam.opens_at);
  const closes = toDate(exam.closes_at);
  const resuming = exam.state === "in_progress";

  $("featTitle").textContent = exam.title;
  const meta = $("featMeta");
  meta.replaceChildren(
    tag(resuming ? "info" : "ok", resuming ? "In progress" : "Open now"),
    document.createTextNode(" " + [classNames(exam), exam.question_count + " questions, " +
      points(exam.total_points) + " points"].filter(Boolean).join(", ") +
      (resuming ? ". You have started; the clock keeps running."
        : ". " + exam.duration_minutes + " minutes once you press Start."))
  );

  if (opens && closes && closes > opens) {
    const passed = Math.min(100, Math.max(0, Math.round((now - opens) / (closes - opens) * 100)));
    $("featMeterFill").style.setProperty("--v", passed + "%");
    $("featMeter").setAttribute("aria-label", passed + "% of the exam window has passed");
    $("featMeter").dataset.hours = String(Math.round((closes - opens) / 3600000));
  } else {
    $("featMeter").hidden = true;
  }
  $("featOpened").textContent = opens ? "Opened " + when(exam.opens_at) : "";
  $("featCloses").textContent = closes ? "Closes " + when(exam.closes_at) : "No close time";

  if (resuming && exam.seconds_left != null) {
    $("featFigureLabel").textContent = "Time left";
    $("featFigure").textContent = countdown(exam.seconds_left * 1000);
  } else if (closes) {
    $("featFigure").textContent = countdown(closes - now);
  } else {
    $("featFigureLabel").textContent = "Duration";
    $("featFigure").textContent = exam.duration_minutes + "m";
  }
  $("featAction").textContent = resuming ? "Resume exam" : "Read instructions and start";
  $("featAction").href = examLink(exam);
  $("featureCard").hidden = false;
}

/* ---------- "Coming up" ---------- */
function homeworkRow(hw) {
  const li = node("li");
  const main = node("div", "main-col");
  main.append(node("strong", null, "Homework: " + hw.title));
  const due = hw.due_at ? "Due " + when(hw.due_at, true) + "." : "No due date.";
  main.append(node("span", null, hw.question_count + " question" + (hw.question_count === 1 ? "" : "s") + ". " + due));
  if (hw.question_count > 0) {
    const pct = Math.round(hw.done_count / hw.question_count * 100);
    const meter = node("span", "meter ok");
    meter.style.marginTop = "var(--s2)";
    meter.style.maxWidth = "220px";
    meter.setAttribute("role", "img");
    meter.setAttribute("aria-label", hw.done_count + " of " + hw.question_count + " done");
    const fill = node("span");
    fill.style.setProperty("--v", pct + "%");
    meter.append(fill);
    main.append(meter);
  }
  li.append(main);

  const done = hw.question_count > 0 && hw.done_count >= hw.question_count;
  const days = daysUntil(hw.due_at);
  if (done) li.append(tag("ok", "Done"));
  else if (hw.is_late) li.append(tag("warn", "Past due"));
  else if (days === 0) li.append(tag("warn", "Due today"));
  else if (days === 1) li.append(tag("warn", "Due tomorrow"));
  else if (days !== null) li.append(tag("info", "In " + days + " days"));

  const link = node("a", "btn", done ? "Review" : hw.started ? "Continue" : "Start");
  link.href = "/homework/" + hw.id;
  li.append(link);
  return li;
}

function examRow(exam) {
  const li = node("li");
  const main = node("div", "main-col");
  main.append(node("strong", null, exam.title));
  if (exam.state === "upcoming") {
    main.append(node("span", null, (exam.opens_at ? "Opens " + when(exam.opens_at, true) + ". " : "") +
      exam.duration_minutes + " minutes."));
    li.append(main);
    const days = daysUntil(exam.opens_at);
    li.append(tag("info", days === null ? "Upcoming" : days <= 0 ? "Today" : days === 1 ? "Tomorrow" : "In " + days + " days"));
  } else {
    main.append(node("span", null, (exam.closes_at ? "Closes " + when(exam.closes_at, true) + ". " : "") +
      exam.duration_minutes + " minutes."));
    li.append(main);
    li.append(tag(exam.state === "in_progress" ? "info" : "ok", exam.state === "in_progress" ? "In progress" : "Open now"));
    const link = node("a", "btn", exam.state === "in_progress" ? "Resume" : "Read instructions");
    link.href = examLink(exam);
    li.append(link);
  }
  return li;
}

/* ---------- "Recent results" ---------- */
function strip(passed, total, label) {
  const marks = node("span", "strip");
  marks.setAttribute("role", "img");
  marks.setAttribute("aria-label", label);
  for (let i = 0; i < total; i++) marks.append(node("i", i < passed ? "p" : "f"));
  return marks;
}

function renderRecent(result, attempt) {
  const box = $("recentResult");
  box.replaceChildren();
  if (result) {
    const facts = node("dl", "facts big");
    const item = node("div");
    item.append(node("dt", null, result.exam));
    const dd = node("dd");
    if (result.graded && result.score != null) {
      dd.append(document.createTextNode(points(result.score)));
      dd.append(node("small", null, "/ " + points(result.total)));
    } else {
      dd.textContent = "Grading";
    }
    item.append(dd);
    facts.append(item);
    box.append(facts);
    const note = node("p", "muted small", result.graded
      ? (result.graded_at ? "Graded " + when(result.graded_at, true) : "Graded")
      : "Submitted " + when(result.submitted_at, true) + ". Your score appears once grading finishes.");
    note.style.marginTop = "var(--s1)";
    box.append(note);
  }
  const practice = $("recentPractice");
  practice.replaceChildren();
  if (attempt) {
    const row = node("div", "row");
    row.style.marginTop = result ? "var(--s4)" : "0";
    const total = Math.min(attempt.tests_total || 0, 24);
    if (total > 0) {
      row.append(strip(attempt.tests_passed, total, attempt.title + ": " + attempt.tests_passed +
        " of " + attempt.tests_total + " tests passed"));
    }
    row.append(node("span", null, attempt.title));
    row.append(node("span", "muted small", (attempt.homework ? "homework" : "practice") + ", " +
      (attempt.passed ? "passed" : attempt.tests_passed + " of " + attempt.tests_total)));
    practice.append(row);
  }
  $("recentEmpty").hidden = Boolean(result || attempt);
}

/* ---------- load ---------- */
async function getJson(url) {
  const response = await fetch(url, { headers: { "Accept": "application/json" }, credentials: "include" });
  if (response.status === 401) {
    location.href = "/login?next=/student/dashboard";
    throw new Error("Signed out");
  }
  if (!response.ok) throw new Error("Request failed (" + response.status + ")");
  return response.json();
}

async function load() {
  let exams;
  let overview = {};
  try {
    exams = await getJson(EXAMS_URL);
  } catch (err) {
    $("dashLoading").hidden = true;
    $("examsError").hidden = false;
    console.warn("Exams not loaded:", err.message);
    return;
  }
  try {
    overview = await getJson(OVERVIEW_URL);
  } catch (err) {
    console.warn("Overview not loaded:", err.message);
  }
  $("dashLoading").hidden = true;

  const homework = overview.homework || [];
  const active = exams.filter((e) => ["open", "in_progress", "upcoming"].includes(e.state));
  if (!active.length && !homework.length && !overview.recentResult && !overview.recentPractice) {
    if (overview.courses && !overview.courses.length) {
      // Exams reach a student only through a class, so say what is missing.
      $("examsEmptyText").textContent =
        "You aren't in a class yet, so no exams can be assigned to you. Ask your administrator to add you to your class.";
    }
    $("examsEmpty").hidden = false;
    return;
  }

  // The card: an attempt in progress first, then the open exam that closes soonest.
  const byClose = (a, b) => (toDate(a.closes_at) || Infinity) - (toDate(b.closes_at) || Infinity);
  const featured = active.filter((e) => e.state === "in_progress").sort(byClose)[0] ||
                   active.filter((e) => e.state === "open").sort(byClose)[0];
  if (featured) renderFeature(featured);

  const rows = document.createDocumentFragment();
  homework.forEach((hw) => rows.append(homeworkRow(hw)));
  active.filter((e) => e !== featured)
        .sort((a, b) => (toDate(a.opens_at) || 0) - (toDate(b.opens_at) || 0))
        .forEach((exam) => rows.append(examRow(exam)));
  $("examRows").replaceChildren(rows);
  $("comingEmpty").hidden = $("examRows").children.length > 0;
  $("comingTitle").style.marginTop = featured ? "var(--s8)" : "0";

  renderRecent(overview.recentResult, overview.recentPractice);
  $("dashNormal").hidden = false;
  reloadWhenNextExamOpens(exams);
}

// #59: an upcoming exam gets its Start button at its open time without a manual reload
function reloadWhenNextExamOpens(exams) {
  const now = Date.now();
  const next = exams.filter((e) => e.state === "upcoming")
    .map((e) => toDate(e.opens_at)).filter((d) => d && d > now)
    .sort((a, b) => a - b)[0];
  if (!next) return;
  const wait = next - now + 1500;
  if (wait < 12 * 3600 * 1000) setTimeout(() => location.reload(), wait);
}

load();
