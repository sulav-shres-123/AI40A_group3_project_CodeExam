/* US-29: admin manages classes, teachers and class membership (add, remove, move students).
   All data comes from the JSON API. */
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

let classes = [];
let users = [];
let selectedClassId = null;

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
    location.href = "/login?next=/admin/classes";
    throw new Error("Please log in again.");
  }
  if (!response.ok) {
    const message = (data && data.fields && Object.values(data.fields).join(" "))
      || (data && data.message) || "The server could not complete that request.";
    const err = new Error(message);
    err.fields = (data && data.fields) || {};
    throw err;
  }
  return data;
}

function showError(id, message) {
  const box = $(id);
  box.textContent = "";
  if (message && !box.classList.contains("alert")) {
    const alert = document.createElement("div");
    alert.className = "alert alert-err";
    alert.textContent = message;
    box.appendChild(alert);
  } else {
    box.textContent = message || "";
  }
  box.hidden = !message;
}

function showMessage(message) {
  $("clsMsg").textContent = message || "";
  $("clsMsg").hidden = !message;
}

// Keep the sidebar's "Classes" count right after creating or deleting a class.
function syncNavCount() {
  const count = document.querySelector('.sidebar a.nav-link[href="/admin/classes"] .count');
  if (count) count.textContent = classes.length;
}

function findClass(id) {
  return classes.find((c) => c.id === id) || null;
}

function students() {
  return users.filter((u) => u.role === "student");
}

/* ---------- rendering ---------- */

function renderClasses() {
  $("classesCount").textContent = classes.length;
  $("classRows").innerHTML = classes.length
    ? classes.map((c) => `<tr${c.id === selectedClassId ? ' class="is-selected"' : ""}>
        <td class="first"><span class="title">${esc(c.name)} ${esc(c.section)}</span></td>
        <td data-label="Teacher">${esc(c.teacher_name || "")}</td>
        <td class="num" data-label="Students">${Number(c.student_count) || 0}</td>
        <td class="cell-actions">
          <button class="btn btn-sm" type="button" data-action="students" data-id="${Number(c.id)}"${c.id === selectedClassId ? ' aria-current="true"' : ""}>Students</button>
          ${c.has_exams
            ? `<button class="btn btn-sm btn-ghost" type="button" disabled title="This class has exams assigned, so it can't be deleted." aria-label="Delete ${esc(c.name)} ${esc(c.section)}: not possible, it has exams assigned">Delete</button>`
            : `<button class="btn btn-sm btn-ghost btn-danger" type="button" data-action="delete" data-id="${Number(c.id)}" aria-label="Delete ${esc(c.name)} ${esc(c.section)}">Delete</button>`}
        </td>
      </tr>`).join("")
    : '<tr><td colspan="4" class="muted">No classes yet.</td></tr>';
}

function renderTeachers() {
  const teachers = users.filter((u) => u.role === "teacher" && u.active);
  $("ncTeacher").innerHTML = teachers.length
    ? teachers.map((t) => `<option value="${t.id}">${esc(t.name)} (${esc(t.email)})</option>`).join("")
    : '<option value="">No active teachers yet</option>';
  $("ncSave").disabled = !teachers.length;
}

function renderStudents(detail) {
  selectedClassId = detail.id;
  $("classDetail").hidden = false;
  renderClasses();
  $("detailTitle").textContent = `Students in ${detail.name} ${detail.section}, ${detail.students.length}`;

  const inClass = new Set(detail.students.map((s) => s.id));
  const available = students().filter((s) => !inClass.has(s.id) && s.active);
  $("addStudent").innerHTML = available.length
    ? available.map((s) => `<option value="${s.id}">${esc(s.name)} (${esc(s.email)})</option>`).join("")
    : '<option value="">No students to add</option>';
  $("addStudentBtn").disabled = !available.length;

  $("studentRows").innerHTML = detail.students.length
    ? detail.students.map((s) => {
        const others = classes.filter((c) => c.id !== detail.id)
          .map((c) => `<option value="${c.id}">${esc(c.name)} ${esc(c.section)}</option>`).join("");
        return `<tr>
          <td class="first"><span class="title">${esc(s.name)}</span>${s.active === false ? ' <span class="tag tag-err">Inactive</span>' : ""}</td>
          <td data-label="Email">${esc(s.email)}</td>
          <td data-label="Move to">${others ? `<select class="move-select" data-move-select="${Number(s.id)}" aria-label="Move ${esc(s.name)} to"><option value="">Choose a class</option>${others}</select>` : '<span class="muted">No other class</span>'}</td>
          <td class="cell-actions">
            ${others ? `<button class="btn btn-sm" type="button" data-action="move" data-id="${Number(s.id)}" aria-label="Move ${esc(s.name)}">Move</button>` : ""}
            <button class="btn btn-sm btn-danger" type="button" data-action="remove" data-id="${Number(s.id)}" aria-label="Remove ${esc(s.name)} from this class">Remove</button>
          </td>
        </tr>`;
      }).join("")
    : '<tr><td colspan="4" class="muted">No students in this class yet.</td></tr>';
}

/* ---------- loading ---------- */

async function refreshDetail() {
  if (!selectedClassId) return;
  if (!findClass(selectedClassId)) {
    selectedClassId = null;
    $("classDetail").hidden = true;
    return;
  }
  renderStudents(await api(`/api/classes/${selectedClassId}`));
}

async function reload() {
  classes = (await api("/api/classes")) || [];
  renderClasses();
  syncNavCount();
  await refreshDetail();
}

/* ---------- actions on the class list ---------- */

$("classRows").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const schoolClass = findClass(Number(button.dataset.id));
  if (!schoolClass) return;
  showError("clsErr", "");
  showError("detailErr", "");
  showMessage("");

  if (button.dataset.action === "students") {
    selectedClassId = schoolClass.id;
    button.disabled = true;
    try {
      await refreshDetail();
      $("classDetail").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      showError("detailErr", err.message);
    } finally {
      button.disabled = false;
    }
    return;
  }

  if (button.dataset.action === "delete") {
    if (!(await confirmAction({ title: `Delete ${schoolClass.name} ${schoolClass.section}?`, body: "Students keep their accounts but are removed from this class.", confirm: "Delete class", danger: true }))) return;
    button.disabled = true;
    try {
      await api(`/api/classes/${schoolClass.id}`, { method: "DELETE" });
      showMessage(`Deleted ${schoolClass.name} ${schoolClass.section}.`);
      await reload();
    } catch (err) {
      showError("clsErr", err.message);
      button.disabled = false;
    }
  }
});

/* ---------- actions on the students panel ---------- */

$("studentRows").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button || !selectedClassId) return;
  const studentId = Number(button.dataset.id);
  showError("detailErr", "");
  showMessage("");

  if (button.dataset.action === "remove") {
    if (!(await confirmAction({ title: "Remove this student from the class?", body: "Their account stays in CodeExam.", confirm: "Remove", danger: true }))) return;
    button.disabled = true;
    try {
      await api(`/api/classes/${selectedClassId}/students/${studentId}`, { method: "DELETE" });
      await reload();
    } catch (err) {
      showError("detailErr", err.message);
      button.disabled = false;
    }
    return;
  }

  if (button.dataset.action === "move") {
    const picker = $("studentRows").querySelector(`select[data-move-select="${studentId}"]`);
    const toClassId = picker ? Number(picker.value) : 0;
    if (!toClassId) { showError("detailErr", "Choose a class to move the student to."); return; }
    const target = findClass(toClassId);
    if (!(await confirmAction({ title: `Move this student to ${target ? target.name + " " + target.section : "the chosen class"}?`, body: "They leave this class and join the other one.", confirm: "Move student" }))) return;
    button.disabled = true;
    try {
      await api(`/api/classes/${selectedClassId}/students/${studentId}/move`, {
        method: "POST", body: JSON.stringify({ to_class_id: toClassId }),
      });
      showMessage(`Student moved to ${target ? target.name + " " + target.section : "the chosen class"}.`);
      await reload();
    } catch (err) {
      showError("detailErr", err.message);
      button.disabled = false;
    }
  }
});

$("addStudentBtn").addEventListener("click", async () => {
  if (!selectedClassId) return;
  const studentId = Number($("addStudent").value);
  if (!studentId) return;
  showError("detailErr", "");
  showMessage("");
  $("addStudentBtn").disabled = true;
  try {
    await api(`/api/classes/${selectedClassId}/students`, {
      method: "POST", body: JSON.stringify({ student_id: studentId }),
    });
    await reload();
  } catch (err) {
    showError("detailErr", err.message);
    $("addStudentBtn").disabled = false;
  }
});

/* ---------- creating a class ---------- */

$("newClass").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("clsErr", "");
  showMessage("");
  const name = $("ncName").value.trim();
  const section = $("ncSection").value.trim();
  const teacherId = Number($("ncTeacher").value);
  if (!name || !section) { showError("clsErr", "Enter a name and a section."); return; }
  if (!teacherId) { showError("clsErr", "Choose a teacher for this class."); return; }

  $("ncSave").disabled = true;
  try {
    const created = await api("/api/classes", {
      method: "POST",
      body: JSON.stringify({ name, section, teacher_id: teacherId }),
    });
    $("ncName").value = "";
    $("ncSection").value = "";
    showMessage(`Created ${created.name} ${created.section}.`);
    selectedClassId = created.id;
    await reload();
  } catch (err) {
    showError("clsErr", Object.values(err.fields || {}).join(" ") || err.message);
  } finally {
    $("ncSave").disabled = false;
  }
});

/* ---------- start-up ---------- */

async function init() {
  try {
    users = (await api("/api/admin/users")) || [];
    renderTeachers();
    await reload();
  } catch (err) {
    showError("clsErr", err.message);
  }
}

init();
