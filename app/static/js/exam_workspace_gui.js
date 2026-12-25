// Exam workspace GUI layer: top tabs, question marks/flags, progress and shortcuts.
// Pure UI state on top of exam_workspace.js; it never touches save, run, poll or submit.
(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const root = $("workspaceRoot");
  if (!root) return;

  const storageScope = root.dataset.sessionId || root.dataset.homeworkId
    || root.dataset.practiceSetId || root.dataset.questionId || "demo";
  const STORAGE_KEY = "codeexam:marked:" + storageScope;
  const CATEGORY_KEY = "codeexam:category:" + storageScope;
  const marks = new Set(loadMarks());
  const manualCategories = new Map(loadManualCategories());
  const STATUS_FILTER_MAP = { all: "all", open: "incomplete", done: "completed" };
  let lastSubmitted = 0;
  let lastTotal = 0;
  let syncQueued = false;

  const topFlag = $("topFlag");
  const questionList = $("questionList");
  const currentLabel = $("currentQuestionLabel");
  const filterInput = $("questionFilter");
  const shortcutsModal = $("shortcutsModal");
  const consoleEl = $("console");
  const consoleResizer = $("consoleResizer");
  const questionIndex = $("questionIndex");
  const timerEl = $("examTimer");
  const categoryStrip = $("questionCategory");
  const filterGroup = document.querySelector(".question-filter-status");
  const markedFilterBtn = document.querySelector('[data-gui-filter="marked"]');
  const COLLAPSED_KEY = "codeexam.consoleCollapsed";
  const questionCache = new Map();
  let fitQueued = false;
  let activeFilter = "all";
  let lastSeenCurrent = null;
  let lastFocusBeforeModal = null;
  let timerFallbackStarted = false;

  forceConsoleOpen();

  function loadMarks() {
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? parsed.map(Number).filter(Number.isFinite) : [];
    } catch (err) {
      return [];
    }
  }

  function saveMarks() {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(Array.from(marks)));
    } catch (err) {
      // Storage can be blocked in private mode; marks still work for this page.
    }
  }

  function loadManualCategories() {
    try {
      const raw = window.localStorage.getItem(CATEGORY_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      if (!parsed || typeof parsed !== "object") return [];
      return Object.keys(parsed)
        .map((key) => [Number(key), parsed[key]])
        .filter(([number, value]) => Number.isInteger(number) && number > 0
          && (value === "completed" || value === "incomplete"));
    } catch (err) {
      return [];
    }
  }

  function saveManualCategories() {
    const out = {};
    manualCategories.forEach((value, key) => { out[key] = value; });
    try {
      window.localStorage.setItem(CATEGORY_KEY, JSON.stringify(out));
    } catch (err) {
      // Private mode: manual categories still apply for this page.
    }
  }

  function workflowCategoryFor(number) {
    const info = questionCache.get(number) || {};
    // in an exam every answer is submitted together at the end, so a question counts once it
    // has an answer (saved as the student types); practice and homework count submitted ones
    if (root && root.dataset.mode === "exam") {
      return info.status === "in-progress" || info.status === "submitted" ? "completed" : "incomplete";
    }
    return info.status === "submitted" ? "completed" : "incomplete";
  }

  function categoryFor(number) {
    return manualCategories.get(number) || workflowCategoryFor(number);
  }

  function matchesCategoryFilter(number, filter) {
    if (filter === "all") return true;
    if (filter === "marked") return marks.has(number);
    if (filter === "completed") return categoryFor(number) === "completed";
    if (filter === "incomplete") return categoryFor(number) === "incomplete";
    return true;
  }

  function marksLabel(text) {
    return String(text || "").replace(/\bpts\b/gi, "points");
  }

  function formatClock(totalSeconds) {
    const safe = Math.max(0, totalSeconds);
    const hours = Math.floor(safe / 3600);
    const minutes = Math.floor((safe % 3600) / 60);
    const seconds = safe % 60;
    const mm = String(minutes).padStart(2, "0");
    const ss = String(seconds).padStart(2, "0");
    return hours ? hours + ":" + mm + ":" + ss : mm + ":" + ss;
  }

  function startTimerFallback() {
    if (!timerEl || timerFallbackStarted) return;
    timerFallbackStarted = true;
    let remaining = clockSeconds(timerEl.textContent);
    if (remaining === null) return;
    let lastText = timerEl.textContent;
    window.setInterval(() => {
      const currentText = timerEl.textContent;
      if (currentText !== lastText) {
        // The workflow timer is ticking for a real session; follow it, never double-count.
        const observed = clockSeconds(currentText);
        if (observed !== null) remaining = observed;
        lastText = currentText;
        return;
      }
      if (remaining <= 0) return;
      remaining -= 1;
      const nextText = formatClock(remaining);
      timerEl.textContent = nextText;
      lastText = nextText;
      syncTimerVisual();
    }, 1000);
  }

  function getTotalQuestions() {
    const countText = $("questionCount") ? $("questionCount").textContent : "";
    const ofMatch = countText.match(/of\s+(\d+)/i);
    if (ofMatch) return Number(ofMatch[1]);
    const plain = Number(countText);
    if (plain) return plain;
    return questionList ? questionList.querySelectorAll(".question-item").length : 0;
  }

  function isFiltered() {
    const countText = $("questionCount") ? $("questionCount").textContent : "";
    return /of/i.test(countText);
  }

  function getCurrentNumber() {
    const current = questionList && questionList.querySelector(".question-item.is-current");
    if (current && current.dataset.question) return Number(current.dataset.question);
    const label = currentLabel ? currentLabel.textContent : "";
    const match = label.match(/(?:Question|Q)\s*(\d+)/i);
    return match ? Number(match[1]) : 1;
  }

  function syncCategoryStrip() {
    if (!categoryStrip) return;
    const number = getCurrentNumber();
    const completed = categoryFor(number) === "completed";
    const marked = marks.has(number);
    categoryStrip.querySelectorAll("[data-q-category]").forEach((chip) => {
      const category = chip.dataset.qCategory;
      const on = category === "marked" ? marked
        : category === "completed" ? completed : !completed;
      chip.classList.toggle("is-on", on);
      chip.setAttribute("aria-pressed", String(on));
    });
  }

  function updateFilterButtons() {
    document.querySelectorAll("[data-status-filter]").forEach((button) => {
      const filter = STATUS_FILTER_MAP[button.dataset.statusFilter] || "all";
      const on = activeFilter === filter;
      button.classList.toggle("is-active", on);
      button.setAttribute("aria-pressed", String(on));
    });
    if (markedFilterBtn) {
      const on = activeFilter === "marked";
      markedFilterBtn.classList.toggle("is-active", on);
      markedFilterBtn.setAttribute("aria-pressed", String(on));
    }
  }

  function applyCategoryFilter() {
    if (!questionList) return;
    let visible = 0;
    const items = questionList.querySelectorAll(".question-item");
    items.forEach((item) => {
      const show = matchesCategoryFilter(Number(item.dataset.question), activeFilter);
      if (item.hidden === show) item.hidden = !show;
      if (show) visible += 1;
    });
    const total = getTotalQuestions();
    const query = filterInput ? filterInput.value.trim() : "";
    if (activeFilter !== "all" || query) {
      if ($("questionCount")) $("questionCount").textContent = visible + " of " + total;
    } else if ($("questionCount")) {
      $("questionCount").textContent = String(total);
    }
    if ($("questionEmpty")) {
      if (visible === 0 && (activeFilter !== "all" || query)) $("questionEmpty").hidden = false;
      else if (visible > 0) $("questionEmpty").hidden = true;
    }
    updateFilterButtons();
  }

  function cacheQuestions() {
    if (!questionList) return;
    questionList.querySelectorAll(".question-item").forEach((item) => {
      const number = Number(item.dataset.question);
      if (!Number.isFinite(number) || !number) return;
      const statusEl = item.querySelector(".question-status");
      const token = statusEl
        ? Array.from(statusEl.classList).find((cls) => cls.startsWith("status-"))
        : "";
      const status = token ? token.slice(7) : "not-started";
      const previous = questionCache.get(number);
      if (previous && previous.status !== "submitted" && status === "submitted"
          && manualCategories.has(number)) {
        manualCategories.delete(number);
        saveManualCategories();
      }
      questionCache.set(number, {
        title: (item.querySelector(".question-title") || {}).textContent || "",
        points: marksLabel((item.querySelector(".question-points") || {}).textContent || ""),
        status
      });
    });
  }

  function renderIndex() {
    const total = Math.max(getTotalQuestions(), questionCache.size);
    const current = getCurrentNumber();
    let done = 0;
    let marked = 0;

    if (questionIndex) {
      const hadFocus = questionIndex.contains(document.activeElement);
      // in an exam the index is the right-hand rail: one row per question with its title and state
      const rail = questionIndex.classList.contains("q-rail");
      const fragment = document.createDocumentFragment();
      for (let number = 1; number <= total; number += 1) {
        const info = questionCache.get(number) || {};
        const status = info.status || "not-started";
        const isDone = categoryFor(number) === "completed";
        const isMarked = marks.has(number);
        if (isDone) done += 1;
        if (isMarked) marked += 1;

        const button = make("button", rail ? "q-row qindex-item" : "qbtn qindex-item");
        button.type = "button";
        button.dataset.qIndex = String(number);
        if (rail) {
          button.classList.add(isDone ? "is-done" : status === "in-progress" ? "is-saved" : "is-open");
          if (isMarked) button.classList.add("is-flagged");
          button.append(make("span", "q-num", String(number)));
          button.append(make("span", "q-name", info.title || "Question " + number));
          const state = make("span", "q-state" + (isMarked ? " is-flag" : ""));
          if (isMarked) {
            const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
            svg.setAttribute("class", "icon");
            svg.setAttribute("aria-hidden", "true");
            const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
            use.setAttribute("href", "#i-flag");
            svg.append(use);
            state.append(svg);
          }
          const examMode = root && root.dataset.mode === "exam";
          state.append(document.createTextNode(isMarked ? "Marked"
            : !examMode ? (isDone ? "Done" : status === "in-progress" ? "Saved, not done" : "Not started")
            : status === "submitted" ? "Submitted" : isDone ? "Answered" : "Not started"));
          button.append(state);
        } else {
          button.textContent = String(number);
          button.classList.add(
            isDone ? "done" : status === "in-progress" ? "saved" : "is-open");
        }
        if (isMarked && !rail) {
          button.classList.add("is-marked");
          const badge = make("span", "badge");
          const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
          svg.setAttribute("class", "icon");
          svg.setAttribute("aria-hidden", "true");
          const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
          use.setAttribute("href", "#i-flag");
          svg.append(use);
          badge.append(svg);
          button.append(badge);
        }
        if (number === current) {
          button.classList.add("is-current");
          button.setAttribute("aria-current", "true");
        }
        const parts = ["Q" + number];
        if (info.title) parts.push(info.title);
        parts.push(isDone ? (root.dataset.mode === "exam" ? (status === "submitted" ? "Submitted" : "Answered") : "Done")
          : status === "in-progress" ? (root.dataset.mode === "exam" ? "Saved, not submitted" : "Saved, not done") : "Not started");
        if (info.points) parts.push(info.points.trim());
        if (isMarked) parts.push("Marked");
        button.title = parts.join(", ");
        button.setAttribute("aria-label", parts.join(", "));
        if (rail) {
          const item = make("li");
          item.append(button);
          fragment.append(item);
        } else {
          fragment.append(button);
        }
      }
      questionIndex.replaceChildren(fragment);
      questionIndex.hidden = total === 0;
      if (hadFocus) {
        const focused = questionIndex.querySelector(".qindex-item.is-current")
          || questionIndex.querySelector(".qindex-item");
        if (focused) focused.focus();
      }
    }

    if ($("legendDone")) $("legendDone").textContent = String(done);
    if ($("legendPending")) $("legendPending").textContent = String(Math.max(0, total - done));
    if ($("legendMarked")) $("legendMarked").textContent = String(marked);
  }

  function jumpToIndex(number) {
    if (!Number.isFinite(number) || !number) return;
    if (activeFilter !== "all" && matchesCategoryFilter(number, activeFilter) && questionList) {
      const visibleTarget = questionList.querySelector(
        '.question-item[data-question="' + number + '"]');
      if (visibleTarget) {
        visibleTarget.click();
        return;
      }
    }
    clearSidebarFilters();
    const target = questionList && questionList.querySelector(
      '.question-item[data-question="' + number + '"]');
    if (target) target.click();
  }

  function clockSeconds(text) {
    const parts = String(text || "").trim().split(":").map(Number);
    if (parts.length < 2 || parts.some((value) => !Number.isFinite(value))) return null;
    return parts.reduce((seconds, value) => seconds * 60 + value, 0);
  }

  function syncTimerVisual() {
    if (!timerEl) return;
    const card = timerEl.closest(".timer");
    if (!card) return;
    const seconds = clockSeconds(timerEl.textContent);
    const low = seconds !== null && seconds <= 600;
    const critical = seconds !== null && seconds <= 60;
    card.classList.toggle("is-low", low);
    card.classList.toggle("is-critical", critical);
    card.classList.toggle("warn", low);
    card.classList.toggle("crit", critical);
  }

  function forceConsoleOpen() {
    if (!consoleEl) return;
    if (consoleEl.classList.contains("is-collapsed")) consoleEl.classList.remove("is-collapsed");
    if (consoleEl.hidden) consoleEl.hidden = false;
    if (consoleEl.style.display === "none") consoleEl.style.display = "";
    const grid = consoleEl.closest(".ws-body");
    if (grid) grid.classList.remove("res-collapsed");
    const rawHeight = grid ? parseFloat(grid.style.getPropertyValue("--console-height")) : NaN;
    if (Number.isFinite(rawHeight) && rawHeight < 96) {
      grid.style.setProperty("--console-height", "96px");
    }
    const body = $("consoleBody");
    if (body) {
      if (body.hidden) body.hidden = false;
      if (body.style.display === "none") body.style.display = "";
    }
    try {
      if (window.localStorage.getItem(COLLAPSED_KEY) !== "0") {
        window.localStorage.setItem(COLLAPSED_KEY, "0");
      }
    } catch (err) {
      // Private mode: the class removal above still keeps the console open.
    }
  }

  function setConsoleHeight(px) {
    const grid = consoleEl && consoleEl.closest(".ws-body");
    if (!grid) return;
    grid.style.setProperty("--console-height", Math.max(96, Math.round(px)) + "px");
    grid.classList.add("has-console-height");
  }

  function resetConsoleSize() {
    forceConsoleOpen();
    const grid = consoleEl && consoleEl.closest(".ws-body");
    if (!grid) return;
    grid.style.removeProperty("--console-height");
    grid.classList.remove("has-console-height");
    try { window.localStorage.removeItem("codeexam.consoleHeight"); } catch (err) { /* private mode */ }
  }

  function fitConsole() {
    fitQueued = false;
    if (!consoleEl) return;
    forceConsoleOpen();
    const grid = consoleEl.closest(".ws-body");
    if (!grid || grid.clientHeight < 40 || !grid.classList.contains("has-console-height")) return;
    // The editor row never shrinks below 140px; the results row never below 96px.
    const max = Math.max(96, Math.floor(grid.clientHeight - 140));
    const height = consoleEl.getBoundingClientRect().height;
    if (!height) return;
    if (height > max + 1 || height < 96) setConsoleHeight(max);
  }

  function scheduleConsoleFit() {
    if (fitQueued) return;
    fitQueued = true;
    window.requestAnimationFrame(fitConsole);
  }

  function wireConsoleGuard() {
    forceConsoleOpen();
    const body = $("consoleBody");
    if (typeof MutationObserver === "function") {
      if (consoleEl) {
        new MutationObserver(forceConsoleOpen).observe(
          consoleEl, { attributes: true, attributeFilter: ["class", "style", "hidden"] });
      }
      if (body) {
        new MutationObserver(forceConsoleOpen).observe(
          body, { attributes: true, attributeFilter: ["class", "style", "hidden"] });
      }
    }
    if (consoleResizer) {
      // Double-click and Enter used to collapse the console. Keep a useful action
      // instead: restore a comfortable size, and never hide Result/Console.
      consoleResizer.addEventListener("dblclick", (event) => {
        event.preventDefault();
        event.stopImmediatePropagation();
        resetConsoleSize();
      }, true);
      consoleResizer.addEventListener("keydown", (event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        event.stopImmediatePropagation();
        resetConsoleSize();
      }, true);
    }
    const pane = consoleEl && consoleEl.closest(".ws-body");
    if (pane && typeof ResizeObserver === "function") {
      new ResizeObserver(scheduleConsoleFit).observe(pane);
    }
    window.addEventListener("resize", scheduleConsoleFit);
    scheduleConsoleFit();
  }

  function applyPressed(button, marked, onTitle, offTitle) {
    if (!button) return;
    button.classList.toggle("is-on", marked);
    button.setAttribute("aria-pressed", String(marked));
    if (onTitle && offTitle) button.title = marked ? onTitle : offTitle;
  }

  function syncMarkButtons() {
    const marked = marks.has(getCurrentNumber());
    const onTitle = "Marked for review. Select to remove the mark.";
    const offTitle = "Mark this question for review";
    applyPressed(topFlag, marked, onTitle, offTitle);
    const label = topFlag && topFlag.querySelector("span");
    if (label) label.textContent = marked ? "Marked for review" : "Mark for review";
  }

  function syncEditorNav() {
    const labelNode = $("currentQuestionLabel");
    const titleNode = $("currentQuestionTitle");
    const navLabel = $("editorNavLabel");
    const navTitle = $("editorNavTitle");
    if (navLabel && labelNode && !/^Q\d/.test(navLabel.textContent)) {
      const text = labelNode.textContent.trim();
      if (text && navLabel.textContent !== text) navLabel.textContent = text;
    }
    if (navTitle && titleNode) {
      const text = titleNode.textContent.trim();
      if (text && navTitle.textContent !== text) navTitle.textContent = text;
    }
  }

  function decorateQuestions() {
    if (!questionList) return;
    questionList.querySelectorAll(".question-item").forEach((item) => {
      const number = Number(item.dataset.question);
      const marked = marks.has(number);
      const completed = categoryFor(number) === "completed";
      item.classList.toggle("is-marked", marked);
      const pointsEl = item.querySelector(".question-points");
      if (pointsEl) {
        const label = marksLabel(pointsEl.textContent);
        if (pointsEl.textContent !== label) pointsEl.textContent = label;
      }
      const statusEl = item.querySelector(".question-status");
      if (statusEl) {
        statusEl.classList.toggle("is-completed", completed);
        statusEl.classList.toggle("is-incomplete", !completed);
        const label = completed ? "Completed" : "Incomplete";
        if (statusEl.textContent !== label) statusEl.textContent = label;
      }
      const existing = item.querySelector(".question-mark");
      if (marked && !existing) {
        const badge = document.createElement("span");
        badge.className = "question-mark";
        badge.textContent = "Marked";
        item.append(badge);
      } else if (!marked && existing) {
        existing.remove();
      }
    });
  }

  function applyMarksWording() {
    ["totalPoints", "currentQuestionPoints", "problemBadge"].forEach((id) => {
      const node = $(id);
      if (node && /\bpts\b/i.test(node.textContent)) {
        node.textContent = marksLabel(node.textContent);
      }
    });
  }

  function countMarked(total) {
    let count = 0;
    marks.forEach((number) => { if (number >= 1 && number <= total) count += 1; });
    return count;
  }

  function updateProgress() {
    const bar = $("questionProgressBar");
    const text = $("questionProgressText");
    if (!bar || !text) return;

    const total = getTotalQuestions();
    if (total) lastTotal = total;
    const effectiveTotal = lastTotal || total;
    if (!effectiveTotal) return;
    let completed = 0;
    for (let number = 1; number <= effectiveTotal; number += 1) {
      if (categoryFor(number) === "completed") completed += 1;
    }
    lastSubmitted = completed;
    const pct = Math.round((completed / effectiveTotal) * 100);
    bar.style.setProperty("--v", Math.max(0, Math.min(100, pct)) + "%");
    text.textContent = completed + " of " + effectiveTotal;
    bar.parentElement.classList.toggle("is-complete", completed >= effectiveTotal);
  }

  function syncMarkedSummary() {
    const total = getTotalQuestions();
    if ($("subMarkedCount")) $("subMarkedCount").textContent = String(countMarked(total || lastTotal));
  }

  function make(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function clearSidebarFilters() {
    activeFilter = "all";
    if (filterInput && filterInput.value) {
      filterInput.value = "";
      filterInput.dispatchEvent(new Event("input", { bubbles: true }));
    }
    applyCategoryFilter();
  }

  function renderSubmissionsView() {
    if (questionList && isFiltered()) clearSidebarFilters();

    if ($("subAttempts")) $("subAttempts").textContent = $("attemptCount") ? $("attemptCount").textContent : "0";
    if ($("subLastStatus")) $("subLastStatus").textContent = $("lastStatus") ? $("lastStatus").textContent.trim() : "—";
    if ($("subLastScore")) $("subLastScore").textContent = $("lastScore") ? $("lastScore").textContent.trim() : "–";
    syncMarkedSummary();

    const holder = $("submissionsTable");
    const empty = $("submissionsEmpty");
    if (!holder) return;
    holder.replaceChildren();

    const items = questionList ? Array.from(questionList.querySelectorAll(".question-item")) : [];
    if (!items.length) {
      if (empty) empty.hidden = false;
      return;
    }
    if (empty) empty.hidden = true;

    items.forEach((item) => {
      const number = Number(item.dataset.question);
      const marked = marks.has(number);
      const completed = categoryFor(number) === "completed";
      const row = make("button", "sub-row");
      row.type = "button";
      row.dataset.subQuestion = String(number);

      row.append(make("span", "sub-num", String(number)));
      const title = item.querySelector(".question-title");
      row.append(make("span", "sub-title", title ? title.textContent : "Question " + number));

      row.append(make("span", "sub-status " + (completed ? "is-completed" : "is-incomplete"),
        completed ? "Completed" : "Incomplete"));

      const pointsEl = item.querySelector(".question-points");
      row.append(make("span", "sub-points", marksLabel(pointsEl ? pointsEl.textContent : "")));
      row.append(make("span", "sub-mark" + (marked ? " is-on" : ""), marked ? "Marked" : "—"));

      row.addEventListener("click", () => {
        setView("problems");
        const target = questionList && questionList.querySelector(
          '.question-item[data-question="' + number + '"]');
        if (target) target.click();
      });
      holder.append(row);
    });

    const head = make("div", "sub-row sub-head");
    head.setAttribute("aria-hidden", "true");
    head.append(make("span", "sub-num", "#"));
    head.append(make("span", "sub-title", "Question"));
    head.append(make("span", "sub-status", "Status"));
    head.append(make("span", "sub-points", "Marks"));
    head.append(make("span", "sub-mark", "Marked"));
    holder.prepend(head);
  }

  function setView(view) {
    const shell = document.querySelector(".ws-shell");
    const subs = $("wsSubmissionsView");
    if (!shell || !subs) return;

    const showProblems = view === "problems";
    shell.hidden = !showProblems;
    subs.hidden = view !== "submissions";

    document.querySelectorAll(".ws-nav-link[data-ws-view]").forEach((link) => {
      const active = link.dataset.wsView === view;
      link.classList.toggle("is-active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });

    if (view === "submissions") renderSubmissionsView();
    if (showProblems) window.dispatchEvent(new Event("resize"));
  }

  function toggleMark() {
    const number = getCurrentNumber();
    if (!number) return;
    if (marks.has(number)) marks.delete(number);
    else marks.add(number);
    saveMarks();
    if (activeFilter === "marked" && !marks.has(number)) activeFilter = "all";
    syncAll();
  }

  function setCategory(category) {
    const number = getCurrentNumber();
    if (!number) return;
    if (category === workflowCategoryFor(number)) manualCategories.delete(number);
    else manualCategories.set(number, category);
    saveManualCategories();
    if (activeFilter !== "all" && !matchesCategoryFilter(number, activeFilter)) {
      activeFilter = "all";
    }
    syncAll();
  }

  function openShortcuts() {
    if (!shortcutsModal) return;
    lastFocusBeforeModal = document.activeElement;
    shortcutsModal.hidden = false;
    const closeBtn = shortcutsModal.querySelector("[data-shortcut-close].icon-btn");
    if (closeBtn) closeBtn.focus();
  }

  function closeShortcuts() {
    if (!shortcutsModal || shortcutsModal.hidden) return;
    shortcutsModal.hidden = true;
    if (lastFocusBeforeModal && typeof lastFocusBeforeModal.focus === "function") {
      lastFocusBeforeModal.focus();
    }
  }

  function syncAll() {
    syncQueued = false;
    cacheQuestions();
    applyMarksWording();
    const current = getCurrentNumber();
    if (activeFilter !== "all" && lastSeenCurrent !== null && current !== lastSeenCurrent
        && !matchesCategoryFilter(current, activeFilter)) {
      activeFilter = "all";
    }
    lastSeenCurrent = current;
    applyCategoryFilter();
    decorateQuestions();
    syncMarkButtons();
    syncCategoryStrip();
    syncEditorNav();
    renderIndex();
    updateProgress();
    syncTimerVisual();
    const subsVisible = $("wsSubmissionsView") && !$("wsSubmissionsView").hidden;
    if (subsVisible) renderSubmissionsView();
    else syncMarkedSummary();
    scheduleConsoleFit();
  }

  function scheduleSync() {
    if (syncQueued) return;
    syncQueued = true;
    // Microtasks still run when a background tab throttles animation frames.
    if (typeof queueMicrotask === "function") queueMicrotask(syncAll);
    else window.setTimeout(syncAll, 0);
  }

  function setPane(pane) {
    const grid = $("wsBody");
    if (!grid) return;
    grid.dataset.pane = pane;
    document.querySelectorAll("[data-pane-btn]").forEach((button) => {
      button.setAttribute("aria-selected", String(button.dataset.paneBtn === pane));
    });
    if (pane === "h" || pane === "q") setLeft(pane);
    window.dispatchEvent(new Event("resize"));
  }

  function setLeft(pane) {
    const grid = $("wsBody");
    if (!grid) return;
    grid.dataset.left = pane;
    document.querySelectorAll("[data-left-btn]").forEach((button) => {
      button.setAttribute("aria-selected", String(button.dataset.leftBtn === pane));
    });
  }

  function wireEvents() {
    if (topFlag) topFlag.addEventListener("click", toggleMark);

    document.addEventListener("click", (event) => {
      const paneBtn = event.target.closest("[data-pane-btn]");
      if (paneBtn) { setPane(paneBtn.dataset.paneBtn); return; }
      const leftBtn = event.target.closest("[data-left-btn]");
      if (leftBtn) setLeft(leftBtn.dataset.leftBtn);
    });

    document.querySelectorAll(".ws-nav-link[data-ws-view]").forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        setView(link.dataset.wsView);
      });
    });

    document.querySelectorAll('[data-ws-action="back"]').forEach((button) => {
      button.addEventListener("click", () => setView("problems"));
    });

    if (questionIndex) {
      questionIndex.addEventListener("click", (event) => {
        const button = event.target.closest("[data-q-index]");
        if (button) jumpToIndex(Number(button.dataset.qIndex));
      });
    }

    if (categoryStrip) {
      categoryStrip.addEventListener("click", (event) => {
        const chip = event.target.closest("[data-q-category]");
        if (!chip) return;
        const category = chip.dataset.qCategory;
        if (category === "marked") toggleMark();
        else if (category === "completed" || category === "incomplete") setCategory(category);
      });
    }

    if (filterGroup) {
      // Category filters are applied in the GUI layer so manual Completed/Incomplete
      // states stay in sync; the workflow's own list filter stays on All.
      filterGroup.addEventListener("click", (event) => {
        const button = event.target.closest("[data-status-filter]");
        if (!button) return;
        event.preventDefault();
        event.stopImmediatePropagation();
        activeFilter = STATUS_FILTER_MAP[button.dataset.statusFilter] || "all";
        applyCategoryFilter();
      }, true);
    }

    if (markedFilterBtn) {
      markedFilterBtn.addEventListener("click", () => {
        activeFilter = activeFilter === "marked" ? "all" : "marked";
        applyCategoryFilter();
      });
    }

    const shortcutsBtn = $("shortcuts");
    if (shortcutsBtn) {
      shortcutsBtn.addEventListener("click", openShortcuts);
      shortcutsBtn.setAttribute("aria-haspopup", "dialog");
    }
    if (shortcutsModal) {
      shortcutsModal.querySelectorAll("[data-shortcut-close]").forEach((node) => {
        node.addEventListener("click", closeShortcuts);
      });
    }

    document.addEventListener("keydown", (event) => {
      const target = event.target;
      const typing = target && (
        target.tagName === "INPUT" || target.tagName === "TEXTAREA"
        || target.isContentEditable || (target.closest && target.closest(".monaco-editor"))
      );
      if (event.key === "Escape" && shortcutsModal && !shortcutsModal.hidden) {
        event.preventDefault();
        closeShortcuts();
        return;
      }
      if (typing || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.key === "?") {
        event.preventDefault();
        openShortcuts();
      }
    });

    // Keep the timer colour fresh without rebuilding the index every second.
    if (timerEl && typeof MutationObserver === "function") {
      new MutationObserver(syncTimerVisual).observe(
        timerEl, { childList: true, characterData: true, subtree: true });
    }

    // Keep the GUI in sync whenever the workspace script re-renders questions.
    if (typeof MutationObserver === "function") {
      const observer = new MutationObserver(scheduleSync);
      if (questionList) observer.observe(questionList, { childList: true, subtree: true });
      if (currentLabel) observer.observe(currentLabel, { childList: true, characterData: true, subtree: true });
      ["attemptCount", "lastStatus", "lastScore",
        "totalPoints", "currentQuestionPoints", "problemBadge"].forEach((id) => {
        const node = $(id);
        if (!node) return;
        observer.observe(node, { childList: true, characterData: true, subtree: true });
      });
    }
  }

  function init() {
    wireEvents();
    wireConsoleGuard();
    startTimerFallback();
    syncAll();
    // Session questions hydrate after Monaco boots; refresh once they land.
    setTimeout(syncAll, 400);
    setTimeout(syncAll, 1200);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
