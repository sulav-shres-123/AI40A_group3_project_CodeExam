// US-12: the instructions page. Reading it never starts the exam; only the ticked
// Start button POSTs to /api/exams/<id>/start. The server sets the deadline; this page
// only displays what the server returns (the live countdown is US-19).
(function () {
  "use strict";

  var button = document.getElementById("start-exam");
  var confirmBox = document.getElementById("confirm-start");
  if (!button || !confirmBox) return;   // not open: there is nothing to start

  var result = document.getElementById("start-result");
  var deadlineLine = document.getElementById("start-deadline");
  var timeLeftLine = document.getElementById("time-left");

  // The API sends UTC ISO strings without "Z"; new Date() would read them as local time.
  function fromServer(value) {
    return value ? new Date(value + "Z") : null;
  }

  function localTime(iso) {
    var date = fromServer(iso);
    if (!date || Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], {
      weekday: "short", day: "numeric", month: "short",
      hour: "2-digit", minute: "2-digit"
    });
  }

  function showError(text) {
    result.hidden = false;
    deadlineLine.classList.remove("muted");
    deadlineLine.classList.add("form-error");
    deadlineLine.textContent = text;
    timeLeftLine.textContent = "";
  }

  // The server refuses a start without the confirmation; the button mirrors that.
  confirmBox.addEventListener("change", function () {
    button.disabled = !confirmBox.checked;
  });

  button.addEventListener("click", async function () {
    if (!confirmBox.checked) return;
    button.disabled = true;
    deadlineLine.classList.remove("form-error");
    deadlineLine.classList.add("muted");
    deadlineLine.textContent = "Starting your exam…";
    timeLeftLine.textContent = "";
    result.hidden = false;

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
      // 201 = new session, 200 = the same session (no extra time). Stay on this page;
      // the exam screen is US-14 and the live countdown is US-19.
      if (response.ok && body.deadline_at) {
        deadlineLine.classList.remove("muted");
        deadlineLine.textContent = "Exam started. Deadline: " + localTime(body.deadline_at);
        var minutes = Math.ceil(Number(body.seconds_left || 0) / 60);
        timeLeftLine.textContent = "Time left: " + minutes +
          (minutes === 1 ? " minute" : " minutes");
        confirmBox.disabled = true;   // one session only: the server refuses a second start
        return;
      }
      showError(body.message || "Could not start the exam. Try again.");
      button.disabled = !confirmBox.checked;
    } catch (err) {
      showError("Could not reach the server. Check your connection and try again.");
      button.disabled = !confirmBox.checked;
    }
  });
})();
