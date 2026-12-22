/* US-31: teacher assigns practice questions as homework through the existing API. */
(function () {
  "use strict";

  var API = "/api/teacher/homework";
  var form = document.getElementById("homeworkForm");
  var errorBox = document.getElementById("homeworkFormError");
  if (!form || !errorBox) return;

  var titleInput = document.getElementById("homeworkTitle");
  var classSelect = document.getElementById("homeworkClass");
  var dueInput = document.getElementById("homeworkDueAt");
  var submitButton = document.getElementById("saveHomework");

  function csrfToken() {
    var node = document.querySelector('meta[name="csrf-token"]');
    return node ? node.content : "";
  }

  function showError(message) {
    errorBox.textContent = message || "";
    errorBox.hidden = !message;
  }

  function messageFrom(body, fallback) {
    if (body && body.fields) {
      var messages = Object.keys(body.fields).map(function (key) {
        return body.fields[key];
      }).filter(Boolean);
      if (messages.length) return messages.join(" ");
    }
    return (body && body.message) || fallback;
  }

  function selectedQuestionIds() {
    var checked = form.querySelectorAll('input[name="question_ids"]:checked');
    return Array.prototype.map.call(checked, function (input) {
      return Number(input.value);
    });
  }

  function dueAtPayload() {
    if (!dueInput || !dueInput.value) {
      return { error: "Choose a due date." };
    }
    var dueDate = new Date(dueInput.value);
    if (isNaN(dueDate.getTime())) {
      return { error: "Choose a valid due date." };
    }
    return { value: dueDate.toISOString() };
  }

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
})();
