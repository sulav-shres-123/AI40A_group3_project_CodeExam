# Test report

What we tested, what it found and how far to trust it. To run the tests yourself, see [testing.md](../testing.md).

## 1. Result

Full run on 26 December 2026 with real MySQL and the real Judge0 sandbox:

| | |
|---|---|
| Tests | 1,429 |
| Passed | 1,429 |
| Failed | 0 |
| Code run by the tests | **95%** of 6,410 Python statements |

## 2. Coverage by area

Coverage is the share of statements that ran during the tests. It shows what was **not** tested. It doesn't prove that
the rest is right.

| Area | Folder | Statements | Covered |
|---|---|---|---|
| Rules and calculations | `app/services/` | 1,474 | 94% |
| Database classes | `app/models/` | 1,194 | 97% |
| Controllers | `app/controllers/` | 3,041 | 95% |
| Routes | `app/routes/` | 355 | 100% |
| Grading worker | `worker/` | 129 | 96% |
| Everything else in `app/` | `app/` | 217 | 96% |

### The least covered files

| File | Covered | What isn't tested |
|---|---|---|
| `app/services/audit_targets.py` | 63% | Readable names in the audit log for some kinds of entry |
| `app/services/profile_photo.py` | 70% | Transparent, very large and unusual photos |
| `app/controllers/api/homework_api.py` | 81% | The reply when the sandbox fails during homework, the list of attempts, and some error messages |

The homework gap matters most, because a fault in our system must never look like a wrong answer.

## 3. Defects we found and fixed

Each fix below has a test that fails if the fault returns.

| # | What went wrong | Effect | Fix | Test |
|---|---|---|---|---|
| 1 | A database deadlock when a class pressed Submit together | Some students saw an error | The `READ COMMITTED` isolation level (`22ddbd9`) | `test_simultaneous_submit.py` |
| 2 | A submit could race with the automatic submit at the deadline | One answer stored twice | The session is locked and checked again just before saving (`22ddbd9`) | `test_simultaneous_submit.py` |
| 3 | Waiting answers used up their attempts while Judge0 was off | Work ended as an error instead of being graded | Nothing is claimed until Judge0 replies (`a78ada6`) | `test_worker_recovery.py` |
| 4 | The security token expired after one hour | Longer exams couldn't save or submit | The token lasts as long as the login (`5b6f26e`) | `test_long_exam_session.py` |
| 5 | A student could start a second exam during another | Two countdowns at once | Refused until the first ends (`3c3269e`) | `test_start_exam.py` |
| 6 | Questions could change after students had started | Students graded on different questions | Locked after the first start (`859064b`) | `test_lock_after_start.py` |
| 7 | A teacher's changed score wasn't shown in two lists | The old score was displayed | Both lists show the final score (`25a7a4d`) | `test_results.py` |
| 8 | A class with homework could be deleted | Students' homework could be lost | Refused with an explanation (`3a65d76`) | `test_classes_api.py` |
| 9 | Git conflict markers were merged into `dev` | The website could not start | Removed (`882ff13`) | `test_no_conflict_markers.py` |
| 10 | The privacy page crashed | Nobody could read the notice | Template corrected (`be44b78`) | `test_pages.py` |
| 11 | Live Monitor returned to the dashboard when no exam was live | The page seemed broken | Opens the latest exam (`c8e1eea`) | `test_live_monitor.py` |

### The walk-through of the whole site

On 25 December we used every page as a student, a teacher and an admin, and wrote down 67 problems: 8 high, 21 medium and
38 low. They were fixed together, and 26 tests were added. Most were about unclear pages, which automatic tests can't
notice. Examples:

| Problem | Test |
|---|---|
| Every student got a false "Reconnect" flag when an exam opened | `test_workspace_reconnect.py` |
| Students never saw the teacher's comment on a changed score | `test_results.py` |
| The CSV gave 0.00 to a student who never started | `test_results.py` |
| Extra time couldn't be set before an exam | `test_time_extension.py` |
| Archiving an exam wasn't written to the audit log | `test_exam_edit_api.py` |

## 4. How well the approach worked

**What worked.** Using a real MySQL database instead of a fake one let us test locks and constraints. Testing the refused
cases as well as the allowed ones protects the rules that matter most, such as hidden tests staying hidden.

**What didn't.**

- Our tests missed the deadlock because they submitted one answer at a time. Only the
  [load test](README.md#1-the-deadlock-the-load-test-found) showed it. Tests for one user say little about thirty.
- Tests for the privacy page were already failing, but nobody noticed, because running the tests was left to each person.
  GitHub now runs them for every pull request.
- A full run took 47 minutes, so people avoided it. Building the database once instead of for every test brought it down
  to 31 minutes on the same laptop.
- Many tests came after the code. Written first, they might have shown some of these faults sooner.

**What is still weak.** The browser code has no automatic tests that click through it, no one outside the team has tested
the security, and the load test covers 30 students, not a whole school.

## 5. What we would test next

1. A browser test of the full exam: start, type, lose the connection, return and submit.
2. The least covered files listed above.
3. A longer load test with Judge0 on its own computer.
