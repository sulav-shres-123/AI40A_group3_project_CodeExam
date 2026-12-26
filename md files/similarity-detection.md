# 🔍 Token-Based Code Similarity Detection

> **Design & implementation guide**  
> Compare students' final exam code using local Python token analysis, flag the most similar pairs, and let the teacher check them.

![Status](https://img.shields.io/badge/status-design-blueviolet)
![Approach](https://img.shields.io/badge/approach-local%20token%20comparison-0EA5E9)
![Stack](https://img.shields.io/badge/stack-Flask%20%7C%20PyMySQL-0F172A)

---

## 🗺️ At a Glance

| | |
| --- | --- |
| **🎯 Goal** | Flag the most similar final exam code pairs for teacher review |
| **🧠 Approach** | Normalize Python tokens, compare token shingles locally |
| **🤖 External services** | None — no AI, no API key, no network calls |
| **🛡️ Safety rule** | Advisory only — never changes grades, never accuses a student |
| **🎛️ Controls** | Per-exam toggle + per-question opt-in (both default off) |
| **👩‍🏫 Audience** | Owning teacher or admin only; no student-facing access |

### Pipeline

```mermaid
flowchart LR
    A["📥 Eligible final submissions"] --> B["🧹 Tokenize + normalize"]
    B --> C["🧩 Build token shingles"]
    C --> D["📊 Score every pair locally"]
    D --> E["🎯 Rank + flag highest pairs"]
    E --> F["👩‍🏫 Teacher checks flagged pairs"]
    F --> G["📝 Dismiss or mark for follow-up"]
```

> [!IMPORTANT]
> A high token similarity score is **not proof of misconduct**. Short problems, shared starter code, and common textbook solutions can all score high. The teacher checks the flagged pairs and decides what happens next.

---

## 🎯 1. Goal

For each opted-in exam question, compare every pair of final student submissions using their token structure. Show the teacher the pairs with the highest similarity so they can inspect the code side by side.

The feature does **not**:

- call any AI/LLM provider
- send student code outside the server
- automatically decide that cheating happened
- change a grade, create a grade override, or block a student

---

## 🛡️ 2. Boundaries and Guardrails

- Only the owning teacher or an admin can view, toggle, or review similarity data.
- Students never see the feature screen, scores, pair details, or JSON data.
- Hidden tests, expected outputs, grades, names, and emails are not part of the comparison input.
- Comparison runs locally with Python's standard library.
- A flag is advisory evidence for the teacher, never a penalty.
- Disabling the feature for an exam or question stops showing active results and removes them from the teacher's active view; stored rows remain for audit/history.
- When the exam feature is off, the feature screen remains viewable with an explanation and Enable button, but no results or review tools are shown.
- Pair detail and review routes are available only while the exam feature is on and the question is opted in.

---

## ⚙️ 3. How Detection Works

### 3.1 Eligible Submissions

For one question, select:

- the latest `is_final = 1` submission per student/question
- only students whose session status is `submitted` or `expired`
- at least **two** eligible submissions before comparing

A snapshot hash of the ordered `(submission_id, student_id, code_hash)` values identifies the submission set. If a student resubmits or code changes, the snapshot is stale and the comparison is recomputed.

### 3.2 Tokenize and Normalize Each Answer

Use Python's `tokenize` module to turn each submission into a token stream.

1. Keep keywords, operators, and block indentation structure.
2. Drop comments, blank lines, and formatting-only changes.
3. Replace identifiers consistently (`ID1`, `ID2`, ...) so renamed variables still match.
4. Replace literals by type (`NUM`, `STR`) where appropriate.
5. Remove token sequences coming from the question's starter code.
6. If a submission is not valid Python, fall back to a simple tokenizer rather than failing.

Starter-code removal is important: students filling in the same template should not look suspicious just because the template is shared.

Short submissions should be marked as low confidence.

### 3.3 Compare Every Pair Locally

For each submission, build overlapping **5-token shingles** from the normalized token stream.

For every pair of students:

| Signal | Meaning |
| --- | --- |
| **Jaccard** | `shared_shingles / all_shingles` |
| **Containment** | `shared_shingles / smaller_submission_shingles` |
| **Rare shared features** | Shared unusual comments, strings, or literals not in starter code |
| **Local score** | The stronger of Jaccard and containment |

For `n` students there are `n × (n − 1) / 2` pairs per question. This is fast and uses no external service.

### 3.4 Rank and Flag the Most Similar Pairs

Choose pairs to flag using:

1. A minimum similarity floor (e.g. `0.25`)
2. The highest local scores per question
3. Each student's strongest match so a student is not missed by a cap
4. Shared rare features as an extra signal
5. A per-question cap (default 20 candidate pairs)

Canonicalize every pair as `(min(submission_id), max(submission_id))` so duplicates cannot appear.

The flagged pairs are the highest-ranked candidates above the teacher-facing threshold (for example `0.75`). The threshold and cap should be configurable.

### 3.5 Teacher Review

The feature screen shows flagged pairs grouped by question:

- student names
- local similarity score
- shared token sequences or rare features
- current review state
- link to pair detail

Pair detail shows:

- a clear advisory disclaimer
- original code side by side, safely escaped
- normalized token evidence / shared shingles
- similarity score and comparison details
- a review form: **Dismissed** or **Follow up**, optional note

Review decisions are stored with the reviewer and timestamp. They never change grades.

---

## 🎛️ 4. Toggles and Visibility

No global API/config switch is required because comparison is fully local.

### Exam-level toggle

Add `exams.similarity_enabled TINYINT(1) NOT NULL DEFAULT 0`.

- **Off (default):** no comparisons run, no pairs are shown, no refresh or review controls are visible. The feature screen stays viewable with an Off explanation, privacy note, and Enable button.
- **On:** the screen shows per-question opt-in controls, comparison status, flagged pairs, refresh, and review controls.

### Per-question opt-in

Add `questions.similarity_enabled TINYINT(1) NOT NULL DEFAULT 0`.

- Every question is opted out by default.
- Only opted-in questions are compared and shown.
- Opting a question out hides its results and cancels/ignores its active analysis.
- Re-enabling reuses stored results if the snapshot still matches; changed snapshots are recomputed.

### Visibility table

| Exam toggle | Feature screen | Results / review | Comparison actions |
| --- | --- | --- | --- |
| **Off** | Viewable: Off explanation, privacy note, Enable button | None | Refused |
| **On** | Viewable: On state, status per question, Disable/Enable question controls, refresh | Only for opted-in questions with current snapshot | Allowed for opted-in questions |
| Any, student | Not accessible | None | Denied |

---

## 🗄️ 5. Data Model (Simplified)

Only local comparison data is stored. There are no AI scores, model names, prompts, verdicts, or provider responses.

### `exams`

```sql
ALTER TABLE exams
  ADD COLUMN similarity_enabled TINYINT(1) NOT NULL DEFAULT 0;
```

### `questions`

```sql
ALTER TABLE questions
  ADD COLUMN similarity_enabled TINYINT(1) NOT NULL DEFAULT 0;
```

### `similarity_pairs`

One row per compared/flagged submission pair.

| Column | Notes |
| --- | --- |
| `id` | Primary key |
| `exam_id`, `question_id` | Scope |
| `submission_a_id`, `submission_b_id` | `submission_a_id < submission_b_id` |
| `local_score` | `DECIMAL(5,4)` between 0 and 1 |
| `shared_features` | JSON list of matching token sequences / rare features |
| `flagged` | `TINYINT(1)` — whether the pair is shown as flagged |
| `snapshot_hash` | Identifies the submission snapshot |
| `review_decision` | Null, `dismissed`, or `follow_up` |
| `reviewed_by`, `reviewed_at`, `review_note` | Teacher decision record |
| `created_at` | Timestamp |

Constraints:

- unique `(question_id, submission_a_id, submission_b_id)`
- `submission_a_id < submission_b_id`
- score between `0` and `1`
- `review_decision` only null / `dismissed` / `follow_up`

A fresh snapshot replaces old pair rows atomically; stale results must not appear as current flags.

### Background jobs?

Not needed for the initial version. Token comparison is local and fast enough to run when the teacher opens or refreshes the feature screen. If larger classes later need precomputation, a local background job can be added without changing the comparison logic.

---

## 🧱 6. Backend Structure

| File | Responsibility |
| --- | --- |
| `app/services/similarity.py` | Tokenization, normalization, shingle building, local scores, pair ranking, shared-feature evidence |
| `app/models/similarity_pair.py` | Pair rows and teacher review fields |
| `app/models/exam.py` | Exam toggle |
| `app/models/question.py` | Per-question opt-in |
| `app/controllers/teacher_controller.py` | Feature screen, toggles, refresh, pair detail, review actions, ownership checks, audit |
| `app/routes/teacher_routes.py` | Teacher/admin page routes and POST actions |
| `app/templates/teacher/similarity.html` | Off/On feature screen |
| `app/templates/teacher/similarity_pair.html` | Side-by-side code and review form |

### Routes

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/teacher/exams/<int:exam_id>/similarity` | Feature screen in Off or On state |
| `POST` | `/teacher/exams/<int:exam_id>/similarity/toggle` | Enable/disable exam feature |
| `POST` | `/teacher/exams/<int:exam_id>/similarity/questions/<int:question_id>` | Opt question in/out |
| `POST` | `/teacher/exams/<int:exam_id>/similarity/refresh` | Recompute enabled questions |
| `GET` | `/teacher/similarity-pairs/<int:pair_id>` | Pair detail |
| `POST` | `/teacher/similarity-pairs/<int:pair_id>/review` | Save dismiss/follow-up decision |

All routes require teacher/admin role and exam ownership. POSTs require CSRF protection. Changes are written to `audit_log`.

---

## 🏗️ 7. Branch and Build Plan

The previous AI similarity branch is not the implementation path.

1. Leave `feat/ai-similarity-backend` unmerged and stop using it.
2. Create a fresh branch from `dev`, e.g. `feat/token-similarity`.
3. Reuse only the local essentials:
   - tokenization / normalization / shingles / local scoring
   - exam and question toggles
   - teacher screen, per-question opt-in, pair list, detail, review and audit patterns
4. Remove:
   - OpenRouter client and all API/model/prompt configuration
   - AI score, verdict, explanation, evidence, model and prompt-version fields
   - LLM worker, retry logic and AI-specific tests
5. Build in order:
   - token comparison service + unit tests
   - simplified schema/models
   - teacher routes/controller/templates
   - permissions, Off-state visibility, toggle, refresh and review tests
   - docs and verification

---

## 🧪 8. Test Plan

### Unit tests

- Tokenization strips comments, formatting and blank lines
- Renamed identifiers and changed literals still produce similar token streams
- Starter-code tokens are removed
- Shingle generation and Jaccard/containment scores are correct
- Pair canonicalization, ranking, cap and per-student strongest match work
- Threshold boundary flags only at/above the configured score
- Short submissions are marked low confidence

### Route and permission tests

- Anonymous users redirect to login
- Students get 403 on all similarity routes
- Other teacher gets 403; owning teacher and admin are allowed
- Off state shows Enable control and hides results, refresh and review links
- Exam toggle enable/disable and audit rows work
- Per-question opt-in queues/computes only selected questions
- Refresh recomputes when the submission snapshot changes
- Pair detail and review refuse access while Off or opted out
- Review validates decision and note length, saves reviewer/timestamp/note and audits
- Code and notes are auto-escaped in templates
- `submissions.auto_score` and grade overrides are never changed

### Verification checklist

- `pytest` passes from repo root
- `database/schema.sql` and migration patch match
- No AI/OpenRouter configuration or network calls remain
- No secrets, debug output, or commented-out code
- Off state remains viewable for the teacher/admin

---

## ⚠️ 9. Accuracy Expectations

Token comparison is **deterministic and explainable**, and it is meant to surface candidates for teacher review, not to make the final call.

**Good at catching:**

- exact copies
- renamed variables or changed literals
- comment and formatting changes
- shared unusual strings/comments
- structurally similar solutions

**Can miss:**

- complete rewrites
- different algorithms with equivalent behaviour
- substantially reordered logic
- code translated through another language

**Can over-flag:**

- short solutions
- textbook/common patterns
- shared starter code (unless stripped correctly)

Therefore the teacher sees the score and evidence side by side and decides whether to dismiss or follow up.

---

## 🚀 10. Operational Notes

- No API key or external service configuration is required.
- Comparison runs on the Flask server using only the Python standard library.
- Keep the feature out of student APIs and templates.
- Keep thresholds configurable so the number of flagged pairs can be tuned for a class size.
- Never connect similarity flags to grade overrides or automatic penalties.

---

<div align="center">

**Normalize tokens. Compare locally. Flag the most similar pairs. The teacher decides.**

</div>
