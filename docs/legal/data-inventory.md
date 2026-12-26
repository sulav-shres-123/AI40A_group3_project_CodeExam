# Data inventory

What personal data CodeExam holds, why, who can see it and how long it should be kept. The
[privacy notice](../../app/templates/privacy.html) at `/privacy` is the version for users.

**Status:** written by the project team on 26 December 2026. The lawful bases and retention periods are
proposals. Softwarica College must confirm them before real student data is used.

## Data we hold

| Data | Where | Why | Who can see it | Proposed lawful basis | Proposed retention |
|---|---|---|---|---|---|
| Name, email, role | `users` | Accounts and access | The user, their teachers, admins. Classmates see the name on discussion posts | Contract / public task | Enrolment, then the College schedule |
| Password hash | `users` | Sign-in | Nobody | Contract / public task | While the account exists |
| Profile photo (optional) | Upload folder | The user's own account menu | Shown only to the user. Any signed-in user who has its address could open it | User choice | Until removed |
| Exam code, auto-saves, results, scores | `submissions`, `submission_results`, `code_snapshots` | Running and grading exams | The student, their teacher, admins | Contract / public task | Enrolment, then the College schedule |
| Practice and homework attempts | `practice_attempts`, `homework_snapshots` | Learning and feedback | The student. A teacher sees only which homework questions were tried | Contract / public task | Enrolment, then the College schedule |
| Teacher's mark and comment | `grade_overrides` | Final grade | The student, their teacher, admins | Contract / public task | Enrolment, then the College schedule |
| Extra time | `exam_accommodations`, `exam_sessions` | Fair access to exams | The student, their teacher, admins | Contract / public task | Enrolment, then the College schedule |
| Tab switches, full-screen exits, paste attempts, reconnects | `integrity_events` | Reviewing how an exam was taken | Teacher, admins | Legitimate interest | One academic year |
| Similarity scores and decisions | `similarity_pairs` | Reviewing possible copying | Teacher, admins | Legitimate interest | One academic year |
| AI hints received | `ai_hints` | Showing past hints, limiting use | The student | Legitimate interest | One academic year |
| Discussion posts | `discussion_posts` | Class communication | The class and its teacher | Contract / public task | Enrolment, then the College schedule |
| Account, class, grade and time changes | `audit_log` | Accountability | Admins | Legitimate interest | Two years |

**Extra time can suggest a disability.** We store only the amount of time, never the reason.

## Who else receives data

| Service | What it receives | When |
|---|---|---|
| Email provider (SMTP) | Name, email address and temporary password | An account is created or reset, if email is set up |
| OpenRouter, and the AI model it uses | The question, its visible examples, the student's code, their latest output and any message they type. **No name or email** | A student presses **Get a hint** in practice or homework, if a key is set |
| jsDelivr | IP address and ordinary browser details | The editor page loads Monaco and Pyodide |

MySQL and Judge0 run on our own machine, so they aren't outside recipients. Judge0 receives code and test
input, and has no network access.

A student could type personal details into their code or a hint request, so the hint panel asks them not to.

## Implemented privacy controls

- **Personal data export.** Signed-in users can download a JSON export of account-owned data from
  `/account/data`. Password hashes and other users' personal data are excluded.
- **Deletion requests.** `/account/data` lets a user request deletion with exact-text confirmation.
  It immediately deactivates the account and records the request for review; protected academic records
  are not silently destroyed.
- **Automatic retention deletion remains not built.** Nothing is deleted when a proposed period ends.
  An administrator still has to apply approved retention policy, as described in
  [data-requests.md](data-requests.md).

## Which law applies

CodeExam is written for a college in Nepal that teaches a UK university's course. Nepal's Individual Privacy
Act 2075 (2018) is therefore relevant, and we used the UK GDPR as our design standard. The College must
confirm which laws apply.
