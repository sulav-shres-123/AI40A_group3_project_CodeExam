# API reference

The JSON endpoints the pages use. Page URLs that return HTML aren't listed. A test compares this file with
the application, so every endpoint appears here.

**Contents:** [Conventions](#conventions) · [Exam: student](#taking-an-exam) ·
[Practice and homework](#practice-and-homework) · [Exam: teacher](#managing-exams) ·
[Questions and tests](#questions-and-tests) · [Classes](#classes-and-class-lists) ·
[Discussion](#discussion) · [Accounts](#accounts-and-audit)

## Conventions

**Signing in.** The API uses the same session cookie as the pages. There are no API keys. Sign in at
`/login` first.

**CSRF.** Every POST, PUT, PATCH and DELETE needs the page's token in an `X-CSRFToken` header.

**Format.** Requests and replies are JSON, except the class list upload, which is a form with a CSV file.
Times are in UTC, for example `2026-12-26T09:30:00`.

**Errors** always have the same shape. `fields` appears only when a form field is wrong:

```json
{
  "error": "validation",
  "message": "Please fix the highlighted fields.",
  "fields": { "title": "Title is required." }
}
```

| Status | `error` | Meaning |
|---|---|---|
| 400 | `validation` | The input is wrong |
| 401 | `unauthorized` | Not signed in |
| 403 | `forbidden` | Signed in, but not allowed |
| 403 | `password_change_required` | Still using a temporary password |
| 404 | `not_found` | No such record |
| 409 | `conflict` | Not possible in the current state, for example after the deadline |
| 413 | `too_large` | The upload is too big |
| 429 | `rate_limited` | Too many requests |
| 503 | `unavailable` | A service we depend on is off, for example the sandbox |

## Taking an exam

Students only. Every `/api/sessions/...` call also checks that the session belongs to the student. All
except the plain session lookup need it to be active and before its deadline.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/student/exams` | Exams for my classes. Never starts a timer |
| GET | `/api/exams/<exam_id>/instructions` | The instructions, without any question content |
| POST | `/api/exams/<exam_id>/start` | Start my session, or return to the one I have |
| GET | `/api/sessions/<session_id>` | My session, with the server's time for the countdown |
| GET | `/api/sessions/<session_id>/resume` | Everything needed to reopen an interrupted exam |
| GET | `/api/sessions/<session_id>/questions` | The questions and their status |
| GET | `/api/sessions/<session_id>/questions/<question_id>` | One question, its sample tests, the number of hidden tests, and my saved code |
| PUT | `/api/sessions/<session_id>/questions/<question_id>/code` | Auto-save. Adds a new snapshot each time |
| POST | `/api/sessions/<session_id>/answers` | Save the latest answer to one question. The exam continues |
| POST | `/api/sessions/<session_id>/submit` | Submit the whole exam and end the session |
| POST | `/api/sessions/<session_id>/events` | Record an integrity event |
| POST | `/api/student/run` | Run code against my input or the sample tests. Limited to 10 a minute |
| POST | `/api/submissions` | Queue one answer for grading |
| GET | `/api/submissions/<submission_id>` | The grading status and result of my submission |
| GET | `/api/student/overview` | Figures for the student dashboard |

**Example: queue an answer and wait for the grade**

```http
POST /api/submissions
{ "session_id": 12, "question_id": 40, "code": "print(input()[::-1])" }

202 Accepted
{ "submission_id": 305, "status": "queued" }
```

The page then asks for `GET /api/submissions/305` every few seconds until `status` is `graded` or `error`.
Each result shows only its position, its status and whether the test is hidden.

Integrity events are `tab_blur`, `fullscreen_exit`, `paste_attempt` and `reconnect`. The server sets the time.

## Practice and homework

Students only. Nothing here starts a timer or touches exam data.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/practice/questions` | The practice bank, with filters |
| GET | `/api/practice/questions/<question_id>` | One practice question |
| POST | `/api/practice/questions/<question_id>/attempts` | Check an answer against all its tests |
| GET | `/api/practice/sets` | Practice sets I can open |
| GET | `/api/practice/sets/<set_id>` | One set, with its questions in order |
| GET | `/api/practice/history` | My attempts and pass rate |
| GET | `/api/homework` | Homework for my classes |
| GET | `/api/homework/<homework_id>` | One homework |
| GET | `/api/homework/<homework_id>/questions/<question_id>` | One of its questions |
| POST | `/api/homework/<homework_id>/attempt` | Check an answer. Accepted after the due date, marked late |
| POST | `/api/homework/<homework_id>/questions/<question_id>/attempt` | The same, with the question in the URL |
| GET | `/api/homework/<homework_id>/attempts` | My attempts |
| PUT, POST | `/api/homework/<homework_id>/code` | Save a draft |
| PUT, POST | `/api/homework/<homework_id>/questions/<question_id>/code` | The same, with the question in the URL |
| POST | `/api/ai/hint` | Ask for a hint. 5 in 10 minutes, and 403 during an exam |

Saving a draft also answers to four older names, kept so existing pages work:
`/api/homework/<homework_id>/draft`, `/api/homework/<homework_id>/save`,
`/api/homework/<homework_id>/questions/<question_id>/draft` and
`/api/homework/<homework_id>/questions/<question_id>/save`.

## Managing exams

Teachers, for their own exams. Admins can also use the two marked with *.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/exams` * | My exams. Add `?status=archived` for archived ones |
| POST | `/api/exams` | Create a draft exam |
| GET | `/api/exams/<exam_id>` | One exam |
| PATCH | `/api/exams/<exam_id>` | Change an exam |
| DELETE | `/api/exams/<exam_id>` | Delete it. Refused once a student has started |
| PUT | `/api/exams/<exam_id>/classes` | Set which classes take it |
| GET | `/api/exams/<exam_id>/publish-check` | What still prevents publishing |
| POST | `/api/exams/<exam_id>/publish` | Publish |
| POST | `/api/exams/<exam_id>/unpublish` | Return to draft. Refused once a student has started |
| POST | `/api/exams/<exam_id>/archive` | Archive |
| POST | `/api/exams/<exam_id>/unarchive` | Bring back an archived exam |
| GET | `/api/exams/<exam_id>/monitor` * | Live progress and integrity events, requested every 5 seconds |
| GET | `/api/exams/<exam_id>/sessions` | Students, their sessions and extra time |
| POST | `/api/exams/<exam_id>/students/<student_id>/extra-time` | Give extra time before the student starts |
| POST | `/api/sessions/<session_id>/extension` | Give extra time during the exam |

## Questions and tests

Teachers, for their own questions. Questions and tests are locked once a student has started the exam.

| Method | URL | What it does |
|---|---|---|
| POST | `/api/exams/<exam_id>/questions` | Add a question |
| POST | `/api/exams/<exam_id>/questions/copy` | Copy one of my questions, with its tests |
| PATCH, PUT | `/api/questions/<question_id>` | Change a question |
| DELETE | `/api/questions/<question_id>` | Delete a question |
| GET | `/api/questions/<question_id>/tests` | Its tests, including hidden ones |
| POST | `/api/questions/<question_id>/tests` | Add a test |
| PATCH, PUT | `/api/tests/<test_id>` | Change a test |
| DELETE | `/api/tests/<test_id>` | Delete a test |
| GET | `/api/teacher/practice/questions` | My practice questions |
| POST | `/api/teacher/practice/questions` | Create a practice question with its tests |
| PUT | `/api/teacher/practice/questions/<question_id>` | Save it and replace its tests |
| DELETE | `/api/teacher/practice/questions/<question_id>` | Delete it. Refused once it has been used |
| GET | `/api/teacher/practice/sets` | My practice sets |
| POST | `/api/teacher/practice/sets` | Create a set |
| PUT | `/api/teacher/practice/sets/<set_id>` | Change a set |
| DELETE | `/api/teacher/practice/sets/<set_id>` | Delete a set. Its questions stay |
| GET | `/api/teacher/homework` | My homework |
| POST | `/api/teacher/homework` | Assign homework |

## Classes and class lists

Teachers can read their own classes. Only admins can change them.

| Method | URL | Who | What it does |
|---|---|---|---|
| GET | `/api/classes` | Teacher, admin | Classes |
| GET | `/api/classes/<class_id>` | Teacher, admin | One class and its students |
| POST | `/api/classes` | Admin | Create a class |
| DELETE | `/api/classes/<class_id>` | Admin | Delete a class that has no exams or homework |
| POST | `/api/classes/<class_id>/roster` | Admin | Upload a CSV with `name` and `email` columns, up to 1 MB |
| POST | `/api/classes/<class_id>/students` | Admin | Add a student |
| DELETE | `/api/classes/<class_id>/students/<student_id>` | Admin | Remove a student |
| POST | `/api/classes/<class_id>/students/<student_id>/move` | Admin | Move a student to another class |

## Discussion

Students in the class and its teacher.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/classes/<class_id>/discussion` | One page of posts, newest first |
| POST | `/api/classes/<class_id>/discussion` | Post or reply |
| PATCH | `/api/discussion/posts/<post_id>` | Edit my own post |
| DELETE | `/api/discussion/posts/<post_id>` | Delete a post and its replies: my own, or any in the class if I teach it |

## Accounts and audit

Admins only.

| Method | URL | What it does |
|---|---|---|
| GET | `/api/admin/users` | Everyone, with their classes |
| POST | `/api/admin/users` | Create an account. The reply shows its temporary password once |
| PATCH | `/api/admin/users/<user_id>` | Change a name, email or role, or turn an account on or off |
| POST | `/api/admin/users/<user_id>/reset-password` | Create a new temporary password, shown once |
| GET | `/api/admin/audit-log` | Recent changes. Read only |
