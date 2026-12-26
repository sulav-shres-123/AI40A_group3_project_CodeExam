# Data inventory

**CodeExam** — Softwarica College of IT & E-Commerce  
**Date:** 26 December 2026

## Purpose

This inventory answers the data-protection questions in the assessment:
what personal data is collected, why, who sees it, and how long it is kept.
The `/privacy` notice is the user-facing summary of this inventory.

| Data category | Fields / examples | Purpose | Lawful basis | Recipients | Retention |
|---------------|-------------------|---------|--------------|------------|-----------|
| Account identity | Name, email, role | Account and role management | Contract / public task | User, teachers, administrators | Enrolment + College schedule |
| Authentication | Password hash | Login | Contract / public task | System only | While account is active |
| Profile | Optional photo | Recognition in class UI | Legitimate interest / user choice | Classmates and staff | Until removed or account closed |
| Course work | Code, autosave snapshots, test results, scores | Exam, practice, homework | Contract / public task | Student, teacher, admin | Enrolment + College schedule |
| Human grading | Teacher override and comment | Review and final grade | Contract / public task | Student, teacher | Enrolment + College schedule |
| Integrity events | Tab switch, full-screen exit, paste attempt, reconnect | Academic-integrity review | Legitimate interest | Teacher / admin | One academic year |
| Similarity records | Similarity score, flagged pair, review decision | Human anti-plagiarism review | Legitimate interest | Teacher / admin | One academic year |
| Audit log | Account / grade / extra-time changes | Accountability | Legal obligation / legitimate interest | Administrators | Two years |
| Discussion posts | Message, author, timestamp | Class communication | Contract / public task | Class members | Enrolment + College schedule |

## Third-party and infrastructure recipients

| Service | Data sent | Purpose | Action |
|---------|-----------|---------|--------|
| MySQL | Database records above | System storage | Keep server private; restrict accounts |
| SMTP provider | Name, email, temporary password | Account mail | Contract / configuration; no marketing |
| Google Fonts | IP address / technical request metadata | Font delivery | Privacy notice disclosed |
| jsDelivr (Monaco) | IP address / technical request metadata | Editor delivery | Privacy notice disclosed |
| Judge0 | Code and test input/output sent locally | Code execution | Network-disabled sandbox; no external student PII |
| Planned LLM provider | Practice hint context only (future) | Optional hint generation | Not enabled today; consent / privacy review before activation |

## Deletion and export

The College should provide a data-request process that verifies identity and
records the request. The system can export account and course-work records.
Where retention is legally required (for example an examination record), the
request is answered with a justification for the retained data rather than an
implied universal deletion promise.
