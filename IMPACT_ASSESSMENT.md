# Risk and impact assessment

**CodeExam** — Softwarica College of IT & E-Commerce  
**Scope:** legal, ethical, social and professional impact on students and staff  
**Date:** 26 December 2026  
**Owner:** College IT administrator / project team

This is a systematic ethical and social impact assessment. It is distinct from
the delivery risk register and the security threat model (which cover project
delivery and technical security risks). Each harm identifies who is affected,
likelihood, severity, mitigation and owner.

| # | Harm | Who is affected | Likelihood | Severity | Mitigation | Owner |
|---|------|-----------------|------------|----------|------------|-------|
| 1 | False similarity accusation affects a grade or reputation | Students | Medium | High | Scores are advisory only; never auto-grade or notify students; teacher reviews and decides; automatic score kept beside override; decision audited | Teacher / project team |
| 2 | Privacy breach of student accounts, photos, code or integrity logs | Students, teachers | Low | High | Passwords hashed; HttpOnly/Secure/SameSite cookies; parameterised SQL; role-based access; audit log; privacy notice and subject rights | IT administrator |
| 3 | Inaccessible timed exam disadvantages disabled students | Students with access needs | Medium | High | Extra time granted server-side; WCAG 2.2 AA target; keyboard/screen-reader support; accommodation route via teacher | Teacher / IT administrator |
| 4 | Exclusion from device / internet / English-language assumptions | Students with poor connectivity or devices; non-native English speakers | Medium | Medium | Practice bank untimed; hints in practice; homework with due dates; no public sign-up (accounts managed by College) | College |
| 5 | Surveillance effects on students (being watched during exams) | Students | Low | Medium | No camera or microphone; integrity events logged only within the exam tab; students told before they start | Project team |
| 6 | External data transfer to CDNs (Google Fonts, jsDelivr/Monaco) | All users | Medium | Low | Privacy notice lists third-party recipients; they receive technical data (IP) only, not personal data from CodeExam | Project team |
| 7 | Planned hosted LLM API for practice hints sends code/data externally | Students using hints | Low (future feature) | Medium | Not enabled today; when enabled, privacy notice will be updated and consent obtained | Project team |
| 8 | Automated flag over-reliance by teachers | Students | Medium | High | Flags are advice; teacher decision required and audited; students never see flags | Teachers |
| 9 | Data loss (submissions, autosave) | Students | Low | High | Code stored as queued before reply; sandbox retry; server-side deadline submission even if tab closed | Project team |
| 10 | Temporary password / account email exposure | Students | Low | Medium | Mailer used only for temporary passwords and account emails; sent via College SMTP | IT administrator |

## Review

Review this assessment at least once per academic year, and whenever a new
feature (for example an LLM hint provider) is added. Update likelihood and
severity as evidence accumulates.
