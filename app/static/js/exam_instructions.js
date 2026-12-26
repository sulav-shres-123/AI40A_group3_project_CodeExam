// US-12: the instructions page. Reading it never starts the exam; only the ticked
// Start button POSTs to /api/exams/<id>/start. The server creates the session and the
// student is sent straight to its workspace.
(function () {
  "use strict";

  // An attempt in progress: count the server's figure down for display only. The deadline
  // itself stays on the server; this never decides anything.
  var timeLeftFigure = document.getElementById("resumeTimeLeft");
  if (timeLeftFigure) {
    var endsAt = Date.now() + Number(timeLeftFigure.dataset.secondsLeft || 0) * 1000;
    var two = function (n) { return String(n).padStart(2, "0"); };
    var tick = function () {
      var left = Math.max(0, Math.round((endsAt - Date.now()) / 1000));
      var hours = Math.floor(left / 3600);
      var minutes = Math.floor((left % 3600) / 60);
      timeLeftFigure.textContent = (hours ? hours + ":" + two(minutes) : two(minutes)) + ":" + two(left % 60);
      if (left > 0) setTimeout(tick, 1000);
    };
    tick();
  }

  var button = document.getElementById("start-exam");
  var confirmBox = document.getElementById("confirm-start");
  if (!button || !confirmBox) return;   // not open: there is nothing to start

  var result = document.getElementById("start-result");
  var deadlineLine = document.getElementById("start-deadline");
  var timeLeftLine = document.getElementById("time-left");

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
      // 201 = new session, 200 = the same session (no extra time). The server owns the
      // session id; the workspace opens it and runs the timer (US-13).
      if (response.ok && body.deadline_at && body.session_id) {
        deadlineLine.classList.remove("muted");
        deadlineLine.textContent = "Exam started. Opening your workspace…";
        // The workspace's first load straight after Start is not a reconnect (US-17).
        if (response.status === 201) {
          try { sessionStorage.setItem("ce-fresh-start-" + body.session_id, "1"); } catch (e) { /* storage off */ }
        }
        location.href = "/student/sessions/" + body.session_id + "/workspace";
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
