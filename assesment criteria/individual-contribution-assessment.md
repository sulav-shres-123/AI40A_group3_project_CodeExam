# Assessment: Individual Contribution (30%) — Project-Wide Evidence Review

**Date:** 24 December 2026  
**Scope reviewed:** Git history across all branches (fetched 24 December 2026), live GitHub pull request/issues/review metadata, the Trello board link `https://trello.com/b/TokrfqMU/ai40agroup3codeexam`, `CodeExam_Project_Logs.txt` (user stories, release plan, Sprint 1–5 backlogs), `README.md`, `md files/similarity-detection.md`, application code, schema and tests.

## Verdict

**The repository contains strong project-wide evidence that would support high-band individual contribution accounts, but the individual contribution deliverable itself is not present, and process cross-referencing is incomplete.**

Across six contributors, the project shows substantial and distributed verifiable activity: ~415 non-merge commits since 27 November 2026, 97 pull requests (96 merged, 1 open), six feature areas each with identifiable commits/PRs, and tested implementations for complex functionality. Latest activity as of 24 December 2026 is 23 December (PR #97 merged into `dev`; PR #98 open). That evidence is sufficient to support **Band 4** accounts for multiple contributors and **Band 5 technical ownership** for several feature owners.

However, on the rubric as written, the project currently does **not** reach the highest band as a submission:

1. There are **no written individual contribution sections** in the repository. If the assessment is made on the submitted report alone, this maps to the lowest band regardless of repository quality.
2. **Trello content cannot be verified.** A board URL exists (`https://trello.com/b/TokrfqMU/ai40agroup3codeexam`), but unauthenticated requests return HTTP 401, and no export, screenshots or card references are stored in the repository. Sprint/card cross-references therefore cannot be checked from the evidence available.
3. **Sprint records are plans only** — every Sprint 1–5 row is marked `Planned`, and all daily/stand-up and `SPRINT REVIEW` cells are blank. There are no retrospective or stand-up records.
4. **GitHub process evidence is thin** — 1 closed issue vs 97 PRs, 0 inline PR comments, 1 issue comment, and only 3 human PR reviews (2 by one contributor, 1 unassigned) alongside 13 automated reviews. Most PRs have empty descriptions.
5. **Final similarity-detection work (US-26) is not linked to a PR and not merged** into `dev`; the earlier AI-draft branch is also unmerged.

**Current position: Band 4 at project level (verifiable, distributed technical activity), with Band 5 technical substance available; blocked from Band 5 by missing written sections, unverifiable/uncited Trello content, sprint-process records and review data.**

---

## Rubric band mapping

| Band | Rubric expectation | Project-level assessment |
|---|---|---|
| 1 | No individual section written, or does not correspond to verifiable activity | **Not applicable to the repo's activity** — activity is highly verifiable. **Applicable to the deliverable** — no individual sections are present. |
| 2 | Vague, generic claims with little GitHub/Trello evidence | Not representative of the repo; commits, PRs and tests are specific and traceable. |
| 3 | Role and responsibilities stated and roughly match commit history/sprint records; adequate understanding | **Met at repo level** — sprint backlogs assign roles (Scrum Master; backend; frontend; testing), and commit/PR activity broadly matches those allocations. |
| 4 | Specific technical contributions supported by named commits; active sprint participation (stand-ups, retrospectives) and some problem-solving | **Met technically** across the project; **sprint participation evidence is partial** (continuous multi-sprint commits, but no stand-up/retro records). |
| 5 | Fully evidenced end-to-end ownership with commit hashes/PR links; genuine technical challenge and resolution; comprehensive integration understanding; cross-referenced across GitHub, Trello and sprint records | **Technical ownership and problem-solving present** for multiple workstreams; **Trello board exists but its contents are not verifiable/cited**; sprint records lack actuals; written accounts missing. |

---

## Verifiable activity present in the project

### Contributors and distribution

- **6 contributors** (one contributing under two git identities).
- **~415 non-merge commits** since 27 November 2026, distributed as **121 / 73 / 69 / 57 / 48 / 47** across the six contributors — no single contributor dominates (largest share ~29%).
- **97 PRs**: 96 merged, 1 open. PR authorship spread **33 / 25 / 15 / 13 / 9 / 2**.
- Activity spans every sprint window from late November to 23 December 2026.

### Workstreams with identifiable ownership

| Workstream | Representative verifiable evidence |
|---|---|
| **Auth & accounts (US-01, US-11, US-29)** | Commits `6d41187`, `d6cc83a`, `ed5ed36`, `a624504`; PRs #3, #5, #8, #9, #19, #22, #36, #54 |
| **Exam & question authoring, tests, classes (US-02–US-08, US-10)** | Commits `10fc42a`, `8edd206`, `e762705`, `2a4e395`; PRs #12–#18, #23–#32, #34, #37, #40–#41, #43–#46, #48–#51, #66 |
| **Judge0 sandbox & code execution (US-21, US-14/15)** | Commit `985f9d6` (sandbox service, client, self-hosted config, tests), `c4eb56b`, `fd1e60e`, `db5d53a`; PRs #10, #11, #42, #58, #65, #67, #71 |
| **Exam sessions, start, navigation, auto-save, resume (US-12, US-13, US-16, US-17, US-19)** | Commits `c833d85`, `8c56637`, `79d52e0`, `2b303ad`, `29581b8`, `900815f`, `44af94f`; PRs #20, #24, #30, #53, #55, #59, #60, #64, #74, #77, #86, #90 |
| **Grading queue, worker, partial credit (US-18, US-20, US-22)** | PRs #57, #62, #63, #69, #75; `worker/` package and test suites (`test_worker_claim.py`, `test_worker_grading.py`, `test_scoring.py`) |
| **Integrity, monitoring, results, review, CSV (US-23–US-25, US-27–US-28)** | PRs #73, #82, #87, #92; `test_live_monitor.py`, `test_submission_review.py`, `test_results.py` |
| **Learning platform (US-30–US-34)** | PRs #80, #89, #91, #95; practice/homework/discussion models, APIs, pages and tests |
| **AI hint assistant (US-35, US-36)** | PRs #93, #94; AI service, hint routes, exam-block tests |
| **Similarity detection (US-26)** | Local token-similarity slice: commits `e43e4be`, `5be9fc2`, `4173c18`, `e002a6f` (482-line service), `739dee2`, `77ca56b`; 44 tests across 4 suites; design doc `md files/similarity-detection.md`. Earlier superseded AI draft: `24a41e5`–`38d8c1e` on an unmerged branch |

### Technical challenges visibly solved in the project

1. **Similarity detection privacy pivot (US-26).** The initial implementation used an external LLM client, worker queue and AI review fields; it was abandoned in favour of a deterministic local Python token-normalisation/shingle/Jaccard-containment pipeline with snapshot hashing, low-confidence handling, teacher-only review routes and no external data transfer. Both the abandoned and replacement histories are in git, providing a clear challenge→resolution narrative.
2. **Self-hosted sandbox hardening (US-21).** Judge0 client/service, sandbox limits, self-hosted configuration scripts, stdin console and tests — a security-critical subsystem.
3. **Grading reliability (US-20/22).** Queued submissions with worker claiming, retry/partial-credit handling, distinct failure statuses and tests around claim/recovery.
4. **Session integrity (US-16/17/19).** Append-only auto-save snapshots, deadline enforcement, resume without extra time, countdown warnings and auto-submit sweeps.

---

## Gaps that prevent the top band at project level

1. **No written individual contribution sections.** The repository holds plans, designs and code, but no report section that maps each member's role, commits/PRs, challenge and integration. This is the single largest gap against the rubric wording.
2. **Trello board is external and not cited.** The link `https://trello.com/b/TokrfqMU/ai40agroup3codeexam` is known, but unauthenticated access returns HTTP 401 (private or login-gated), and the repository contains no export, screenshots, card names or commit/task IDs linking cards to work. The rubric's "cross-referenced across Trello" therefore cannot be evidenced.
3. **Sprint records have no actuals.** `CodeExam_Project_Logs.txt` contains only planning estimates; `STATUS` is `Planned` throughout and `DAY 1–5` / `SPRINT REVIEW` columns are empty. No stand-up, retrospective or sprint review records exist.
4. **GitHub collaboration metadata is minimal.** 97 PRs but 1 issue, 0 inline PR comments, 1 issue comment, 3 human reviews (2 from one reviewer) plus 13 automated reviews; many PRs lack descriptions, and some are duplicates/empty shells (#13–#15, #17–#18, #31–#33, #37–#41). Issues and boards are not used consistently for tracking.
5. **Attribution can be ambiguous.** PR authors do not always match commit authors: e.g. PRs #87/#92 were opened under the repository-owner account but all commits are authored by another contributor; `5ae5a0d` is a squash commit. One PR merged 14 commits from a teammate. Merge commits and squash commits attributed to the repo owner must not be mistaken for original code ownership.
6. **Multiple git identities per contributor** (same email with different display names; one contributor has two emails) makes raw `shortlog` counting misleading unless identities are consolidated.
7. **US-26 is not integrated.** `feat/user-story-26-backend` is 6 commits ahead of `dev` with no PR; `feat/ai-similarity-backend` is also unmerged. Top-band ownership claims benefit from a merged PR and issue/sprint reference.
8. **Residual merge-conflict markers** appear in several commits (`d55f3c1`, `739dee2`, and history of `app/templates/student/exam_workspace.html`), suggesting some integration hygiene issues worth noting in reflection.

---

## What to add to satisfy the criterion fully

1. **Write individual contribution sections for each member**, each structured around: role; 3–5 owned workstreams with commit hashes and PR links; one genuine technical challenge and resolution; system-integration explanation; sprint participation. Use only commits the member actually authored (check `git log --author` / PR commit authors, not just PR owner).
2. **Open a PR for `feat/user-story-26-backend` into `dev`** with design summary, commit list, tests and verification results; reference the US-26 sprint item. Close/archive the abandoned AI branch with a note.
3. **Add process evidence:** make the Trello board publicly viewable or attach an export/screenshots, and cite card names/IDs alongside commits; add dated stand-up and retrospective notes; fill actual completion status and hours in the sprint backlogs (or add a sprint review log).
4. **Improve GitHub traceability:** add descriptions to key PRs, link PRs to issue/sprint IDs, record human reviews, and avoid duplicate/empty PRs. Confirm the issue tracker reflects user stories (currently only 1 issue).
5. **Document attribution rules** if using git stats: consolidate author identities, exclude merge/squash commits from individual claims, and note that squash commits carry the author of the merge, not the original authors.
6. **Highlight cross-cutting challenges** (US-26 pivot, Judge0 sandbox, grading reliability, session resume) in the relevant members' sections so the "problem-solving" and "system integration" parts of the top band are evidenced.

---

## Bottom line

At project level, the repository demonstrates **substantial, distributed, verifiable engineering activity** across six contributors and all major subsystems, with multiple modules owned end-to-end and genuine technical challenges resolved. The evidence supports **Band 4 confidently** and contains the raw material for **Band 5 technical accounts**. It does not yet earn Band 5 because the **individual contribution write-ups themselves are absent**, the **Trello board link is inaccessible for verification and uncited in the repo**, and the **sprint/stand-up/retrospective cross-referencing** required by the rubric is not evidenced in or linked from the repository.
