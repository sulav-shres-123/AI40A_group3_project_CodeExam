/* Add/remove test-case rows for the student authoring and teacher moderation forms. */
(function () {
  "use strict";

  document.querySelectorAll("[data-test-rows]").forEach(function (container) {
    var form = container.closest("form");
    if (!form) return;
    var addButton = form.querySelector("[data-add-test]");
    var template = form.querySelector("template[data-test-template]");
    if (!addButton || !template) return;

    function wireRemove(row) {
      var remove = row.querySelector("[data-remove-test]");
      if (!remove) return;
      remove.addEventListener("click", function () {
        if (container.querySelectorAll(".test-row").length > 1) {
          row.remove();
        } else {
          row.querySelectorAll("textarea").forEach(function (area) { area.value = ""; });
          var checkbox = row.querySelector('input[type="checkbox"]');
          if (checkbox) checkbox.checked = false;
        }
      });
    }

    addButton.addEventListener("click", function () {
      var row = template.content.firstElementChild.cloneNode(true);
      container.appendChild(row);
      wireRemove(row);
    });

    container.querySelectorAll(".test-row").forEach(wireRemove);
  });
})();
