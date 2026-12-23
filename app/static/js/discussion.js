/* US-34: class discussion board. Posts are polled without a reload and every server
   value is written with textContent, never raw markup. */
(function () {
  "use strict";

  var DEFAULT_BLOCKED = "Discussion is not available during an active exam.";

  var board = document.getElementById("discussionBoard");
  if (!board) return;

  var classSelect = document.getElementById("discussionClassSelect");
  var form = document.getElementById("discussionForm");
  var bodyInput = document.getElementById("discussionBody");
  var questionSelect = document.getElementById("discussionQuestion");
  var submitButton = document.getElementById("discussionSubmit");
  var formError = document.getElementById("discussionFormError");
  var formSuccess = document.getElementById("discussionFormSuccess");
  var loading = document.getElementById("discussionLoading");
  var errorBox = document.getElementById("discussionError");
  var empty = document.getElementById("discussionEmpty");
  var startPost = document.getElementById("discussionStartPost");
  if (startPost) {
    startPost.addEventListener("click", function () {
      var body = document.getElementById("discussionBody");
      if (body) { body.scrollIntoView({ behavior: "smooth", block: "center" }); body.focus(); }
    });
  }
  var list = document.getElementById("discussionPosts");
  var blockedBox = document.getElementById("discussionBlocked");
  var pollStatus = document.getElementById("discussionPollStatus");
  var pollSeconds = parseInt(board.getAttribute("data-poll-seconds"), 10) || 5;
  var lastSignature = "";
  var pollTimer = null;

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }

  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function apiUrl() {
    return "/api/classes/" + encodeURIComponent(classSelect.value) + "/discussion";
  }

  function parse(response) {
    if (response.status === 401) {
      location.href = "/login?next=" + encodeURIComponent(location.pathname);
      return null;
    }
    return response.json().catch(function () { return {}; }).then(function (body) {
      if (!response.ok) {
        var error = new Error(body.message || "Could not reach the discussion board.");
        error.status = response.status;
        error.fields = body.fields || {};
        throw error;
      }
      return body;
    });
  }

  function formatTime(iso) {
    if (!iso) return "";
    var date = new Date(iso);
    if (isNaN(date.getTime())) return iso;
    return date.toLocaleString();
  }

  function showBlocked(message) {
    form.hidden = true;
    loading.hidden = true;
    errorBox.hidden = true;
    empty.hidden = true;
    list.replaceChildren();
    blockedBox.textContent = message || DEFAULT_BLOCKED;
    blockedBox.hidden = false;
    pollStatus.textContent = "Paused during exam.";
  }

  function hideBlocked() {
    blockedBox.hidden = true;
    blockedBox.textContent = "";
    form.hidden = false;
    pollStatus.textContent = "New posts appear automatically.";
  }

  function refreshQuestionOptions(questions) {
    var previous = questionSelect.value;
    var fragment = document.createDocumentFragment();
    var none = element("option", null, "No question tag");
    none.value = "";
    fragment.appendChild(none);
    var found = false;
    (questions || []).forEach(function (question) {
      var option = element("option", null, question.title);
      option.value = String(question.id);
      if (option.value === previous) found = true;
      fragment.appendChild(option);
    });
    questionSelect.replaceChildren(fragment);
    questionSelect.value = found ? previous : "";
  }

  function renderPosts(posts) {
    var signature = JSON.stringify(posts);
    if (signature === lastSignature) return;
    lastSignature = signature;
    list.replaceChildren();
    empty.hidden = posts.length > 0;
    if (!posts.length) return;

    var fragment = document.createDocumentFragment();
    posts.forEach(function (post) {
      var article = element("article", "discussion-post");
      article.setAttribute("data-post-id", String(post.id));

      var head = element("div", "discussion-post-head");
      head.appendChild(element("strong", "discussion-author", post.author || "Unknown"));
      var time = element("time", "discussion-time", formatTime(post.created_at));
      if (post.created_at) time.setAttribute("datetime", post.created_at);
      head.appendChild(time);
      article.appendChild(head);

      if (post.question_id) {
        var tag = element("p", "discussion-tag");
        tag.appendChild(element("span", "discussion-tag-label", "Question: "));
        tag.appendChild(element("span", null, post.question_title || ("#" + post.question_id)));
        article.appendChild(tag);
      }

      article.appendChild(element("p", "discussion-post-body", post.body));
      fragment.appendChild(article);
    });
    list.appendChild(fragment);
  }

  function load(silent) {
    if (!classSelect.value) return;
    if (!silent) {
      loading.hidden = false;
      errorBox.hidden = true;
      empty.hidden = true;
    }
    fetch(apiUrl(), {
      headers: { "Accept": "application/json" },
      credentials: "same-origin"
    }).then(parse).then(function (body) {
      if (!body) return;
      loading.hidden = true;
      errorBox.hidden = true;
      hideBlocked();
      refreshQuestionOptions(body.questions || []);
      renderPosts(body.posts || []);
    }).catch(function (err) {
      if (err.status === 401) return;
      if (err.status === 403) {
        showBlocked(err.message);
        return;
      }
      loading.hidden = true;
      errorBox.hidden = false;
      errorBox.textContent = err.message || "Could not load the discussion board.";
    });
  }

  function postMessage(event) {
    event.preventDefault();
    formError.hidden = true;
    formSuccess.hidden = true;
    var body = bodyInput.value.trim();
    if (!body) {
      formError.textContent = "Write a message first.";
      formError.hidden = false;
      return;
    }
    var questionValue = questionSelect.value;
    var questionId = questionValue ? Number(questionValue) : null;
    submitButton.disabled = true;

    fetch(apiUrl(), {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken()
      },
      body: JSON.stringify({ body: body, question_id: questionId })
    }).then(parse).then(function (post) {
      if (!post) return;
      bodyInput.value = "";
      questionSelect.value = "";
      lastSignature = "";
      formSuccess.textContent = "Posted.";
      formSuccess.hidden = false;
      load(true);
    }).catch(function (err) {
      if (err.status === 401) return;
      if (err.status === 403) {
        showBlocked(err.message);
        return;
      }
      formError.textContent = (err.fields && err.fields.body) || err.message ||
        "Could not post your message.";
      formError.hidden = false;
    }).then(function () {
      submitButton.disabled = false;
    });
  }

  classSelect.addEventListener("change", function () {
    lastSignature = "";
    list.replaceChildren();
    errorBox.hidden = true;
    empty.hidden = true;
    load(false);
  });
  form.addEventListener("submit", postMessage);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden && !form.hidden) load(true);
  });

  load(false);
  pollTimer = setInterval(function () {
    if (!document.hidden) load(true);
  }, pollSeconds * 1000);
})();
