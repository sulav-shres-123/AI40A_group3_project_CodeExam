/* Add/remove test-case rows for the student authoring and teacher moderation forms. */
(function () {
  "use strict";

  document.querySelectorAll("[data-test-rows]").forEach(function (container) {
    var form = container.closest("form");
    if (!form) return;
    var addButton = form.querySelector("[data-add-test]");
    var template = form.querySelector("template[data-test-template]");
    if (!addButton || !template) return;

    // #53: the # column counts the rows, also after adding or removing one
    function renumber() {
      container.querySelectorAll(".test-row").forEach(function (row, index) {
        var cell = row.querySelector(".test-number");
        if (cell) cell.textContent = String(index + 1);
        row.querySelectorAll("textarea, input[type=checkbox], [data-remove-test]").forEach(function (field) {
          var base = field.getAttribute("data-label") || field.getAttribute("aria-label") || "";
          if (!field.hasAttribute("data-label")) field.setAttribute("data-label", base);
          field.setAttribute("aria-label", base + " " + (index + 1));
        });
      });
    }

    function wireRemove(row) {
      var remove = row.querySelector("[data-remove-test]");
      if (!remove) return;
      remove.addEventListener("click", function () {
        if (container.querySelectorAll(".test-row").length > 1) {
          row.remove();
          renumber();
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
      renumber();
      var first = row.querySelector("textarea");
      if (first) first.focus();
    });

    container.querySelectorAll(".test-row").forEach(wireRemove);
    renumber();
  });
})();
