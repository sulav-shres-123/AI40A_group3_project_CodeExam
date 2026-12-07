(() => {
  'use strict';

  /* ---------- Data (replace with your exam payload) ---------- */
  const QUESTIONS = [
    { id: 1, title: 'Reverse a linked list', prompt: 'Write a function reverse(head) that reverses a singly linked list in place and returns the new head.', starter: 'def reverse(head):\n    # your code here\n    pass\n' },
    { id: 2, title: 'Balanced brackets', prompt: 'Write is_balanced(s) that returns True if every (, [ and { in s is closed in the correct order.', starter: 'def is_balanced(s):\n    # your code here\n    pass\n' },
    { id: 3, title: 'Two-sum', prompt: 'Given a list of integers and a target, return the indices of the two numbers that add up to the target.', starter: 'def two_sum(nums, target):\n    # your code here\n    pass\n' }
  ];
  const KEY = 'codeexam.session.v1';
  // Where the CodeExam logo links to. Use a full URL (https://codeexam.com) or a page like 'index.html'.
  // '/' only works when served from a web server; opened as a local file it points at the drive root.
  const HOME_URL = location.protocol === 'file:' ? 'index.html' : '/';

  /* ---------- State ---------- */
  // answers[id] = { code, savedAt }   submissions[id] = [{ version, code, at }]
  let state = load() || { answers: {}, submissions: {}, submitted: false };
  let currentId = QUESTIONS[0].id;
  let busy = false;
  let saveTimer = null;

  function load() { try { return JSON.parse(localStorage.getItem(KEY)); } catch { return null; } }
  function persist() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch { /* storage unavailable */ } }

  /* ---------- Helpers ---------- */
  const $ = (id) => document.getElementById(id);
  const q = (id) => QUESTIONS.find((x) => x.id === id);
  const subs = (id) => state.submissions[id] || [];
  const isSubmitted = (id) => subs(id).length > 0;
  const savedCode = (id) => (state.answers[id] ? state.answers[id].code : '');
  const time = (t) => new Date(t).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function toast(msg) {
    const t = $('toast');
    t.textContent = msg; t.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 2600);
  }

  /* ---------- Mock API: swap for real fetch() calls ----------
     POST /api/exams/:examId/questions/:qid/submissions  { code }
       -> 202 { submissionId, version, status: "queued" }   (returns immediately, grading runs in background)
     POST /api/exams/:examId/submit  { }
       -> 200 { status: "submitted" }                        (server also blocks re-entry) */
  function queueSubmission(qid, code) {
    return new Promise((resolve) => setTimeout(() => resolve({ status: 'queued', version: subs(qid).length + 1 }), 120));
  }
  function finishExamOnServer() {
    return new Promise((resolve) => setTimeout(() => resolve({ status: 'submitted' }), 120));
  }

  /* ---------- Confirmation dialog ---------- */
  function confirmDialog({ title, bodyHtml, confirmLabel }) {
    return new Promise((resolve) => {
      const modal = $('modal'), ok = $('modalConfirm'), cancel = $('modalCancel');
      const opener = document.activeElement;
      $('modalTitle').textContent = title;
      $('modalBody').innerHTML = bodyHtml;
      ok.textContent = confirmLabel;
      modal.hidden = false; cancel.focus();

      const done = (val) => {
        modal.hidden = true;
        ok.onclick = cancel.onclick = modal.onclick = null;
        document.removeEventListener('keydown', onKey);
        if (opener && opener.focus) opener.focus();
        resolve(val);
      };
      const onKey = (e) => {
        if (e.key === 'Escape') done(false);
        if (e.key === 'Tab') { // keep focus inside dialog
          const els = [cancel, ok];
          const i = els.indexOf(document.activeElement);
          e.preventDefault();
          els[(i + (e.shiftKey ? -1 : 1) + els.length) % els.length].focus();
        }
      };
      ok.onclick = () => done(true);
      cancel.onclick = () => done(false);
      modal.onclick = (e) => { if (e.target === modal) done(false); };
      document.addEventListener('keydown', onKey);
    });
  }

  /* ---------- Rendering ---------- */
  function statusOf(id) {
    if (isSubmitted(id)) return { label: 'Submitted, grading in progress', cls: 'chip-wait' };
    if (savedCode(id).trim()) return { label: 'Draft saved', cls: 'chip-saved' };
    return { label: 'Not started', cls: '' };
  }

  function renderSidebar() {
    $('questionList').innerHTML = QUESTIONS.map((x) => {
      const s = statusOf(x.id);
      return `<li><button class="q-item" data-id="${x.id}" aria-current="${x.id === currentId}">
        <span class="q-name">Question ${x.id}: ${esc(x.title)}</span>
        <span class="chip ${s.cls}">${s.label}</span></button></li>`;
    }).join('');
    const n = QUESTIONS.filter((x) => isSubmitted(x.id)).length;
    $('progressText').textContent = `${n} of ${QUESTIONS.length} questions submitted`;
  }

  function renderQuestion() {
    const x = q(currentId);
    $('qTitle').textContent = `Question ${x.id}: ${x.title}`;
    $('qPrompt').textContent = x.prompt;
    const ed = $('editor');
    ed.value = state.answers[x.id] ? state.answers[x.id].code : x.starter;
    $('saveState').textContent = state.answers[x.id] ? `Saved at ${time(state.answers[x.id].savedAt)}` : 'Not saved yet';
    renderStatusLine(); renderHistory(); applyLock();
  }

  function renderStatusLine() {
    const el = $('statusLine'), done = isSubmitted(currentId);
    el.textContent = done ? 'Submitted, grading in progress' : '';
    el.className = 'status' + (done ? ' wait' : '');
    $('submitQBtn').textContent = done ? 'Resubmit question' : 'Submit question';
  }

  function renderHistory() {
    const list = subs(currentId);
    $('historyEmpty').hidden = list.length > 0;
    $('historyList').innerHTML = list.slice().reverse().map((s, i) => `
      <li><strong>Submission ${s.version}</strong>
        <span class="tag ${i === 0 ? 'tag-counts' : 'tag-kept'}">${i === 0 ? 'Counts' : 'Kept, not counted'}</span>
        <span class="when">${time(s.at)}</span></li>`).join('');
  }

  function applyLock() {
    const locked = state.submitted;
    $('editor').readOnly = locked;
    $('submitQBtn').disabled = locked;
    $('submitExamBtn').disabled = locked;
    $('lockBanner').hidden = !locked;
    const pill = $('sessionState');
    pill.textContent = locked ? 'Submitted' : 'In progress';
    pill.className = 'pill ' + (locked ? 'pill-done' : 'pill-live');
  }

  /* ---------- Autosave ---------- */
  function saveNow() {
    clearTimeout(saveTimer);
    if (state.submitted) return;
    state.answers[currentId] = { code: $('editor').value, savedAt: Date.now() };
    persist();
    $('saveState').textContent = `Saved at ${time(state.answers[currentId].savedAt)}`;
    renderSidebar();
  }
  $('editor').addEventListener('input', () => {
    $('saveState').textContent = 'Saving…';
    clearTimeout(saveTimer); saveTimer = setTimeout(saveNow, 600);
  });

  /* ---------- Submit one question ---------- */
  async function submitQuestion() {
    if (busy || state.submitted) return;
    saveNow(); // make sure the latest edit is what gets submitted
    const id = currentId, resubmit = isSubmitted(id);
    const ok = await confirmDialog({
      title: resubmit ? `Resubmit question ${id}?` : `Submit question ${id}?`,
      bodyHtml: resubmit
        ? '<p>Your new answer will replace the previous one for grading. Earlier submissions are kept on record.</p>'
        : '<p>Your answer will be sent for grading. You can still edit and resubmit later.</p>',
      confirmLabel: resubmit ? 'Resubmit' : 'Submit'
    });
    if (!ok) return;

    busy = true; $('submitQBtn').disabled = true;
    try {
      const code = savedCode(id);
      const res = await queueSubmission(id, code); // returns immediately: grading happens server-side
      (state.submissions[id] = subs(id)).push({ version: res.version, code, at: Date.now() });
      persist();
      toast(`Question ${id} submitted`);
    } catch {
      toast('Submission failed. Please try again.');
    } finally {
      busy = false; $('submitQBtn').disabled = state.submitted;
      renderSidebar(); renderStatusLine(); renderHistory();
    }
  }

  /* ---------- Submit whole exam ---------- */
  async function submitExam() {
    if (busy || state.submitted) return;
    saveNow();
    const pending = QUESTIONS.filter((x) => !isSubmitted(x.id));
    const listHtml = pending.length
      ? `<p>These questions haven't been submitted yet. They'll be submitted with your latest saved code:</p>
         <ul>${pending.map((x) => `<li>Question ${x.id}: ${esc(x.title)}${savedCode(x.id).trim() ? '' : ' <span class="empty-note">(no answer written)</span>'}</li>`).join('')}</ul>`
      : '<p>All questions are already submitted.</p>';
    const ok = await confirmDialog({
      title: 'Submit exam?',
      bodyHtml: `${listHtml}<p><strong>You won't be able to re-enter or change answers after this.</strong></p>`,
      confirmLabel: 'Submit exam'
    });
    if (!ok) return;

    busy = true; $('submitExamBtn').disabled = true; $('submitQBtn').disabled = true;
    try {
      for (const x of pending) {
        const code = savedCode(x.id);
        const res = await queueSubmission(x.id, code);
        (state.submissions[x.id] = subs(x.id)).push({ version: res.version, code, at: Date.now() });
      }
      await finishExamOnServer();
      state.submitted = true; persist();
      toast('Exam submitted');
    } catch {
      toast('Exam submission failed. Nothing was locked, please try again.');
      $('submitExamBtn').disabled = false; $('submitQBtn').disabled = false;
    } finally {
      busy = false;
      persist(); renderSidebar(); renderStatusLine(); renderHistory(); applyLock();
    }
  }

  /* ---------- Wiring ---------- */
  document.querySelectorAll('.js-home-link').forEach((a) => {
    a.href = new URL(HOME_URL, location.href).href;
    a.addEventListener('click', (e) => {
      e.preventDefault();
      if (!state.submitted) saveNow(); // never lose work when leaving
      window.location.assign(a.href);
    });
  });
  $('questionList').addEventListener('click', (e) => {
    const b = e.target.closest('.q-item'); if (!b) return;
    saveNow(); currentId = Number(b.dataset.id); renderSidebar(); renderQuestion();
  });
  $('submitQBtn').addEventListener('click', submitQuestion);
  $('submitExamBtn').addEventListener('click', submitExam);
  $('demoReset').addEventListener('click', () => { try { localStorage.removeItem(KEY); } catch {} location.reload(); });

  // Other tabs: lock as soon as the session is submitted anywhere
  window.addEventListener('storage', (e) => {
    if (e.key === KEY && e.newValue && JSON.parse(e.newValue).submitted) location.reload();
  });

  /* ---------- Init: block re-entry if already submitted ---------- */
  if (state.submitted) { $('blocked').hidden = false; return; }
  renderSidebar(); renderQuestion();
})();

