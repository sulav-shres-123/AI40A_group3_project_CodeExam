// US-12: the instructions page. Reading it never starts the exam; only the ticked
// Start button POSTs to /api/exams/<id>/start and the server sets every time.
(function () {
  "use strict";

  // Render the server's naive UTC timestamps in the browser's format.
  document.querySelectorAll("time[data-utc]").forEach(function (node) {
    var iso = node.dataset.utc;
    if (!iso) return;
    var date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
    if (Number.isNaN(date.getTime())) return;
    var text = new Intl.DateTimeFormat("en-GB", {
      dateStyle: "medium", timeStyle: "short", timeZone: "UTC"
    }).format(date);
    node.textContent = text + " UTC";
  });

  var button = document.getElementById("start-exam");
  var confirmBox = document.getElementById("confirm-start");
  var result = document.getElementById("start-result");
  if (!button || !confirmBox || !result) return;

  // The server refuses a start without the confirmation; the button mirrors that.
  confirmBox.addEventListener("change", function () {
    button.disabled = !confirmBox.checked;
  });

  button.addEventListener("click", async function () {
    if (!confirmBox.checked) return;
    button.disabled = true;
    result.classList.remove("form-error");
    result.textContent = "Starting your session…";

    var token = document.querySelector('meta[name="csrf-token"]');
    try {
      var response = await fetch("/api/exams/" + button.dataset.examId + "/start", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Accept": "application/json",
          "X-CSRFToken": token ? token.content : ""
        }
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=" + encodeURIComponent(location.pathname);
        return;
      }
      if (body.session_id) {
        // US-13: the workspace opens on question 1 with the server deadline.
        location.href = "/student/sessions/" + body.session_id + "/workspace";
        return;
      }
      result.textContent = body.message || "Could not start the exam. Try again.";
      result.classList.add("form-error");
    } catch (err) {
      result.textContent = "Could not reach the server. Check your connection and try again.";
      result.classList.add("form-error");
    } finally {
      button.disabled = !confirmBox.checked;
    }
  });
})();
