# Professional code of conduct

**CodeExam project team** — Softwarica College of IT & E-Commerce  
**Adopted code:** ACM Code of Ethics and Professional Conduct (2018), with
reference to the BCS Code of Conduct  
**Date:** 26 December 2026

## 1. Code adopted

The team adopts the **ACM Code of Ethics and Professional Conduct (2018)** as
its reference framework, and cross-references the **BCS Code of Conduct** where
relevant. These codes are published by the Association for Computing Machinery
and the British Computer Society respectively; the full texts are available on
the ACM and BCS websites.

The code is not a licence for the software (see `LICENSE` and
`THIRD_PARTY_NOTICES.md`). It is a statement of how the team intends to work
and handle data.

## 2. Mapping principles to team practice

| ACM principle | What the team did in CodeExam |
|---------------|-------------------------------|
| 1.1 Contribute to society and human well-being | Built a grading platform that gives students partial credit and lets a teacher override the automatic score, so a single test failure cannot unfairly fail a student. |
| 1.2 Avoid harm | Cut webcam/microphone monitoring with a written reason (biometric data, photographing homes, weak deterrence). No camera or microphone is used. |
| 1.3 Be honest and trustworthy | Landing page makes no invented metrics, testimonials or certification claims. Compliance claims such as ISO 27001 / FERPA / "100% compliant" were removed because they cannot be substantiated. |
| 1.4 Be fair and take action not to discriminate | Similarity scores are advisory only, never auto-grade, never notify students, require a recorded teacher decision. Extra time is granted server-side for students who need it. |
| 1.5 Respect privacy | No public sign-up; accounts are admin-created. A privacy notice describes data collected, lawful basis, retention and rights. Passwords are hashed; session cookies are HttpOnly/Secure/SameSite. |
| 1.6 Honor confidentiality | Student code, photos and integrity logs are only visible to the student's teacher, classmates (as shared) and College administrators. |
| 2.1 Strive to achieve high quality, effective and dignified code | 876 automated tests covering routes, models, authorisation, scoring, sandboxing and similarity; parameterised SQL; CSRF protection; code review via pull requests. |
| 2.2 Maintain integrity in review | Pull-request workflow; PRs are reviewed before merge; Conventional Commit messages; branch-based feature work. |
| 3.1 Articulate social responsibilities | Documented the social impact of timed exams, similarity accusations and surveillance in the impact assessment (`IMPACT_ASSESSMENT.md`). |
| 3.2 Manage personnel and resources | Five sprint backlogs with user stories; AGENTS.md records working rules; changes are tracked in git with traceable commit history. |

## 3. Team conduct and data-handling responsibilities

- **Review before merge:** no change lands on `develop` without a pull request and review.
- **No secrets committed:** credentials come from `.env` / `config.py`; `.env` is never committed. `SECRET_KEY` is required.
- **Data minimisation:** only data needed to run exams is collected (see the privacy notice). Webcam data is deliberately not collected.
- **Human-in-the-loop:** automated flags (similarity, integrity events) are advice. A teacher makes the final decision and it is audited.
- **Honest reporting:** the README is treated as a plan and is kept consistent with the actual implementation (raw PyMySQL/SQL, 22 tables, not SQLAlchemy/Alembic).

## 4. References

- ACM Code of Ethics and Professional Conduct, 2018.
  https://www.acm.org/code-of-ethics
- BCS Code of Conduct.
  https://www.bcs.org/membership/member-benefits/bcs-code-of-conduct/
