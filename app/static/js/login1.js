const studentTab = document.getElementById("student-tab");
const teacherTab = document.getElementById("teacher-tab");
const emailInput = document.getElementById("email");

// Switch between Student and Teacher tabs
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
    if (passwordInput.type === "password") {
        passwordInput.type = "text";
        toggleBtn.textContent = "Hide";
    } else {
        passwordInput.type = "password";
        toggleBtn.textContent = "Show";
    }
});

// Handle form submission
const loginForm = document.getElementById("login-form");

loginForm.addEventListener("submit", function (event) {
    event.preventDefault();
    const role = studentTab.classList.contains("active") ? "Student" : "Teacher";
    alert("Logged in as " + role + " (" + emailInput.value + ")");
});
