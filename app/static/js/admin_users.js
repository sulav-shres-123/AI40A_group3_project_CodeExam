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
  const box = $(id);
  box.textContent = "";
  if (message) {
    const alert = id === "err" ? document.createElement("div") : box;
    if (alert !== box) { alert.className = "alert alert-err"; box.appendChild(alert); }
    alert.appendChild(document.createTextNode(message));
  }
  box.hidden = !message;
}

/* ---------- the result box: login details, shown once ---------- */

function showLoginDetails(title, user, password, emailSent) {
  $("crTitle").textContent = title;
  $("crMail").textContent = emailSent ? "Sign-in email sent" : "Email not sent";
  $("crMail").className = "tag " + (emailSent ? "tag-ok" : "tag-warn");
  $("crHint").textContent = emailSent
    ? "It was emailed to them; if the email didn't arrive, give it to them yourself."
    : "The email could not be sent. Give these details to them yourself.";
  $("crUrl").textContent = location.origin + "/login";
  $("crEmail").textContent = user.email;
  $("crPassword").textContent = password;
  $("created").hidden = false;
}

$("crCopy").addEventListener("click", async () => {
  const label = $("crCopy").querySelector("span");
  try {
    await navigator.clipboard.writeText($("crPassword").textContent);
    label.textContent = "Copied";
  } catch (err) {
    label.textContent = "Select and copy";
  }
  setTimeout(() => { label.textContent = "Copy"; }, 2000);
});

/* ---------- adding a person ---------- */

function syncClassPicker() {
  // Only students join a class here; a teacher gets classes when the admin creates them.
  const isStudent = $("auRole").value === "student";
  $("auClassField").hidden = !isStudent;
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
  $("usersTitle").textContent = filter ? ROLE_NAMES[filter] + "s" : "Everyone";
  $("usersCount").textContent = shown.length;
  const classesText = (u) => {
    const list = u.classes || [];
    if (!list.length) return '<span class="muted">None</span>';
    if (u.role === "teacher" && list.length > 2) return `${list.length} classes`;
    return esc(list.join(", "));
  };
  const statusTag = (u) => !u.active ? '<span class="tag tag-err">Inactive</span>'
    : (u.first_login_pending
      ? '<span class="tag tag-warn" title="Must choose a new password at the next sign-in">Temporary password</span>'
      : '<span class="tag">Active</span>');
  $("users").innerHTML = shown.length
    ? shown.map((u) => `<tr>
        <td class="first"><span class="title">${esc(u.name)}</span><span class="sub">${esc(u.email)}</span></td>
        <td data-label="Role">${esc(ROLE_NAMES[u.role] || u.role)}</td>
        <td data-label="Classes">${classesText(u)}</td>
        <td data-label="Status">${statusTag(u)}</td>
        <td class="cell-actions"><details class="menu"><summary class="btn btn-sm" aria-label="Manage ${esc(u.name)}">Manage</summary>
          <div class="menu-list" role="menu">
            <button type="button" role="menuitem" data-action="edit" data-id="${Number(u.id)}">Edit name or email</button>
            <button type="button" role="menuitem" data-action="reset" data-id="${Number(u.id)}">Reset password</button>
            <hr>
            <button type="button" role="menuitem" data-action="active" data-id="${Number(u.id)}"${u.active ? ' class="danger"' : ""}>${u.active ? "Deactivate" : "Activate"}</button>
          </div></details></td>
      </tr>`).join("")
    : `<tr><td colspan="5" class="muted">${query ? "Nobody matches that search." : "Nobody here yet."}</td></tr>`;
}

// Only one Manage menu open at a time; close it on an outside click or Escape.
document.addEventListener("click", (event) => {
  document.querySelectorAll("#users details.menu[open]").forEach((menu) => {
    if (!menu.contains(event.target)) menu.open = false;
  });
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  document.querySelectorAll("#users details.menu[open]").forEach((menu) => {
    menu.open = false;
    menu.querySelector("summary").focus();
  });
});

$("roleFilter").addEventListener("change", renderUsers);
$("userSearch").addEventListener("input", renderUsers);

$("users").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const user = users.find((u) => u.id === Number(button.dataset.id));
  if (!user) return;
  showError("err", "");
  const menu = button.closest("details.menu");
  if (menu) menu.open = false;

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
      $("created").scrollIntoView({ block: "nearest" });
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
    `<option value="${Number(c.id)}">${esc(c.name)} (${esc(c.section)})${c.teacher_name ? ", " + esc(c.teacher_name) : ""}</option>`).join("");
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
