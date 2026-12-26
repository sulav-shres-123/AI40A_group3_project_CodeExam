# Changelog

The main changes in each sprint. The format follows [Keep a Changelog](https://keepachangelog.com).

## Unreleased: Sprint 5 (20 to 26 December 2026)

### Added

- Class discussion boards with replies and editing (US-34)
- Homework that students can leave and return to, with late work accepted (US-32)
- Teacher pages for homework, with a table of who has tried what (US-31)
- Practice questions written by students and approved by a teacher (US-33)
- AI hints in practice and homework, never in exams (US-35)
- Similarity detection to help teachers review answers (US-26)
- Privacy notice and accessibility statement
- A pool of reusable database connections, which made pages more than twice as fast
- Running the site over HTTPS with Caddy and Waitress
- Load, page-speed and index measurements, with their results
- GitHub runs every test for each pull request
- A [test report](docs/results/test-report.md) with coverage and the defects we fixed
- The impact assessment covers bias and fairness, with sources

### Changed

- New design across every page
- The grading worker writes a proper log with times and levels
- The tests run faster, because the database is built once instead of for every test
- The front page explains that Python is the first language and that others can be added
- **Live Monitor** opens the last exam when none is live, instead of returning to the dashboard

### Fixed

- Submissions failed with a database deadlock when a whole class submitted together
- Submissions used up all their grading attempts while Judge0 was off
- An answer could be submitted twice when the deadline passed during a submit
- The privacy page didn't open. It and the accessibility page are now in the account menu

### Security

- Limited repeated sign-in failures
- Added a Content-Security-Policy and other security headers
- Exported CSV cells can no longer run as spreadsheet formulas
- Profile photos can be opened only after signing in

## Sprint 4 (13 to 18 December 2026)

- Resume an interrupted exam with the same code and deadline (US-17)
- Extra time for a student, before or during an exam (US-09)
- Partial credit and clear failure statuses (US-22)
- Submission review (US-23), score overrides (US-24), and results with CSV export (US-28)
- Integrity events during an exam (US-25) and the live monitor (US-27)
- Practice question bank (US-30)
- Live Python console in the browser, with `input()` (US-15)
- Emails with sign-in details for new accounts (US-29)

## Sprint 3 (6 to 11 December 2026)

- Exam editor (US-14), auto-save (US-16) and submitting an exam (US-18)
- Server-side timer with automatic submission (US-19)
- Grading queue and worker (US-20)
- Shared parent classes for models, controllers and routes

## Sprint 2 (29 November to 4 December 2026)

- Hidden tests (US-06), editing and archiving exams (US-03), exam list (US-10)
- Class lists from a CSV file (US-07), publishing exams to classes (US-08)
- Starting an exam (US-12) and moving between questions (US-13)
- Only admins create accounts and change class lists

## Sprint 1 (22 to 27 November 2026)

- Sign-in for teachers and students (US-01, US-11), and users and classes (US-29)
- Creating exams, questions and sample tests (US-02, US-04, US-05)
- Judge0 sandbox (US-21)
