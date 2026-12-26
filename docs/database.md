# Database reference

MySQL 8, 24 tables, defined in [`database/schema.sql`](../database/schema.sql). The diagrams, the rules the
database enforces and the reasons for the indexes are in [architecture.md](architecture.md#4-database). This
page says what each table is for.

## Conventions

- Every table uses InnoDB and `utf8mb4`, so names and text in any language are safe.
- Times are `DATETIME` in **UTC**, set by the server and never by a browser.
- A yes/no value is `TINYINT(1)`.
- A fixed set of values has a `CHECK` constraint, except `users.role`, which is an `ENUM`.
- Foreign keys state what happens on delete: `CASCADE` for parts of a whole, `RESTRICT` where history must
  be kept, and `SET NULL` where the record should outlive what it points to.

## People and classes

| Table | One row is | Worth knowing |
|---|---|---|
| `users` | A person | `email` is unique. `must_change_password` is 1 while they have a temporary password |
| `classes` | A class and section | `name` and `section` together are unique. One teacher each |
| `class_students` | A student in a class | Decides which exams and homework a student sees |

## Exams

| Table | One row is | Worth knowing |
|---|---|---|
| `exams` | An exam | `status` is `draft`, `published`, `closed` or `archived` |
| `exam_classes` | An exam given to a class | |
| `questions` | A question | `exam_id` is `NULL` for a practice question. Student questions wait in `moderation_status` |
| `test_cases` | One test of a question | `is_hidden = 1` is never sent to a student |
| `exam_accommodations` | Extra time set before a student starts | Copied to the session at the start |
| `exam_sessions` | One student's attempt | One per student per exam. Holds the real `deadline_at` |
| `code_snapshots` | One auto-save | Rows are only added, so earlier work can be recovered |
| `integrity_events` | One tab switch, full-screen exit, paste attempt or reconnect | Rows are only added. A signal, not proof |

## Grading

| Table | One row is | Worth knowing |
|---|---|---|
| `submissions` | One answer, and its place in the grading queue | `status` is `queued`, `running`, `graded` or `error`. `auto_score` stays `NULL` until graded |
| `submission_results` | The result of one test | One per test, even after a regrade |
| `grade_overrides` | A teacher's manual score | Kept beside the automatic score, which never changes |
| `similarity_pairs` | Two similar answers to one question | Holds the teacher's decision. Never affects a score |

## Practice, homework and discussion

| Table | One row is | Worth knowing |
|---|---|---|
| `practice_sets` | A group of practice questions | `class_id` is `NULL` when every student can open it |
| `practice_set_questions` | A question in a set | |
| `practice_attempts` | One checked answer, in practice or homework | Kept apart from `submissions`, so practice can't affect exam data |
| `homework_assignments` | Homework for a class | Late work is accepted and marked |
| `homework_questions` | A question in a homework | |
| `homework_snapshots` | A saved draft | Rows are only added |
| `ai_hints` | One hint a student received | Stores the hint and a fingerprint of the code, not the code. Also counts towards the hint limit |
| `discussion_posts` | A post or a reply | Deleting a post deletes its replies |

## History

| Table | One row is | Worth knowing |
|---|---|---|
| `audit_log` | One important change | The site can only add and read rows. Never contains a password |

## Changing the schema

New databases are built from `schema.sql`. Existing ones are updated by the dated files in
`database/patches/`, applied in date order. During development, `database/local_setup.py` finds and adds
whatever a teammate's database is missing. The steps are in
[CONTRIBUTING.md](../CONTRIBUTING.md#changing-the-database).
