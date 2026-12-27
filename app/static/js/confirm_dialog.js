// The app's own "Are you sure?" dialog, used instead of the browser's grey confirm() box.
// confirmAction({ title, body, confirm, danger }) resolves to true (confirmed) or false.
(function () {
  "use strict";
  let dialog = null;

  function build() {
    dialog = document.createElement("dialog");
    dialog.className = "confirm-dialog";
    dialog.setAttribute("aria-labelledby", "confirmTitle");
    dialog.setAttribute("aria-describedby", "confirmBody");
    dialog.innerHTML =
      '<div class="dlg-body"><h2 id="confirmTitle"></h2><p id="confirmBody"></p></div>' +
      '<div class="dlg-actions">' +
      '<button type="button" class="btn btn-ghost" data-answer="no">Cancel</button>' +
      '<button type="button" class="btn btn-primary" data-answer="yes"></button></div>';
    document.body.appendChild(dialog);
  }

  window.confirmAction = function (options) {
    if (!dialog) build();
    const opts = options || {};
    const yes = dialog.querySelector('[data-answer="yes"]');
    const no = dialog.querySelector('[data-answer="no"]');
    dialog.querySelector("#confirmTitle").textContent = opts.title || "Are you sure?";
    dialog.querySelector("#confirmBody").textContent = opts.body || "";
    yes.textContent = opts.confirm || "Confirm";
    yes.className = "btn " + (opts.danger ? "btn-danger-solid" : "btn-primary");
    return new Promise((resolve) => {
      function finish(answer) {
        yes.removeEventListener("click", onYes);
        no.removeEventListener("click", onNo);
        dialog.removeEventListener("cancel", onCancel);
        if (dialog.open) dialog.close();
        resolve(answer);
      }
      function onYes() { finish(true); }
      function onNo() { finish(false); }
      function onCancel(event) { event.preventDefault(); finish(false); }
      yes.addEventListener("click", onYes);
      no.addEventListener("click", onNo);
      dialog.addEventListener("cancel", onCancel);   // Escape key
      if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", "");
      no.focus();   // the safe choice has focus first
    });
  };
})();
