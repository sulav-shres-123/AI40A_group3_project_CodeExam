# Legal, ethical, social and professional practice — report outline

**Word-count target:** 500-700 words within the 3,000-word group report  
**Source documents:** `DATA_INVENTORY.md`, `DATA_SUBJECT_REQUESTS.md`,
`ACCESSIBILITY.md`, `IMPACT_ASSESSMENT.md`, `PROFESSIONAL_CONDUCT.md`,
`THIRD_PARTY_NOTICES.md`, `REFERENCES.md`

## 1. Data privacy

CodeExam collects account identity (name, email, role), password hash, optional
profile photo, code submissions and snapshots, integrity events, similarity
records, audit entries and discussion posts. The `/privacy` route explains the
purpose, lawful basis, recipients and rights. Accounts are admin-created, so no
public sign-up is offered. The College acts as controller and the user-facing
notice identifies subject access, correction, export and deletion routes.

## 2. Security of user data

Passwords are hashed, session cookies are HttpOnly/Secure/SameSite, database
queries are parameterised and CSRF is enforced. Code execution uses Judge0 in a
network-free sandbox with resource limits. Hidden tests never reach the browser.
Role checks protect students and teachers from cross-access.

## 3. AI and academic integrity fairness

Similarity flags are advisory only. They never change a grade, notify a student,
or act without a teacher. A teacher sees evidence and records a decision. False
positives are acknowledged (short problems, starter code and textbook solutions).
Integrity events (tab switches, full-screen exits, paste attempts) are also
correlation, not proof.

## 4. Accessibility

The system targets WCAG 2.2 Level AA. It uses semantic HTML, labels, ARIA,
keyboard focus states, reduced motion and server-side extra-time grants.
Known limitations include Monaco editor accessibility and the live monitor.
The user-facing `/accessibility` statement records the target and feedback route.

## 5. Intellectual property and licensing

CodeExam is MIT licensed. Python dependencies, Monaco, Google Fonts and Judge0
are listed in `THIRD_PARTY_NOTICES.md`. Judge0 is GPLv3 and must be treated
according to its licence terms before distribution or modification.

## 6. Social impact and inclusion

Timed exams may disadvantage students with disabilities or poor connectivity;
extra time and untimed practice provide mitigations but do not remove all risk.
Privacy-motivated webcam monitoring was cut because it collects biometric data
and photographs people's homes. The system reduces surveillance but the digital
divide and language assumptions remain open issues.

## 7. Professional conduct

The team adopts ACM principles and cross-references BCS. Pull-request review,
Conventional Commits, secret hygiene, testing and human-review controls are
mapped to those principles in `PROFESSIONAL_CONDUCT.md`.

## 8. Critical evaluation

The project does not claim ISO 27001, FERPA, or 100% compliance. It has technical
controls and an ethical decision record, but it has not completed an independent
privacy impact assessment, WCAG audit or external penetration test. The next
step is a pilot with real users, followed by audit and accommodation updates.
