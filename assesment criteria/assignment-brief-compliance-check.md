# Assessment Brief Compliance Check — ST4005CMD Integrative Project

**Date:** 24 December 2026  
**Brief reviewed:** ST4005CMD Integrative Project, September Intake 2026 — Coursework (CW), due 22 January 2027, 11:55 PM.  
**Scope reviewed:** repository codebase, `README.md`, `md files/similarity-detection.md`, `CodeExam_Project_Logs.txt`, `AGENTS.md`, `judge0/`, schema/patches, tests, git history, and the other assessment files in this folder.

---

## Overall verdict

**The project codebase is substantial and would support good marks on several technical criteria, but the assignment as specified is NOT yet complete: the required group report, individual contribution sections, references, presentation evidence, and appendices are absent from the repository.**

Also:

- There is **no 3,000-word Group Project Report** (`.docx`/`.pdf`) in the repository, and no report with the required structure.
- There are **0 references** in the repository (brief requires **minimum 15 high-quality academic sources in Coventry University APA** format).
- **Individual contributions (30% weighting)** exist only as git/PR activity; no written individual contribution sections are present.
- **Legal/Ethical/Social/Professional** content exists only as scattered plan/code points, not as a report section.
- **Presentation/demo evidence** cannot be verified from the repository.

**Bottom line for submission:** Do not submit the repository as-is. The codebase supports a passing-to-good technical submission, but the report deliverables and several evidence gaps must be completed before 22 January 2027.

---

## 1. Assessment criteria — current position

| Criterion | Weight | Repo-supported band (if report written well) | Current status against the brief | Evidence / gaps |
|---|---:|---|---|---|
| System Design and Implementation | 20% | Good (60–79), potentially Excellent (80–100) | **Partial** | Flask app factory, blueprint/controller/model/service separation, OOP base classes, Jinja inheritance, 22-table MySQL schema with FKs/checks, parameterised SQL, externalised config, Judge0 sandbox + worker queue, audit log. Excellent needs justified design rationale, alternatives, prototypes, ERD/diagrams and indexing rationale. README is stale: claims SQLAlchemy/Alembic and 18 tables although code uses PyMySQL, patches and 22 tables. No report or low/high-fidelity prototypes present. |
| Computer Architecture | 10% | Pass–Good (50–79) | **Partial** | Strong security controls in code: Werkzeug password hashing, CSRF, HttpOnly/Secure/SameSite cookies, parameterised SQL, input validation, Judge0 resource/network limits, rate limiting on `/api/run`, worker `SKIP LOCKED`. Gaps: no connection pooling, no caching, no professional WSGI/HTTPS deployment config in repo, no memory/CPU profiling or load-test results, no login rate limiting, in-memory rate limiter is per-process. |
| Testing and Quality Assurance | 10% | Good (60–79), not Excellent yet | **Partial** | 876 `def test_` functions across 66 test files covering routes, models, services, authorisation, hidden tests, scoring, sandbox, worker recovery, similarity, practice/discussion; pure unit tests pass. **Reproducibility issue:** full pytest run in this environment produced 222 passed and 988 setup errors because `codeexam_app` lacks CREATE/DROP privilege for `codeexam_test`. Also no coverage report/metrics, no CI workflow file (`.github/workflows` absent despite README claim), no defect log/defect-to-fix evidence, and no reflective testing-strategy write-up in a report. |
| Development Methodology and Project Management | 10% | Pass (50–59) at best | **Weak / partial** | `CodeExam_Project_Logs.txt` contains 38 user stories, priority hierarchy, story map, release plan and 5 sprint backlogs. Missing: Gantt chart, burndown chart, estimated vs actual progress, stand-up notes, sprint review/retrospective outcomes, adaptation/reflection. All sprint rows show status `Planned`; no actual completion records. No Trello export/link in repo. |
| Version Control and Collaboration | 10% | Good (60–79) | **Partial** | ~570 commits across all refs; six contributors with distributed commit counts (110, 57, 56, 52, 38, 30+26, 12 etc. via aliases); feature branches merged via pull requests (#70–#91 and more); mostly Conventional Commit-style messages (158 matching feat/fix/test/docs/etc.); PR-based workflow. Gaps for Excellent: very few human PR reviews/comment threads (per existing contribution review: 3 human reviews, 0 inline comments, 1 closed issue), most PR descriptions empty, no meeting logs/Trello evidence in repo, latest similarity work on branch not merged, untracked `full_backup.sql` in working tree, README claims CI/branch protection not verifiable in repo. |
| Individual Contribution | 30% | Repo activity supports Good–Excellent technical accounts | **Not met as submission** | No individual contribution write-ups anywhere. Highest-weighted criterion: each member must write their role, responsibilities, technical contribution, sprint participation and cross-references to commits/PRs/sprint records inside the group report. Git history shows verifiable work for all six members, but written accounts are absent. |
| Legal, Ethical, Social and Professional Practice | 10% | Marginal–Pass (40–59) | **Not met as submission** | Code/README contain good security, fairness guardrails, local-only similarity, human-in-loop AI, extra-time support and accessibility practices (ARIA, focus states, reduced motion). Missing: report section; privacy notice/consent/retention/rights; IP/licensing/attribution (no LICENSE or THIRD_PARTY_NOTICES, third-party deps/Monaco/fonts/Judge0 unused/unattributed); accessibility audit/statement; explicit recognised code of conduct linked to team behaviour; references; critical impact assessment. Landing page has unsupported/misleading claims (`FERPA & ISO 27001`, `100% Privacy & Data Sovereign Compliant`, `FERPA Data Agreement`, fabricated testimonials/metrics). See `legal-ethical-social-professional-assessment.md`. |

---

## 2. Required report structure — status

The brief requires a group report of **maximum 3,000 words** with the following structure. None of this exists as a report in the repository.

| Required section / artefact | Present in repo? | Notes |
|---|---|---|
| Cover Page | No | Not present as deliverable. |
| Table of Contents | No (README has one, but it is a plan, not a report) | README is 1,000+ lines / ~69 KB, far beyond 3,000 words and not in report format. |
| List of Figures | No | No report figures. |
| Introduction / Aim / Objectives / Problem Statement | Partial (plan content in README §1–3) | Not written as report sections; would need rewriting to 3,000-word limit. |
| Project Scope / Features and Functionalities | Partial (README §5–6) | 67 requirements listed in plan; 38 user stories in logs; mismatch not reconciled. |
| Development Methodology and Project Management | Partial (README plan + project logs) | Missing Gantt, burndown, retrospection and reflection in report. |
| System Design and Architecture (3-tier, MVC, low/high-fidelity prototype) | Partial | Architecture/state machine decisions in README; no ERD/class diagrams, no low/high-fi prototype section; `us21-frontend/` static prototype exists but not documented as a prototype. |
| Implementation and Integration | Partial | Code exists; no report write-up connecting implementation to integration. |
| Sprint Outcomes and Project Progress | Partial | Sprint backlogs exist, but no completed outcomes/actual progress or sprint reviews. |
| Testing and Quality Assurance | Partial | 876 tests exist; no coverage report, CI evidence, defect log, or report write-up. |
| Version Control and Collaboration | Partial | Git history/branches/PR merges exist; report section and review evidence lacking. |
| Individual Contributions | Missing | **30% weighting; absent entirely.** |
| Legal, Ethical, Social and Professional Issues | Missing as report; partial in repo | See legal/ethical assessment file. |
| Project Outcomes and Evaluation | Missing as report | No evaluation against objectives or user testing. |
| Conclusion | Missing | — |
| References | Missing | **Brief requires at least 15 academic sources, Coventry APA.** Repo contains no references/citations. |
| Appendices | Missing as submission | Should include GitHub link, demo video, Trello/Kanban board, project log, attendance/participation, sprint records, testing evidence, prototype evidence. Some raw material exists (repo, `CodeExam_Project_Logs.txt`, `judge0/linux_test_report.txt`) but is not assembled or linked as appendices; demo video and Trello export absent. |

---

## 3. Submission and evidence requirements — status

| Requirement | Status | Notes |
|---|---|---|
| Group Software Project and Codebase in version control | Present | GitHub repo with substantive Flask/MySQL/Jinja code and history. |
| Group Project Report, max 3,000 words, `.docx`/`.pdf` | **Absent** | No report file in repo. |
| File naming `NAME_studentID` | Cannot verify | Depends on submission file. |
| Individual Contributions section within report | **Absent** | Highest-weighted criterion (30%). |
| Project presentation and demo | Cannot verify | No demo video or presentation evidence in repo. |
| Minimum 15 high-quality academic sources, Coventry APA | **Not met** | 0 references present. |
| Appendices with GitHub link, demo video, Trello board, project log, attendance, sprint records, test evidence, prototypes | **Partial / mostly absent** | Some logs/artefacts exist; not packaged and several missing. |

---

## 4. Priority actions before submission

1. **Write and submit the 3,000-word group report** in the exact required structure with a cover page, TOC, list of figures, aim/objectives, scope, methodology, architecture/design (with 3-tier, MVC, ERD and low/high-fidelity prototypes), implementation/integration, sprint outcomes, testing/QA, version control/collaboration, individual contributions, legal/ethical/social/professional section, evaluation, conclusion, references and appendices.
2. **Write Individual Contribution sections for all six members (30%).** Each should state role, owned modules/features, specific technical contributions, challenges and fixes, sprint participation, and reference commit hashes/PR links/file paths. Cross-reference Trello/sprint records.
3. **Add at least 15 high-quality academic sources in Coventry APA**, including references used for technical choices, testing, Agile, and legal/ethical discussion (GDPR/UK DPA, WCAG, professional code, licence texts, software engineering sources).
4. **Fix reproducibility and test evidence:** grant the test DB user CREATE/DROP privileges for `codeexam_test` (or document setup), run `pytest`, record coverage (`pytest --cov=app`), and include a coverage/test summary. Add CI workflow only if it can be shown to run; otherwise remove/don't claim it.
5. **Complete process artefacts:** add Gantt chart, burndown chart, sprint review/retrospective outcomes (with adaptation evidence), and link or attach Trello/Kanban evidence; reconcile `CodeExam_Project_Logs.txt` (plans) with actual outcomes.
6. **Complete Legal/Ethical/Social/Professional section:** privacy notice/consent/retention/rights, licensing and attribution (`LICENSE`/`THIRD_PARTY_NOTICES` including Monaco, fonts, Judge0, Python deps), accessibility statement and WCAG audit, recognised code of conduct mapped to team behaviour, critical referenced risk/impact assessment, and correct misleading landing-page claims (`ISO 27001`, `FERPA`, `100% compliant`, fabricated testimonials/metrics).
7. **Reconcile the report with the real implementation:** README is a plan with stale claims (SQLAlchemy/Alembic, 18 tables, CI). Report should describe the actual PyMySQL raw-SQL layer, 22-table schema/patches, test suite, and actual deployment state honestly.
8. **Package appendices and demo:** GitHub link, demo video, Trello board link/export, project log, attendance records, sprint records, testing evidence, prototype evidence.
9. **Clean the git working tree before submission:** remove/ignore untracked `full_backup.sql`; merge or document the `feat/user-story-26-backend` similarity branch relative to `dev`/`main` so markers see the intended final state.

---

## 5. Overall assessment against the brief

- **Technical codebase:** substantial, multi-role Flask/MySQL/Jinja platform with sandboxed execution, grading worker, tests, version history and many implemented user stories. Supports **Good** marks for System Design/Implementation and Testing/QA, and **Pass–Good** for Computer Architecture and Version Control if written up with evidence.
- **Methodology/process:** has user stories and five sprint backlogs, but lacks Gantt/burndown/retrospectives/actuals, so likely only **Pass** at best unless corrected.
- **Individual contribution (30%):** currently **not met** as a submission because the written sections are missing; the underlying git activity is strong and can support high-band accounts once written.
- **Legal/ethical/social/professional (10%):** **partial / marginal–pass** at best; no report section and key legal/accessibility/licensing/code-of-conduct/reference evidence missing.
- **Report and references:** **not met** — no 3,000-word report with required structure and 0 of 15 required sources.

**Conclusion:** The codebase is a strong foundation, but the assignment brief is **not fully satisfied in the current repository** because the assessed report, individual contribution sections, references, appendices/demo evidence and several process/legal artefacts are missing or incomplete. Address the priority actions above before the 22 January 2027 deadline.
