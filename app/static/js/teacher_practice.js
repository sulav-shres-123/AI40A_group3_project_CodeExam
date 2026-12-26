/* US-30: teacher authoring for exam-less practice questions and sets.
   #26: saved questions and sets can be edited or deleted. */
(function () {
  "use strict";

  var API = "/api/teacher/practice/questions";
  var SET_API = "/api/teacher/practice/sets";
  var CLASS_API = "/api/classes";
  var authoredQuestions = [];
  var authoredSets = [];
  var chosenIds = [];
  var editingId = null;      // practice question being edited, or null for a new one
  var editingSetId = null;   // practice set being edited, or null for a new one
  var noteTimers = {};
  var form = document.getElementById("practiceQuestionForm");
  var testRows = document.getElementById("practiceTestRows");
  var formError = document.getElementById("practiceFormError");
  var formSuccess = document.getElementById("practiceFormSuccess");
  var listLoading = document.getElementById("practiceListLoading");
  var listError = document.getElementById("practiceListError");
  var listEmpty = document.getElementById("practiceListEmpty");
  var list = document.getElementById("practiceQuestionList");

  function csrfToken() {
    var node = document.querySelector('meta[name="csrf-token"]');
    return node ? node.content : "";
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function icon(name) {
    var ns = "http://www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("class", "icon");
    svg.setAttribute("aria-hidden", "true");
    var use = document.createElementNS(ns, "use");
    use.setAttribute("href", "#" + name);
    svg.appendChild(use);
    return svg;
  }

  function iconButton(name, label, extra) {
    var button = element("button", "btn btn-sm btn-ghost icon-btn" + (extra ? " " + extra : ""));
    button.type = "button";
    button.setAttribute("aria-label", label);
    button.title = label;
    button.appendChild(icon(name));
    return button;
  }

  function renumberTests() {
    Array.prototype.forEach.call(testRows.children, function (row, index) {
      var number = index + 1;
      row.querySelector(".test-number").textContent = String(number);
      row.querySelector(".practice-test-stdin").setAttribute("aria-label", "Input " + number);
      row.querySelector(".practice-test-output").setAttribute("aria-label", "Expected output " + number);
      row.querySelector(".practice-test-hidden-input").setAttribute("aria-label", "Hidden test " + number);
      row.querySelector("[data-remove-test]").setAttribute("aria-label", "Remove test case " + number);
    });
  }

  function addTestRow(test) {
    var row = element("tr", "test-row");
    row.appendChild(element("td", "num test-number"));
    var stdin = element("textarea", "code-input practice-test-stdin");
    stdin.rows = 1;
    stdin.value = test ? test.stdin || "" : "";
    var expected = element("textarea", "code-input practice-test-output");
    expected.rows = 1;
    expected.value = test ? test.expected_stdout || "" : "";
    var hidden = element("input", "practice-test-hidden-input");
    hidden.type = "checkbox";
    hidden.checked = !!(test && test.is_hidden);
    var remove = iconButton("i-trash", "Remove test case");
    remove.setAttribute("data-remove-test", "");
    remove.addEventListener("click", function () {
      if (testRows.children.length > 1) {
        row.remove();
        renumberTests();
      } else {
        stdin.value = "";
        expected.value = "";
        hidden.checked = false;
      }
    });
    [stdin, expected, hidden, remove].forEach(function (control) {
      var cell = element("td");
      cell.appendChild(control);
      row.appendChild(cell);
    });
    testRows.appendChild(row);
    renumberTests();
    return row;
  }

  // #32: a success note clears itself, and starting another action hides the old one
  function showNote(node, message) {
    clearTimeout(noteTimers[node.id]);
    node.textContent = message;
    node.hidden = false;
    noteTimers[node.id] = setTimeout(function () { node.hidden = true; }, 5000);
  }

  function hideNotes() {
    ["practiceFormSuccess", "practiceSetSuccess"].forEach(function (id) {
      var node = document.getElementById(id);
      clearTimeout(noteTimers[id]);
      if (node) node.hidden = true;
    });
  }

  async function send(method, url, payload) {
    var options = {
      method: method,
      credentials: "same-origin",
      headers: { "Accept": "application/json", "X-CSRFToken": csrfToken() }
    };
    if (payload !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(payload);
    }
    var response = await fetch(url, options);
    if (response.status === 401) {
      location.href = "/login?next=/teacher/practice";
      return null;
    }
    var body = response.status === 204 ? {} : await response.json().catch(function () { return {}; });
    return { ok: response.ok, status: response.status, body: body };
  }

  function readTests() {
    return Array.prototype.map.call(testRows.children, function (row) {
      return {
        stdin: row.querySelector(".practice-test-stdin").value,
        expected_stdout: row.querySelector(".practice-test-output").value,
        is_hidden: row.querySelector(".practice-test-hidden-input").checked
      };
    });
  }

  function showFormError(message) {
    formError.textContent = message || "";
    formError.hidden = !message;
    if (message) formSuccess.hidden = true;
  }

  function messageFrom(body, fallback) {
    if (body && body.fields) {
      var messages = Object.keys(body.fields).map(function (key) { return body.fields[key]; });
      if (messages.length) return messages.join(" ");
    }
    return (body && body.message) || fallback;
  }

  async function loadQuestions() {
    try {
      var response = await fetch(API, {
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=/teacher/practice";
        return;
      }
      if (!response.ok) throw new Error(messageFrom(body, "Could not load your practice questions."));
      renderQuestions(body.questions || []);
    } catch (err) {
      listError.textContent = err.message;
      listError.hidden = false;
    } finally {
      listLoading.hidden = true;
    }
  }

  function renderQuestions(questions) {
    authoredQuestions = questions;
    list.replaceChildren();
    if (!questions.length) {
      listEmpty.hidden = false;
    } else {
      listEmpty.hidden = true;
      questions.forEach(function (question) {
        var card = element("li", "practice-authored-card");
        var main = element("div", "main-col");
        main.appendChild(element("strong", null, question.title));
        var tests = question.tests || [];
        var visible = tests.filter(function (test) { return !test.is_hidden; }).length;
        main.appendChild(element("span", null,
          question.topic + ", " + question.difficulty + ", " + question.points + " points"));
        card.appendChild(main);
        var strip = element("span", "strip");
        strip.setAttribute("role", "img");
        strip.setAttribute("aria-label", visible + " visible, " + (tests.length - visible) + " hidden");
        tests.forEach(function (test) { strip.appendChild(element("i", test.is_hidden ? "h" : "p")); });
        card.appendChild(strip);
        if (question.id === editingId) card.classList.add("is-editing");
        var actions = element("div", "row-actions");
        var edit = element("button", "btn btn-sm btn-ghost", "Edit");
        edit.type = "button";
        edit.setAttribute("aria-label", "Edit " + question.title);
        edit.addEventListener("click", function () { startEdit(question); });
        var remove = iconButton("i-trash", "Delete " + question.title);
        remove.addEventListener("click", function () { deleteQuestion(question); });
        actions.append(edit, remove);
        card.appendChild(actions);
        list.appendChild(card);
      });
    }
    renderSetPicker();
    renderChosen();
  }

  function resetQuestionForm() {
    editingId = null;
    form.reset();
    document.getElementById("qTopic").value = "General";
    document.getElementById("qDifficulty").value = "Medium";
    document.getElementById("qPoints").value = "10";
    testRows.replaceChildren();
    addTestRow();
    document.getElementById("npH").textContent = "New practice question";
    document.getElementById("savePracticeQuestion").textContent = "Save practice question";
    document.getElementById("cancelPracticeEdit").hidden = true;
    showFormError("");
    renderQuestions(authoredQuestions);
  }

  function startEdit(question) {
    hideNotes();
    showFormError("");
    editingId = question.id;
    document.getElementById("qTitle").value = question.title || "";
    document.getElementById("qTopic").value = question.topic || "General";
    document.getElementById("qDifficulty").value = question.difficulty || "Medium";
    document.getElementById("qPoints").value = String(question.points || 10);
    document.getElementById("qStatement").value = question.statement || "";
    document.getElementById("qStarter").value = question.starter_code || "";
    testRows.replaceChildren();
    var tests = question.tests || [];
    if (tests.length) tests.forEach(function (test) { addTestRow(test); });
    else addTestRow();
    document.getElementById("npH").textContent = "Edit practice question";
    document.getElementById("savePracticeQuestion").textContent = "Save changes";
    document.getElementById("cancelPracticeEdit").hidden = false;
    renderQuestions(authoredQuestions);
    document.getElementById("qTitle").focus();
  }

  async function deleteQuestion(question) {
    hideNotes();
    var ok = await window.confirmAction({
      title: "Delete " + question.title + "?",
      body: "It is removed from the practice bank and from any practice set.",
      confirm: "Delete question",
      danger: true
    });
    if (!ok) return;
    listError.hidden = true;
    var result = await send("DELETE", API + "/" + question.id);
    if (!result) return;
    if (!result.ok) {
      listError.textContent = messageFrom(result.body, "Could not delete the practice question.");
      listError.hidden = false;
      return;
    }
    if (editingId === question.id) resetQuestionForm();
    chosenIds = chosenIds.filter(function (id) { return id !== question.id; });
    showNote(formSuccess, "Practice question deleted.");
    await loadQuestions();
    await loadSets();
  }

  function questionById(questionId) {
    return authoredQuestions.find(function (item) { return item.id === questionId; });
  }

  function renderSetPicker() {
    var picker = document.getElementById("practiceSetPicker");
    picker.replaceChildren();
    if (!authoredQuestions.length) {
      picker.appendChild(element("p", "muted",
        "Create a practice question first, then add it to a set."));
      return;
    }
    authoredQuestions.forEach(function (question) {
      var option = element("label", "check practice-set-option");
      var box = element("input");
      box.type = "checkbox";
      box.checked = chosenIds.indexOf(question.id) !== -1;
      box.addEventListener("change", function () {
        if (box.checked) addChosen(question.id);
        else removeChosen(question.id);
      });
      option.appendChild(box);
      option.appendChild(document.createTextNode(
        " " + question.title + " (" + question.topic + ", " + question.difficulty + ")"));
      picker.appendChild(option);
    });
  }

  function renderChosen() {
    var holder = document.getElementById("practiceSetChosen");
    holder.replaceChildren();
    if (!chosenIds.length) {
      holder.appendChild(element("p", "muted", "No questions selected yet."));
      return;
    }
    holder.appendChild(element("p", "practice-set-chosen-title",
      "Selected order (" + chosenIds.length + ")"));
    var ordered = element("ol", "practice-set-chosen-list");
    holder.appendChild(ordered);
    chosenIds.forEach(function (questionId, index) {
      var question = questionById(questionId) || { title: "Question " + questionId };
      var row = element("li", "practice-set-chosen-item");
      row.appendChild(element("span", "practice-set-order", String(index + 1)));
      row.appendChild(element("span", "practice-set-chosen-name", question.title));

      var up = iconButton("i-chev-d", "Move " + question.title + " up", "q-up");
      up.disabled = index === 0;
      up.addEventListener("click", function () { moveChosen(index, -1); });
      row.appendChild(up);

      var down = iconButton("i-chev-d", "Move " + question.title + " down");
      down.disabled = index === chosenIds.length - 1;
      down.addEventListener("click", function () { moveChosen(index, 1); });
      row.appendChild(down);

      var remove = iconButton("i-x", "Remove " + question.title + " from the set");
      remove.addEventListener("click", function () { removeChosen(questionId); });
      row.appendChild(remove);
      ordered.appendChild(row);
    });
  }

  function addChosen(questionId) {
    if (chosenIds.indexOf(questionId) === -1) chosenIds.push(questionId);
    renderSetPicker();
    renderChosen();
  }

  function removeChosen(questionId) {
    chosenIds = chosenIds.filter(function (id) { return id !== questionId; });
    renderSetPicker();
    renderChosen();
  }

  function moveChosen(index, delta) {
    var target = index + delta;
    if (target < 0 || target >= chosenIds.length) return;
    var temp = chosenIds[index];
    chosenIds[index] = chosenIds[target];
    chosenIds[target] = temp;
    renderSetPicker();
    renderChosen();
  }

  async function loadClasses() {
    var select = document.getElementById("setClass");
    try {
      var response = await fetch(CLASS_API, {
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      });
      if (!response.ok) return;
      var classes = await response.json();
      (classes || []).forEach(function (schoolClass) {
        var option = element("option", null,
          schoolClass.name + " " + schoolClass.section);
        option.value = String(schoolClass.id);
        select.appendChild(option);
      });
    } catch (err) {
      // The set can still be created for all students if classes cannot be loaded.
    }
  }

  function renderSets(sets) {
    authoredSets = sets;
    var holder = document.getElementById("practiceSetList");
    var empty = document.getElementById("practiceSetListEmpty");
    holder.replaceChildren();
    if (!sets.length) {
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    sets.forEach(function (practiceSet) {
      var card = element("li", "practice-authored-card");
      var main = element("div", "main-col");
      main.appendChild(element("strong", null, practiceSet.title));
      var target = practiceSet.class_name || "All students";
      var count = practiceSet.question_count || 0;
      main.appendChild(element("span", null,
        target + ", " + count + " question" + (count === 1 ? "" : "s")));
      var names = (practiceSet.questions || []).map(function (question, index) {
        return (index + 1) + ". " + question.title;
      });
      if (names.length) {
        main.appendChild(element("span", "practice-set-question-order", names.join(", ")));
      }
      card.appendChild(main);
      if (practiceSet.id === editingSetId) card.classList.add("is-editing");
      var actions = element("div", "row-actions");
      var edit = element("button", "btn btn-sm btn-ghost", "Edit");
      edit.type = "button";
      edit.setAttribute("aria-label", "Edit " + practiceSet.title);
      edit.addEventListener("click", function () { startSetEdit(practiceSet); });
      var remove = iconButton("i-trash", "Delete " + practiceSet.title);
      remove.addEventListener("click", function () { deleteSet(practiceSet); });
      actions.append(edit, remove);
      card.appendChild(actions);
      holder.appendChild(card);
    });
  }

  function resetSetForm() {
    editingSetId = null;
    document.getElementById("setTitle").value = "";
    document.getElementById("setClass").value = "";
    chosenIds = [];
    document.getElementById("setFormH").textContent = "New practice set";
    document.getElementById("savePracticeSet").textContent = "Create practice set";
    document.getElementById("cancelSetEdit").hidden = true;
    showSetError("");
    renderSetPicker();
    renderChosen();
    renderSets(authoredSets);
  }

  function startSetEdit(practiceSet) {
    hideNotes();
    showSetError("");
    editingSetId = practiceSet.id;
    document.getElementById("setTitle").value = practiceSet.title || "";
    document.getElementById("setClass").value =
      practiceSet.class_id ? String(practiceSet.class_id) : "";
    chosenIds = (practiceSet.question_ids || []).slice();
    document.getElementById("setFormH").textContent = "Edit practice set";
    document.getElementById("savePracticeSet").textContent = "Save changes";
    document.getElementById("cancelSetEdit").hidden = false;
    renderSetPicker();
    renderChosen();
    renderSets(authoredSets);
    document.getElementById("setTitle").focus();
  }

  async function deleteSet(practiceSet) {
    hideNotes();
    var ok = await window.confirmAction({
      title: "Delete " + practiceSet.title + "?",
      body: "Students no longer see this set. Its questions stay in the practice bank.",
      confirm: "Delete set",
      danger: true
    });
    if (!ok) return;
    var listError = document.getElementById("practiceSetListError");
    listError.hidden = true;
    var result = await send("DELETE", SET_API + "/" + practiceSet.id);
    if (!result) return;
    if (!result.ok) {
      listError.textContent = messageFrom(result.body, "Could not delete the practice set.");
      listError.hidden = false;
      return;
    }
    if (editingSetId === practiceSet.id) resetSetForm();
    showNote(document.getElementById("practiceSetSuccess"), "Practice set deleted.");
    await loadSets();
  }

  async function loadSets() {
    var loading = document.getElementById("practiceSetListLoading");
    var listError = document.getElementById("practiceSetListError");
    try {
      var response = await fetch(SET_API, {
        credentials: "same-origin",
        headers: { "Accept": "application/json" }
      });
      var body = await response.json().catch(function () { return {}; });
      if (response.status === 401) {
        location.href = "/login?next=/teacher/practice";
        return;
      }
      if (!response.ok) throw new Error(messageFrom(body, "Could not load your practice sets."));
      renderSets(body.sets || []);
    } catch (err) {
      listError.textContent = err.message;
      listError.hidden = false;
    } finally {
      loading.hidden = true;
    }
  }

  function showSetError(message) {
    var setError = document.getElementById("practiceSetError");
    var setSuccess = document.getElementById("practiceSetSuccess");
    setError.textContent = message || "";
    setError.hidden = !message;
    if (message) setSuccess.hidden = true;
  }

  async function saveSet() {
    hideNotes();
    showSetError("");
    var button = document.getElementById("savePracticeSet");
    button.disabled = true;
    try {
      var classValue = document.getElementById("setClass").value;
      var editing = editingSetId !== null;
      var result = await send(editing ? "PUT" : "POST",
        editing ? SET_API + "/" + editingSetId : SET_API, {
          title: document.getElementById("setTitle").value,
          class_id: classValue ? Number(classValue) : null,
          question_ids: chosenIds.slice()
        });
      if (!result) return;
      if (!result.ok) throw new Error(messageFrom(result.body, "Could not save the practice set."));
      resetSetForm();
      showNote(document.getElementById("practiceSetSuccess"),
        editing ? "Practice set saved." : "Practice set created.");
      await loadSets();
    } catch (err) {
      showSetError(err.message);
    } finally {
      button.disabled = false;
    }
  }

  document.getElementById("practiceSetForm").addEventListener("submit", function (event) {
    event.preventDefault();
    saveSet();
  });
  document.getElementById("cancelSetEdit").addEventListener("click", resetSetForm);
  document.getElementById("cancelPracticeEdit").addEventListener("click", resetQuestionForm);

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    hideNotes();
    showFormError("");

    var button = document.getElementById("savePracticeQuestion");
    button.disabled = true;
    try {
      var editing = editingId !== null;
      var result = await send(editing ? "PUT" : "POST", editing ? API + "/" + editingId : API, {
        title: document.getElementById("qTitle").value,
        topic: document.getElementById("qTopic").value,
        difficulty: document.getElementById("qDifficulty").value,
        points: Number(document.getElementById("qPoints").value),
        statement: document.getElementById("qStatement").value,
        starter_code: document.getElementById("qStarter").value,
        tests: readTests()
      });
      if (!result) return;
      if (!result.ok) throw new Error(messageFrom(result.body, "Could not save the practice question."));
      resetQuestionForm();
      showNote(formSuccess, editing ? "Practice question saved." : "Practice question saved to the bank.");
      await loadQuestions();
      if (editing) await loadSets();
    } catch (err) {
      showFormError(err.message);
    } finally {
      button.disabled = false;
    }
  });

  document.getElementById("addPracticeTest").addEventListener("click", function () {
    var row = addTestRow();
    row.querySelector("textarea").focus();
  });
  addTestRow();
  renderChosen();
  loadQuestions();
  loadClasses();
  loadSets();
})();
