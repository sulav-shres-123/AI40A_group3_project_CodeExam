// Login page helpers. The form itself is posted to the server (no JavaScript submit),
// and the server decides the role from the account, not from the tab.
const studentTab = document.getElementById("student-tab");
const teacherTab = document.getElementById("teacher-tab");
const emailInput = document.getElementById("email");

// Switch between Student and Teacher tabs (only changes the email hint)
studentTab.addEventListener("click", function () {
    studentTab.classList.add("active");
    teacherTab.classList.remove("active");
    emailInput.placeholder = "student@college.edu";
});

teacherTab.addEventListener("click", function () {
    teacherTab.classList.add("active");
    studentTab.classList.remove("active");
    emailInput.placeholder = "teacher@college.edu";
});

// Show or Hide password
const toggleBtn = document.getElementById("toggle-password");
const passwordInput = document.getElementById("password");

toggleBtn.addEventListener("click", function () {
    const showing = passwordInput.type === "text";
    passwordInput.type = showing ? "password" : "text";
    toggleBtn.textContent = showing ? "Show" : "Hide";
    toggleBtn.setAttribute("aria-pressed", String(!showing));
});
