/* Teacher homework forms: US-31 API assignment and US-58 local-time form. */
(function () {
  "use strict";

  var form = document.getElementById("homeworkForm");
  if (!form) return;

  var errorBox = document.getElementById("homeworkFormError");
  if (errorBox) {
    var API = "/api/teacher/homework";
    var titleInput = document.getElementById("homeworkTitle");
    var classSelect = document.getElementById("homeworkClass");
    var dueInput = document.getElementById("homeworkDueAt");
    var submitButton = document.getElementById("saveHomework");

    var csrfToken = function () {
      var node = document.querySelector('meta[name="csrf-token"]');
      return node ? node.content : "";
    };

    var showError = function (message) {
      errorBox.textContent = message || "";
      errorBox.hidden = !message;
    };

    var messageFrom = function (body, fallback) {
      if (body && body.fields) {
        var messages = Object.keys(body.fields).map(function (key) {
          return body.fields[key];
        }).filter(Boolean);
        if (messages.length) return messages.join(" ");
      }
      return (body && body.message) || fallback;
    };

    var selectedQuestionIds = function () {
      var checked = form.querySelectorAll('input[name="question_ids"]:checked');
      return Array.prototype.map.call(checked, function (input) {
        return Number(input.value);
      });
    };

    var dueAtPayload = function () {
      if (!dueInput || !dueInput.value) {
        return { error: "Choose a due date." };
      }
      var dueDate = new Date(dueInput.value);
      if (isNaN(dueDate.getTime())) {
        return { error: "Choose a valid due date." };
      }
      return { value: dueDate.toISOString() };
    };

    form.addEventListener("submit", async function (event) {
      event.preventDefault();
      showError("");

      var title = titleInput ? titleInput.value.trim() : "";
      if (!title) {
        showError("Enter a title for this homework.");
        if (titleInput) titleInput.focus();
        return;
      }
      if (!classSelect || !classSelect.value) {
        showError("Choose a class.");
        if (classSelect) classSelect.focus();
        return;
      }
      var due = dueAtPayload();
      if (due.error) {
        showError(due.error);
        if (dueInput) dueInput.focus();
        return;
      }
      var questionIds = selectedQuestionIds();
      if (!questionIds.length) {
        showError("Select at least one question.");
        return;
      }

      if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = "Assigning…";
      }
      try {
        var response = await fetch(API, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-CSRFToken": csrfToken()
          },
          body: JSON.stringify({
            title: title,
            class_id: Number(classSelect.value),
            due_at: due.value,
            question_ids: questionIds
          })
        });
        var body = await response.json().catch(function () { return {}; });
        if (response.status === 401) {
          location.href = "/login?next=/teacher/homework/new";
          return;
        }
        if (!response.ok) {
          throw new Error(messageFrom(body, "Could not assign homework."));
        }
        if (!body.id) {
          throw new Error("The homework was created but could not be opened.");
        }
        location.href = "/teacher/homework/" + encodeURIComponent(body.id);
      } catch (err) {
        showError(err.message || "Could not assign homework.");
      } finally {
        if (submitButton) {
          submitButton.disabled = false;
          submitButton.textContent = "Assign homework";
        }
      }
    });
    return;
  }

  // US-58: the teacher types the due time in their own time zone; the server stores UTC.
  var local = document.getElementById("homeworkDue");
  var utc = document.getElementById("homeworkDueUtc");
  if (!local || !utc) return;

  var pad = function (n) {
    return String(n).padStart(2, "0");
  };

  // Fill the visible field from the stored UTC value ("2026-12-26T17:00:00Z").
  if (utc.value) {
    var text = /Z$|[+-]\d\d:\d\d$/.test(utc.value) ? utc.value : utc.value + "Z";
    var when = new Date(text);
    if (!Number.isNaN(when.getTime())) {
      local.value = `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}` +
        `T${pad(when.getHours())}:${pad(when.getMinutes())}`;
    }
  }

  form.addEventListener("submit", function () {
    // A datetime-local value without a zone is read as local time by Date.
    var when = local.value ? new Date(local.value) : null;
    utc.value = when && !Number.isNaN(when.getTime()) ? when.toISOString() : "";
  });
})();
