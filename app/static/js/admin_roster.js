/* US-07: admin uploads a class roster from CSV. All data comes from the JSON API. */
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

let classes = [];      
let usersById = new Map(); 

function csrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.content : "";
}

async function api(path, options = {}) {
  const headers = { "Accept": "application/json", "X-CSRFToken": csrfToken(), ...(options.headers || {}) };
  if (typeof options.body === "string") headers["Content-Type"] = "application/json";
  const response = await fetch(path, { credentials: "same-origin", ...options, headers });
  const data = response.status === 204 ? null : await response.json().catch(() => ({}));
  if (response.status === 401) {
    location.href = "/login?next=/admin/roster";
    throw new Error("Please log in again.");
  }
  if (!response.ok) {
    const message = (data && data.fields && data.fields.file)
      || (data && data.message) || "The server could not complete that request.";
    const err = new Error(message);
    err.fields = (data && data.fields) || {};
    throw err;
  }
  return data;
}

function showError(message) {
  const err = $("err");
  err.textContent = message || "";
  err.hidden = !message;
}

function classLabel(id) {
  const cls = classes.find((c) => c.id === id);
  return cls ? `${cls.name} (${cls.section})` : `Class ${id}`;
}

function currentClass() {
  return classes.find((c) => String(c.id) === $("cls").value) || null;
}

/* ---------- rendering ---------- */

function renderStudents(detail) {
  $("clsName").textContent = `${detail.name} (${detail.section})`;
  $("listCount").textContent = detail.students.length;
  $("list").innerHTML = detail.students.length
    ? detail.students.map((s) => `<tr><td class="first"><span class="title">${esc(s.name)}</span></td><td data-label="Email">${esc(s.email)}</td></tr>`).join("")
    : '<tr><td colspan="2" class="muted">No students yet.</td></tr>';
}

const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function formatWhen(date) {
  if (isNaN(date)) return "Unknown";
  const pad = (n) => String(n).padStart(2, "0");
  return `${DAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]} ${date.getFullYear()}, `
    + `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function renderAudit(rows) {
  const uploads = rows.filter((row) => row.action === "class.roster_uploaded");
  $("audit").innerHTML = uploads.length
    ? uploads.map((row) => {
        const details = row.details || {};
        const when = row.created_at ? formatWhen(new Date(`${row.created_at}Z`)) : "Unknown";
        const admin = usersById.get(row.actor_id) || `User ${row.actor_id}`;
        return `<tr><td class="first when">${esc(when)}</td><td data-label="Admin">${esc(admin)}</td><td data-label="Class">${esc(classLabel(row.target_id))}</td>
          <td data-label="Result">${Number(details.added) || 0} added, ${Number(details.linked) || 0} linked, ${Number(details.skipped) || 0} skipped</td></tr>`;
      }).join("")
    : '<tr><td colspan="4" class="muted">No uploads yet.</td></tr>';
}

function renderSummary(result) {
  const cls = currentClass();
  $("sumTitle").textContent = cls ? `${classLabel(cls.id)} roster` : "Upload summary";
  $("nAdd").textContent = `${result.added} added`;
  $("nLink").textContent = `${result.linked} linked`;
  $("nSkip").textContent = `${result.skipped} skipped`;

  $("skipBody").innerHTML = result.errors.map((e) =>
    `<tr><td class="num first">${Number(e.row)}</td><td data-label="Email">${esc(e.email || "(empty)")}</td><td data-label="Why">${esc(e.reason)}</td></tr>`).join("");
  $("skipWrap").hidden = !result.errors.length;

  // Each new student is emailed their sign-in details; the password is still shown once here
  // so the admin can pass it on by hand if that email did not go out.
  $("pwBody").innerHTML = result.new_accounts.map((account) => {
    const mailed = account.email_sent
      ? '<span class="tag tag-ok">Emailed</span>'
      : '<span class="tag tag-warn">Not sent: give them this password</span>';
    return `<tr><td class="first">${esc(account.email)}</td><td data-label="Password" class="temp-pw">${esc(account.temporary_password)}</td><td data-label="Email">${mailed}</td></tr>`;
  }).join("");
  $("pwWrap").hidden = !result.new_accounts.length;

  $("sum").hidden = false;
}

/* ---------- loading ---------- */

async function loadAudit() {
  try {
    renderAudit(await api("/api/admin/audit-log") || []);
  } catch (err) {
    showError(err.message);
  }
}

async function loadStudents() {
  const cls = currentClass();
  if (!cls) return;
  try {
    renderStudents(await api(`/api/classes/${cls.id}`));
  } catch (err) {
    showError(err.message);
  }
}

async function refresh() {
  $("sum").hidden = true;
  showError("");
  await Promise.all([loadStudents(), loadAudit()]);
}

/* ---------- uploading ---------- */

async function uploadRoster(file) {
  const cls = currentClass();
  if (!cls) { showError("Choose a class before uploading."); return; }
  if (!/\.csv$/i.test(file.name || "")) { showError("Only .csv files are accepted."); return; }

  const form = new FormData();
  form.append("file", file);
  $("up").disabled = true;
  try {
    const result = await api(`/api/classes/${cls.id}/roster`, { method: "POST", body: form });
    showError("");
    renderSummary(result);
    await Promise.all([loadStudents(), loadAudit()]);
  } catch (err) {
    $("sum").hidden = true;
    showError(err.message);
  } finally {
    $("up").disabled = false;
    $("file").value = "";
  }
}

/* ---------- page wiring ---------- */

$("cls").addEventListener("change", refresh);
$("rosterForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const cls = currentClass();
  if (!cls) { showError("Choose a class before uploading."); return; }
  const file = $("file").files[0];
  if (!file) { showError("Choose a CSV file to upload."); $("file").focus(); return; }
  uploadRoster(file);
});

$("dl").addEventListener("click", () => {
  const csv = "name,email\nPriya Nair,priya.nair@student.edu\nSam Rai,sam.rai@student.edu\nAnita Gurung,anita.gurung@student.edu\nPriya Nair,priya.nair@student.edu\nBroken Row,not-an-email\n";
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  link.download = "sample-roster.csv";
  link.click();
});

/* ---------- creating a class ---------- */

function showCreateError(message) {
  $("ncErr").textContent = message || "";
  $("ncErr").hidden = !message;
}

function renderTeachers(users) {
  const teachers = users.filter((u) => u.role === "teacher" && u.active);
  $("ncTeacher").innerHTML = teachers.length
    ? teachers.map((t) => `<option value="${t.id}">${esc(t.name)} (${esc(t.email)})</option>`).join("")
    : '<option value="">No active teachers yet</option>';
  $("ncSave").disabled = !teachers.length;
}

$("ncSave").addEventListener("click", async () => {
  const name = $("ncName").value.trim();
  const section = $("ncSection").value.trim();
  const teacherId = Number($("ncTeacher").value);
  if (!name || !section) { showCreateError("Enter a name and a section."); return; }
  if (!teacherId) { showCreateError("Choose a teacher for this class."); return; }

  $("ncSave").disabled = true;
  try {
    const created = await api("/api/classes", {
      method: "POST",
      body: JSON.stringify({ name, section, teacher_id: teacherId }),
    });
    showCreateError("");
    $("ncName").value = "";
    $("ncSection").value = "";
    await loadClasses(created.id);
  } catch (err) {
    const details = Object.values(err.fields || {}).join(" ");
    showCreateError(details || err.message);
  } finally {
    $("ncSave").disabled = false;
  }
});

/* ---------- start-up ---------- */

async function loadClasses(selectId) {
  classes = (await api("/api/classes")) || [];
  $("cls").innerHTML = classes.map((cls) => `<option value="${cls.id}">${esc(classLabel(cls.id))}</option>`).join("");
  if (!classes.length) {
    $("up").disabled = true;
    $("list").innerHTML = '<tr><td colspan="2" class="muted">No classes yet.</td></tr>';
    document.querySelector(".roster-new-class").open = true;
    showError("No classes yet. Create a class first, under \u201cNeed a new class first?\u201d.");
    return;
  }
  if (selectId) $("cls").value = String(selectId);
  $("up").disabled = false;
  await refresh();
}

async function init() {
  try {
    const users = (await api("/api/admin/users")) || [];
    usersById = new Map(users.map((u) => [u.id, u.name]));
    renderTeachers(users);
    await loadClasses();
  } catch (err) {
    showError(err.message);
  }
}

init();
