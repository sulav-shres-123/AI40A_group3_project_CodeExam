// US-35 hint assistant: the "Get a hint" panel in practice, practice sets and homework.
// It is never loaded on the exam page. It reads the current question, code and run output
// from window.CodeExamPractice (exam_workspace.js) and asks POST /api/ai/hint.
// Hints are shown with textContent only, so nothing in a hint can run as HTML.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const panel = $("aiHintPanel");
  if (!panel) return;

  const askButton = $("aiHintAsk");
  const messageBox = $("aiHintMessage");
  const statusLine = $("aiHintStatus");
  const leftBadge = $("aiHintLeft");
  const list = $("aiHintList");
  const consentBox = $("aiHintConsent");

  const ASK_LABEL = "Get a hint";
  const STALE_CHECK_MS = 1500;
  const MESSAGES = {
    loading: "Thinking about your code…",
    notReady: "The editor is still loading. Try again in a moment.",
    noQuestion: "Open a question first, then ask for a hint.",
    offline: "Couldn't reach CodeExam. Check your connection and try again.",
    loggedOut: "Your session has ended. Please log in again.",
    failed: "Something went wrong. Please try again."
  };

  const hintsByQuestion = new Map();   // question id -> [{ hint, code, version, number }]
  let busy = false;
  let pausedUntil = 0;                 // after a 429, asking waits until this time
  let pauseTimer = null;

  function context() {
    const api = window.CodeExamPractice;
    return api && typeof api.context === "function" ? api.context() : null;
  }

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  // Loading shows a skeleton; every other status is a small alert in the mockup's tones.
  const STATUS_TONES = { warn: "alert-warn", error: "alert-err", ok: "alert-ok", loading: "alert-info" };
  const skeleton = $("aiHintSkeleton");
  const gapLine = $("aiHintGap");   // motion.js draws a python stopped at a gap here while a hint has failed

  function setStatus(text, kind) {
    statusLine.textContent = text || "";
    statusLine.hidden = !text;
    statusLine.className = "ai-hint-status" + (kind ? " is-" + kind : "")
      + (text && STATUS_TONES[kind] ? " alert " + STATUS_TONES[kind] : "");
    if (skeleton) skeleton.hidden = kind !== "loading";
    if (gapLine) gapLine.hidden = !(text && kind === "error");
  }

  function setHintsLeft(count) {
    if (typeof count !== "number") return;
    leftBadge.textContent = count === 1 ? "1 hint left" : count + " hints left";
    leftBadge.hidden = false;
  }

  function syncButton() {
    const paused = Date.now() < pausedUntil;
    const consentGiven = consentBox ? consentBox.checked : false;
    askButton.disabled = busy || paused || !consentGiven;
    askButton.textContent = busy ? "Getting a hint…" : ASK_LABEL;
  }

  function pauseFor(seconds) {
    if (!seconds) return;
    pausedUntil = Date.now() + seconds * 1000;
    clearTimeout(pauseTimer);
    pauseTimer = setTimeout(() => {
      pausedUntil = 0;
      syncButton();
      setStatus("You can ask for another hint now.", "ok");
    }, seconds * 1000);
    syncButton();
  }

  function timeText(iso) {
    // Server times are UTC without a zone; show them in the student's local time.
    const when = iso ? new Date(/Z|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z") : null;
    if (!when || isNaN(when.getTime())) return "";
    return when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }

  function versionText(version) {
    const lines = Number(version && version.lines) || 0;
    const at = timeText(version && version.asked_at);
    const size = lines === 1 ? "1 line" : lines + " lines";
    return "About your code" + (at ? " at " + at : "") + " (" + size + ")";
  }

  function renderHints() {
    const now = context();
    const hints = (now && hintsByQuestion.get(now.questionId)) || [];
    list.textContent = "";
    hints.slice().reverse().forEach((item) => {
      const entry = document.createElement("li");
      entry.className = "ai-hint-item hint-out";

      const meta = document.createElement("p");
      meta.className = "ai-hint-meta";
      const label = document.createElement("b");
      label.textContent = "Hint " + item.number;
      meta.append(label, document.createTextNode(", " + versionText(item.version)));

      const text = document.createElement("p");
      text.className = "ai-hint-text";
      text.textContent = item.hint;

      const stale = document.createElement("p");
      stale.className = "ai-hint-stale";
      stale.textContent = "Your code has changed since this hint.";
      stale.hidden = !now || now.code === item.code;

      entry.append(meta, text, stale);
      entry.dataset.code = item.code;
      list.append(entry);
    });
    list.hidden = hints.length === 0;
  }

  // Mark hints whose code no longer matches the editor (cheap: compares strings only).
  function refreshStale() {
    const now = context();
    if (!now || list.hidden) return;
    list.querySelectorAll(".ai-hint-item").forEach((entry) => {
      const stale = entry.querySelector(".ai-hint-stale");
      if (stale) stale.hidden = entry.dataset.code === now.code;
    });
  }

  async function readJson(response) {
    try {
      return await response.json();
    } catch (err) {
      return {};
    }
  }

  async function askForHint() {
    if (busy || Date.now() < pausedUntil) return;
    const now = context();
    if (!now) { setStatus(MESSAGES.notReady, "warn"); return; }
    if (!now.questionId) { setStatus(MESSAGES.noQuestion, "warn"); return; }

    const sentCode = now.code;
    if (!consentBox || !consentBox.checked) {
      setStatus("Tick the consent box before sending code to the outside AI service.", "warn");
      consentBox?.focus();
      return;
    }

    const body = {
      question_id: now.questionId,
      code: sentCode,
      run_output: now.runOutput || "",
      message: messageBox.value.trim(),
      ai_transfer_consent: true
    };
    if (now.homeworkId) body.homework_id = now.homeworkId;

    busy = true;
    syncButton();
    setStatus(MESSAGES.loading, "loading");
    let response;
    try {
      response = await fetch("/api/ai/hint", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
        body: JSON.stringify(body)
      });
    } catch (err) {
      busy = false;
      syncButton();
      setStatus(MESSAGES.offline, "error");
      return;
    }
    const data = await readJson(response);
    busy = false;

    if (response.ok) {
      const hints = hintsByQuestion.get(body.question_id) || [];
      hints.push({ hint: data.hint || "", code: sentCode, version: data.code_version,
                   number: hints.length + 1 });
      hintsByQuestion.set(body.question_id, hints);
      messageBox.value = "";
      setHintsLeft(data.hints_left);
      setStatus("", "");
      renderHints();
    } else {
      const retry = Number(response.headers.get("Retry-After")) || 0;
      if (response.status === 401) setStatus(MESSAGES.loggedOut, "error");
      else setStatus(data.message || MESSAGES.failed,
                     response.status === 429 || response.status === 503 ? "warn" : "error");
      if (response.status === 429) {
        setHintsLeft(0);
        pauseFor(retry);
      } else if (response.status === 503 && retry) {
        pauseFor(retry);
      }
    }
    syncButton();
  }

  askButton.addEventListener("click", askForHint);
  consentBox?.addEventListener("change", syncButton);
  messageBox.addEventListener("keydown", (event) => {
    // Ctrl/Cmd+Enter in the question box asks, like Run code does in the editor.
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      askForHint();
    }
  });
  document.addEventListener("codeexam:question-change", () => {
    renderHints();
    if (!busy && Date.now() >= pausedUntil) setStatus("", "");
  });
  setInterval(refreshStale, STALE_CHECK_MS);
  list.hidden = true;
  syncButton();
})();
