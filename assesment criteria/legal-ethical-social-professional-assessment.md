# Assessment: Legal, Ethical, Social and Professional Practice (10%)

**Date:** 24 December 2026  
**Scope reviewed:** `README.md`, `md files/similarity-detection.md`, `CodeExam_Project_Logs.txt`, `AGENTS.md`, application code, templates, CSS, database schema, and landing-page content.

## Verdict

**Not fully fulfilled — partial.**

On the rubric's four bands, the project currently sits between **“issues name-dropped”** and **“relevant issues identified with good analysis”**. It contains strong material around fairness and technical security, but **does not satisfy the highest band** and is missing several items required even for the third band (notably licensing, privacy notices/consent, and a written accessibility analysis).

There is also **no report or presentation deliverable in the repository** — only the project plan (`README.md`), the similarity design document (`md files/similarity-detection.md`), project logs, and code. If this criterion is assessed from a written report, that report is not present here.

---

## Rubric mapping

| Criterion / expected element | Status | Evidence and gaps |
|---|---|---|
| Data protection (GDPR) as it applies to stored user data | Partial | Privacy-motivated cut of webcam monitoring, security threat model, local-only similarity comparison. Missing data inventory, lawful basis, consent, privacy notice, retention/deletion, rights process, and controller/processor roles. |
| Security of stored data | Good | Threat model (`README.md:803-820`), password hashing, CSRF, HttpOnly/Secure/SameSite cookies, parameterised SQL, authz checks/tests, hidden tests never serialised, sandbox isolation. |
| Privacy notices / informed consent | Missing | No privacy notice page or route. Only similarity privacy text (`app/controllers/teacher_controller.py:166-167`). Accounts are admin-created; no user acknowledgement of data processing. |
| Accessibility (basic) | Partial | Good implementation signals in code: semantic HTML, `lang="en"`, labels, ARIA roles/live regions, `:focus-visible` styles, `prefers-reduced-motion`, keyboard-operable console resizer. Missing WCAG target, audit, accessibility statement, manual screen-reader/keyboard test record, and known limitations. Extra time for accessibility needs (`README.md:210`) is an accommodation, not a full accessibility analysis. |
| Licensing / attribution of open-source dependencies | Missing | No `LICENSE` file, no `THIRD_PARTY_NOTICES`, no attribution. Dependencies in `requirements.txt`; Monaco loaded via jsDelivr (`app/templates/student/exam_workspace.html:510-512`); Google Fonts (`app/templates/landing.html:4`); self-hosted Judge0 has copyleft obligations. |
| Bias / fairness | Partial–good | Similarity score is advisory only, false positives acknowledged (short problems, starter code, textbook solutions), teacher reviews before consequences, teacher override with comment, partial credit, AI flags never act automatically (`README.md:703,738,757`; `md files/similarity-detection.md:36,53-60`). Missing broader bias analysis: digital divide, device/internet assumptions, language, LLM bias, accessibility of timed exams, impact on marginalised students. |
| Risk / impact assessment | Partial | Risk register (`README.md:960-976`) and threat model (`README.md:803-820`) exist, but are largely project-delivery/security risks. Missing a systematic ethical/social impact assessment: what could go wrong, for whom, likelihood/impact, mitigation and owner. |
| Professional codes of conduct linked to team behaviour | Missing | No reference to BCS, ACM, IEEE-CS/ACM Software Engineering Code, or institutional policy. Team practices (branch protection, PR review, Conventional Commits, `AGENTS.md`, tests) exist but are not explicitly linked to a professional code, and there is no reflection on team conduct or data-handling responsibilities. |
| Reflection on social impact and inclusion | Partial / weak | Problem framing notes handwriting penalties and grading fairness; extra time and no-webcam stance are social positives. Little critical reflection on exclusion, equity, surveillance effects, or negative social impacts. |
| Well-referenced evaluation / factual accuracy | Missing / at risk | No citations to legislation, standards, codes, or licences. Landing page contains unsupported and potentially misleading claims: `FERPA & ISO 27001` (`app/templates/landing.html:42`), `100% Privacy & Data Sovereign Compliant` (`:134`), `FERPA Data Agreement` (`:203`), GDPR/FERPA “legal exposure” (`:133`), and invented testimonials/metrics presented as real (`:160-200`). |

---

## What is genuinely present

1. **Privacy-motivated feature decision.** Webcam monitoring was cut with reasoned justification: biometric data, no institutional data-protection agreement, photographing homes/families, and weak cheating deterrence (`README.md:759-768`).
2. **Security-by-design and data minimisation.** Threat model covers sandbox escape, hidden-test leakage, deadline tampering, cross-student access, credentials, CSRF, cookies, XSS, and exam leakage (`README.md:803-820`). Similarity detection runs locally with no external API and is scoped to the owning teacher/admin (`md files/similarity-detection.md:53-60`).
3. **Fairness guardrails.** Similarity flags never notify students, never change grades automatically, and require a recorded teacher decision. AI-assisted flags are advisory and enforced in code (`README.md:738`). Teacher overrides preserve the auto-score beside the human score.
4. **Accessibility practices in the UI.** Templates include ARIA labels, live regions, semantic labels, focus-visible styling, and reduced-motion support. Extra time is recalculated server-side and audited.
5. **Professional engineering workflow.** `AGENTS.md`, branch/PR review conventions, Conventional Commits, and an explicit testing strategy demonstrate professional practice.

---

## Gaps that prevent full compliance

1. **No privacy notice, informed consent, retention policy, or data-subject rights process.**  
   The system stores names, emails, password hashes, optional profile photos, code, autosave snapshots, integrity events (tab switches, full-screen exits, paste attempts), audit logs, similarity records, and discussion posts. There is no written explanation of what is collected and why, lawful basis, controller identity, retention periods, deletion/export rights, or user consent/acknowledgement. The mailer sends temporary passwords and account emails (`app/services/mailer.py`), but the privacy implications are not documented.

2. **Licensing and attribution are entirely absent.**  
   There is no project licence and no third-party licence notice. Runtime dependencies (Flask, Werkzeug, Jinja, PyMySQL, Pillow, Flask-WTF, WTForms, requests, python-dotenv, cryptography), Monaco (MIT), Google Fonts (SIL OFL), and self-hosted Judge0 (GPLv3) are all used without attribution or licence analysis. This alone fails the "licensing of third-party libraries used" expectation.

3. **Accessibility is implemented in places but not evaluated or documented.**  
   No WCAG 2.2 AA target, audit report, accessibility statement, contrast check, keyboard-only test record, screen-reader testing, or known-limitations list. Monaco editor accessibility and timed-assessment accommodations need explicit consideration. The criterion asks for accessibility features implemented *and* analysed.

4. **No professional code of conduct linked to team behaviour.**  
   The repo has process conventions, but no named professional code (BCS Code of Conduct, ACM Code of Ethics, IEEE-CS/ACM Software Engineering Code) and no mapping of its principles to how the team actually worked, handled data, reviewed code, or resolved conflicts.

5. **No genuine, critical impact assessment.**  
   `README.md:960-976` is a delivery risk register, not a legal/ethical/social impact assessment. It does not systematically identify who could be harmed, likelihood/severity, and mitigation for:
   - false similarity accusations and their effect on students;
   - privacy breach of student accounts, photos, code, or integrity logs;
   - inaccessible timed exams;
   - exclusion from device/internet/English-language assumptions;
   - external data transfers to CDNs and a planned hosted LLM API;
   - automated flag over-reliance.

6. **Limited reflection on social impact and inclusion.**  
   Fairness motivations are present, but there is no critical reflection on inclusion, equity, surveillance effects on students, or the limits of the system.

7. **No references and risky factual claims.**  
   There are no citations to GDPR/UK DPA, WCAG, professional codes, licence texts, or academic sources (e.g. MOSS/winnowing). The landing page makes unverified compliance/certification claims and presents fabricated testimonials and metrics as real. Under the rubric's lowest band ("issues are factually wrong" / "name-dropped"), these claims should be removed or clearly labelled as illustrative demo content.

---

## What to add to satisfy the criterion

1. **Write a dedicated Legal, Ethical, Social and Professional Practice report section** with properly cited references (GDPR/UK DPA 2018 or applicable jurisdiction, WCAG 2.2, licence texts, professional code, MOSS/winnowing papers).
2. **Add a data inventory and privacy notice:** categories of personal data, purpose, lawful basis, retention, recipients (SMTP provider, Google Fonts/jsDelivr, planned LLM provider), subject rights, and a consent/acknowledgement step at first login. Ensure users can request export/deletion.
3. **Add `LICENSE` and `THIRD_PARTY_NOTICES.md`** covering all Python dependencies, Monaco, fonts, and Judge0's GPL obligations; state the project's own licence and attribution.
4. **Add an accessibility statement and WCAG 2.2 AA audit:** automated and manual checks, keyboard/screen-reader results, known limitations, and the extra-time accommodation policy.
5. **Add a risk/impact assessment table:** harm, who is affected, likelihood, severity, mitigation, owner — covering privacy, false-positive similarity flags, automated decisions, accessibility, data loss, and third-party data transfers.
6. **Adopt and reference a professional code of conduct** (e.g. BCS or ACM/IEEE-CS), map each relevant principle to concrete team behaviour, and include a short reflection on team practice, data responsibilities, and social impact/inclusion.
7. **Correct the landing page:** remove `ISO 27001`, `FERPA Data Agreement`, and `100% Privacy & Data Sovereign Compliant` claims; label testimonials/statistics as illustrative or remove them; explain which privacy law actually applies.

---

## Bottom line

The project shows good ethical instincts and several concrete safeguards, especially technical security, local-only similarity analysis, human-in-the-loop grading guardrails, and UI accessibility practices. However, in its current state it **does not fully meet the assessment criterion**: it lacks privacy notices/consent, licensing and attribution, an accessibility evaluation, explicit professional-code linkage, a genuine referenced impact assessment, and it contains unsupported compliance claims. It currently sits in the lower-middle bands and would need the additions above to reach the top band.

---

## Official brief alignment (ST4005CMD Integrative Project — CW Sep 2026)

The brief's criterion wording is: *"Report should cover data privacy, security of user data, IP/licensing of third-party code, and accessibility. Marks increase with specificity: connecting each issue to a concrete system decision rather than listing concepts abstractly. Best responses include critical, referenced evaluation linked to a recognised code of conduct."*

- **Report section:** absent — there is no 3,000-word report in the repository, so this criterion cannot currently be awarded on the written deliverable.
- **Data privacy:** partial — webcam cut, local-only similarity and privacy note exist, but no data inventory, privacy notice, consent, retention or rights process.
- **Security of user data:** good — password hashing, CSRF, secure cookies, parameterised SQL, authorisation tests, sandbox/resource isolation; missing written threat model/risk narrative linking controls to decisions.
- **IP/licensing of third-party code:** missing — no project `LICENSE`, no `THIRD_PARTY_NOTICES`, no attribution for Python dependencies, Monaco, Google Fonts or Judge0.
- **Accessibility:** partial — ARIA/labels/focus/reduced-motion and extra-time support in code; no WCAG audit, statement or documented evaluation.
- **Critical referenced evaluation + recognised code of conduct:** missing — no references (brief also requires minimum 15 academic sources, Coventry APA) and no BCS/ACM/IEEE-CS code of conduct linked to team behaviour.
- **Factual accuracy:** at risk — landing page claims (`ISO 27001`, `FERPA & ISO 27001`, `100% Privacy & Data Sovereign Compliant`, `FERPA Data Agreement`, fabricated testimonials/metrics) are unsupported and should be corrected before submission.

See `assignment-brief-compliance-check.md` for the full brief-level findings and priority actions.
