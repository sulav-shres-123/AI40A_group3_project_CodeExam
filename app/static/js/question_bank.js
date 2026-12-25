// Question Bank: filter the rows by title as the teacher types, and (#25) copy a question
// with its test cases into one of the teacher's exams nobody has started yet.
(function () {
  "use strict";
  const search = document.getElementById("qbSearch");
  const table = document.getElementById("qbTable");
  const none = document.getElementById("qbNoMatch");
  if (!search || !table) return;
  search.addEventListener("input", () => {
    const query = search.value.trim().toLowerCase();
    let shown = 0;
    table.querySelectorAll("tbody tr").forEach((row) => {
      const match = !query || (row.dataset.title || "").indexOf(query) !== -1;
      row.hidden = !match;
      if (match) shown += 1;
    });
    if (none) none.hidden = shown > 0;
  });

  function csrfToken() {
    const node = document.querySelector('meta[name="csrf-token"]');
    return node ? node.content : "";
  }

  table.querySelectorAll("form.qb-copy").forEach((form) => {
    const note = form.querySelector(".qb-copy-note");
    const button = form.querySelector("button");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const select = form.querySelector("select");
      const examTitle = select.options[select.selectedIndex].textContent;
      note.className = "qb-copy-note small";
      note.textContent = "";
      button.disabled = true;
      try {
        const response = await fetch(`/api/exams/${select.value}/questions/copy`, {
          method: "POST",
          credentials: "same-origin",
          headers: { "Accept": "application/json", "Content-Type": "application/json",
                     "X-CSRFToken": csrfToken() },
          body: JSON.stringify({ question_id: Number(form.dataset.questionId) }),
        });
        if (response.status === 401) { location.href = "/login?next=/teacher/question-bank"; return; }
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.message || "Could not copy the question.");
        note.classList.add("is-ok");
        note.textContent = `Copied into ${examTitle} as question ${body.position}.`;
      } catch (err) {
        note.classList.add("is-err");
        note.textContent = err.message;
      } finally {
        button.disabled = false;
      }
    });
  });
})();
