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

  // "Wed 23 Dec, 10:12" in the viewer's own time zone (the API sends naive UTC)
  function formatTime(iso) {
    if (!iso) return "";
    var date = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + "Z");
    if (isNaN(date.getTime())) return iso;
    if (window.CodeExamLocalTime) return window.CodeExamLocalTime.format(date, true);
    return date.toLocaleString();
  }

  function initials(name) {
    var parts = String(name || "").trim().split(/\s+/).filter(Boolean);
    if (!parts.length) return "?";
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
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
    var none = element("option", null, "No question");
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
      var article = element("article", "post");
      article.setAttribute("data-post-id", String(post.id));

      var head = element("div", "post-head");
      var avatar = element("span", "avatar", initials(post.author));
      avatar.setAttribute("aria-hidden", "true");
      head.appendChild(avatar);
      head.appendChild(element("strong", null, post.author || "Unknown"));
      if (post.author_role === "teacher") head.appendChild(element("span", "tag tag-info", "Teacher"));
      var time = element("time", null, formatTime(post.created_at));
      if (post.created_at) time.setAttribute("datetime", post.created_at);
      head.appendChild(time);
      if (post.question_id) {
        var tag = element("span", "tag", post.question_title || ("Question " + post.question_id));
        tag.setAttribute("aria-label", "Tagged question: " + (post.question_title || post.question_id));
        head.appendChild(tag);
      }
      article.appendChild(head);

      article.appendChild(element("p", "post-body", post.body));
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
