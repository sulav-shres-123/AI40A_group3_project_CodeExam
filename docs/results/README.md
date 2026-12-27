# Measurements

Measured on 26 December 2026 on the laptop described in
[computer-architecture.md](../computer-architecture.md#1-the-machine), using the production server
(`serve.py`), real workers, MySQL and Judge0. Every test uses the throwaway `codeexam_test` database.

| Question | Answer |
|---|---|
| Can 30 students submit at the same moment (NFR-02)? | **Yes.** All were accepted, each within 0.7 s |
| Is any answer lost or graded twice? | **No**, in 6 rounds of 30 |
| How long until the whole class is graded? | About 2 to 3 minutes, with 5 tests per answer |
| How fast are the pages? | 13 to 19 ms on the server |
| What limits the speed? | Judge0, not the website, the database or the number of workers |

## 1. The deadlock the load test found

The first load test failed: some students got an error when everyone pressed Submit together. The
server log said `Deadlock found when trying to get lock`. The cause is explained in
[computer-architecture.md](../computer-architecture.md#5-concurrency). We compared MySQL's isolation
levels with nothing else changed:

| Isolation level | 30 students, 5 rounds | 3 students, 15 rounds |
|---|---|---|
| `REPEATABLE READ` (MySQL's default) | 32 of 150 failed | 26 of 45 failed |
| `READ COMMITTED` (used now) | **0 of 150 failed** | **0 of 45 failed** |

Our other tests had missed it because they submit one answer at a time.

## 2. Load test: 30 students submit together

```
python -m scripts.load_test --workers 1 2 1 2 1 2 --json docs/results/load-test.json
```

Each student submits one answer with 5 tests. All 180 submissions were graded on the first attempt with
the right score.

| Round | Workers | Slowest reply to a student | All 30 graded after | Graded per minute |
|---|---|---|---|---|
| 1 | 1 | 0.60 s | 163 s | 11.0 |
| 2 | 2 | 0.59 s | 148 s | 12.1 |
| 3 | 1 | 0.63 s | 123 s | 14.6 |
| 4 | 2 | 0.58 s | 131 s | 13.7 |
| 5 | 1 | 0.66 s | 150 s | 12.0 |
| 6 | 2 | 0.65 s | 138 s | 13.0 |

**The queue does its job.** Students wait less than a second although grading takes minutes.

**A second worker barely helps:** 146 s on average with one, 139 s with two. The rounds with the same
number of workers differ by more than that. Two workers shared the work equally (15 each) but were
waiting for the same Judge0.

### Where the time goes

| Measurement | Result |
|---|---|
| Time inside the student's program, per test | about 0.03 s |
| Time for Judge0 to return the result, per test | **about 0.87 s** |
| Virtual machine's single CPU while grading | about 75% busy |

About 97% of the time is spent creating an isolated box, starting Python in it and cleaning up. That is
the price of running untrusted code safely. It also predicts the load test well: 30 students × 5 tests ×
0.87 s = 131 s, and we measured 123 to 163 s.

So the next improvement is to give Judge0 more CPUs, not to add workers or tune the website. We haven't
tested how much that would help.

## 3. The deadline index

Every 2 seconds the worker asks which active exams are past their deadline. We measured that query with
20,000 stored sessions (100 exams of 200 students), 200 times each way:

| | Index used | Median time |
|---|---|---|
| Without `idx_es_sweep` | `PRIMARY`: reads through every session | 34.4 ms |
| With `idx_es_sweep (status, deadline_at)` | `idx_es_sweep`: goes straight to the few that match | **0.21 ms** |

Without the index, the query gets slower with every exam ever taken. With it, only sessions still running
matter.

```
python -m scripts.index_test --json docs/results/index-test.json
```

## 4. The connection pool

Every page used to open its own database connection. We measured six pages with a class of 30 graded
students, 100 requests each, with the pool off, on, off and on again. The table shows the median of
both runs.

| Page | Pool off | Pool on |
|---|---|---|
| Student: my exams | 38.9 and 34.5 ms | **15.0 and 14.4 ms** |
| Student: dashboard | 35.1 and 35.4 ms | **15.2 and 13.9 ms** |
| Teacher: dashboard | 35.3 and 37.4 ms | **15.8 and 12.8 ms** |
| Teacher: results of 30 students | 39.9 and 41.1 ms | **19.1 and 19.0 ms** |
| Teacher: live monitor (polled) | 37.9 and 36.1 ms | **16.9 and 16.6 ms** |
| Teacher: question bank | 38.4 and 38.2 ms | **16.8 and 16.1 ms** |

The web server used 65 to 66 MB of memory in all four runs.

We then repeated the 30-student load test with the pool on. The slowest reply to a student fell from
0.58–0.66 s to **0.25 s**, and all 30 answers were again graded once with the right score. Grading took as
long as before (140 s), as expected, because Judge0 is what limits it. The rounds in section 2 were
measured before the pool was added.

```
python -m scripts.page_test --json docs/results/page-test.json
```

## 5. How far to trust these numbers

- The website, the database, Judge0 and the simulated students shared one laptop, so a separate server
  would give different times.
- The students' requests came from the same machine. Wi-Fi delay isn't included.
- The test program is tiny. Slower programs, or ones that reach the 2-second limit, take longer to grade.
- We threw away one early set of times because the laptop had gone to sleep during it. Every round above
  ran with the laptop kept awake.
