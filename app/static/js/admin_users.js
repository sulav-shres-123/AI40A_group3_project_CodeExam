/* US-29: the admin adds teachers and students one by one, and resets passwords.
   All data comes from the JSON API. The server makes the temporary password, emails it to
   the person, and returns it once so the admin can pass it on if the email didn't go out. */
const $ = (id) => document.getElementById(id);
const esc = (t) => String(t).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
}[c]));

const ROLE_NAMES = { student: "Student", teacher: "Teacher", admin: "Admin" };
let users = [];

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
    location.href = "/login?next=/admin/users";
    throw new Error("Please log in again.");
  }
  if (!response.ok) {
    const err = new Error((data && data.message) || "The server could not complete that request.");
    err.fields = (data && data.fields) || {};
    throw err;
  }
  return data;
}

function showError(id, message) {
  $(id).textContent = message || "";
  $(id).classList.toggle("hidden", !message);
}

/* ---------- the result box: login details, shown once ---------- */

function showLoginDetails(title, user, password, emailSent) {
  $("crTitle").textContent = title;
  $("crMail").textContent = emailSent ? "Sign-in email sent" : "Email not sent: give them these details";
  $("crMail").className = "pill " + (emailSent ? "p-ok" : "p-bad");
  $("crUrl").textContent = location.origin + "/login";
  $("crEmail").textContent = user.email;
  $("crPassword").textContent = password;
  $("created").classList.remove("hidden");
}

/* ---------- adding a person ---------- */

function syncClassPicker() {
  // Only students join a class here; a teacher gets classes when the admin creates them.
  const isStudent = $("auRole").value === "student";
  $("auClass").classList.toggle("hidden", !isStudent);
  $("auClassLabel").classList.toggle("hidden", !isStudent);
}

$("auRole").addEventListener("change", syncClassPicker);

$("addUser").addEventListener("submit", async (event) => {
  event.preventDefault();
  const name = $("auName").value.trim();
  const email = $("auEmail").value.trim();
  const role = $("auRole").value;
  const classId = role === "student" ? Number($("auClass").value) : 0;
  if (!name || !email) { showError("auErr", "Enter a name and an email."); return; }

  $("auSave").disabled = true;
  try {
    const created = await api("/api/admin/users", {
      method: "POST", body: JSON.stringify({ name, email, role })
    });
    let title = `${ROLE_NAMES[role]} account created for ${created.user.name}`;
    if (classId) {
      try {
        await api(`/api/classes/${classId}/students`, {
          method: "POST", body: JSON.stringify({ student_id: created.user.id })
        });
        title += ` and added to ${$("auClass").selectedOptions[0].textContent}`;
      } catch (err) {
        title += ` (could not add to the class: ${err.message})`;
      }
    }
    showError("auErr", "");
    showLoginDetails(title, created.user, created.temporary_password, created.email_sent);
    $("auName").value = "";
    $("auEmail").value = "";
    await loadUsers();
  } catch (err) {
    showError("auErr", Object.values(err.fields || {}).join(" ") || err.message);
  } finally {
    $("auSave").disabled = false;
  }
});

/* ---------- the list ---------- */

function renderUsers() {
  const filter = $("roleFilter").value;
  const query = $("userSearch").value.trim().toLowerCase();
  const matches = (u) => !query || [u.name, u.email, ...(u.classes || [])]
    .some((text) => String(text).toLowerCase().includes(query));
  const shown = users.filter((u) => (!filter || u.role === filter) && matches(u));
  $("usersTitle").textContent = `${filter ? ROLE_NAMES[filter] + "s" : "Everyone"} (${shown.length})`;
  $("users").innerHTML = shown.length
    ? shown.map((u) => `<tr>
        <td><span class="user-cell"><img class="avatar" src="/avatars/${Number(u.id)}.svg" alt="" width="28" height="28">${esc(u.name)}</span></td>
        <td>${esc(u.email)}</td>
        <td>${esc(ROLE_NAMES[u.role] || u.role)}</td>
        <td>${(u.classes || []).length ? esc(u.classes.join(", ")) : '<span class="muted">—</span>'}</td>
        <td>${u.active ? '<span class="pill p-ok">Active</span>' : '<span class="pill p-bad">Inactive</span>'}${u.first_login_pending
          ? ' <span class="pill" title="Must choose a new password at the next sign-in">Temporary password</span>' : ""}</td>
        <td>
          <button class="btn" type="button" data-action="edit" data-id="${Number(u.id)}">Edit</button>
          <button class="btn" type="button" data-action="reset" data-id="${Number(u.id)}">Reset password</button>
          <button class="btn" type="button" data-action="active" data-id="${Number(u.id)}">${u.active ? "Deactivate" : "Activate"}</button>
        </td>
      </tr>`).join("")
    : `<tr><td colspan="6" class="muted">${query ? "Nobody matches that search." : "Nobody here yet."}</td></tr>`;
}

$("roleFilter").addEventListener("change", renderUsers);
$("userSearch").addEventListener("input", renderUsers);

$("users").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const user = users.find((u) => u.id === Number(button.dataset.id));
  if (!user) return;
  showError("err", "");

  if (button.dataset.action === "edit") {
    openEdit(user);
    return;
  }

  if (button.dataset.action === "reset") {
    if (!window.confirm(`Give ${user.name} a new temporary password? Their old password stops working.`)) return;
    button.disabled = true;
    try {
      const result = await api(`/api/admin/users/${user.id}/reset-password`, { method: "POST" });
      showLoginDetails(`New password for ${user.name}`, user, result.temporary_password, result.email_sent);
      user.first_login_pending = true;
      renderUsers();
      $("created").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (err) {
      showError("err", err.message);
    } finally {
      button.disabled = false;
    }
    return;
  }

  button.disabled = true;
  try {
    await api(`/api/admin/users/${user.id}`, {
      method: "PATCH", body: JSON.stringify({ active: !user.active })
    });
    await loadUsers();
  } catch (err) {
    showError("err", err.message);
    button.disabled = false;
  }
});

/* ---------- editing a user (name, email, role) ---------- */

const editDialog = $("editDialog");

function closeEdit() {
  if (editDialog.close) editDialog.close(); else editDialog.removeAttribute("open");
}

function openEdit(user) {
  $("euId").value = user.id;
  $("euName").value = user.name;
  $("euEmail").value = user.email;
  $("euRole").value = user.role;
  showError("euErr", "");
  if (editDialog.showModal) editDialog.showModal(); else editDialog.setAttribute("open", "");
}

$("euCancel").addEventListener("click", closeEdit);

$("editUser").addEventListener("submit", async (event) => {
  event.preventDefault();
  const userId = Number($("euId").value);
  const name = $("euName").value.trim();
  const email = $("euEmail").value.trim();
  const role = $("euRole").value;
  if (!name || !email) { showError("euErr", "Enter a name and an email."); return; }

  $("euSave").disabled = true;
  try {
    await api(`/api/admin/users/${userId}`, {
      method: "PATCH", body: JSON.stringify({ name, email, role })
    });
    closeEdit();
    await loadUsers();
  } catch (err) {
    showError("euErr", Object.values(err.fields || {}).join(" ") || err.message);
  } finally {
    $("euSave").disabled = false;
  }
});

/* ---------- start-up ---------- */

async function loadUsers() {
  users = (await api("/api/admin/users")) || [];
  renderUsers();
}

async function loadClasses() {
  const classes = (await api("/api/classes")) || [];
  $("auClass").innerHTML = '<option value="">No class yet</option>' + classes.map((c) =>
    `<option value="${Number(c.id)}">${esc(c.name)} · ${esc(c.section)} (${esc(c.teacher_name || "")})</option>`).join("");
}

async function init() {
  syncClassPicker();
  try {
    await Promise.all([loadUsers(), loadClasses()]);
  } catch (err) {
    showError("err", err.message);
  }
}

init();
