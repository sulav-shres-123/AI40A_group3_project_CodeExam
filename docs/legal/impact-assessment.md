# Ethical and social impact assessment

Who CodeExam could harm, how, and what we do about it. Security threats are covered separately in
[computer-architecture.md](../computer-architecture.md#7-threats-and-defences).

**Date:** 26 December 2026. Likelihood and severity are the project team's judgement.

| # | Possible harm | Who | Likelihood | Severity | What we do | What remains |
|---|---|---|---|---|---|---|
| 1 | A similarity score leads to a false accusation | Students | Medium | High | Off by default. It never changes a grade or tells a student. A teacher reads both answers and records a decision | A teacher may still trust the number too much |
| 2 | Teachers treat tab switches as proof of cheating | Students | Medium | High | The site calls them signals. No event changes a mark | Same as above |
| 3 | Accounts, code or exam records leak | Everyone | Low | High | Hashed passwords, role and ownership checks, protected cookies, audit log | No independent security test |
| 4 | A timed exam is unfair to a student who needs longer | Students with access needs | Medium | High | Teachers can give extra time before or during an exam | The editor isn't fully tested with screen readers |
| 5 | A poor connection or no laptop puts a student behind | Students | Medium | Medium | Auto-save, resuming, and homework that accepts late work | The countdown continues while a student is offline |
| 6 | The interface is only in English | Students | Medium | Medium | Short, plain wording | No translation |
| 7 | Students feel watched | Students | Medium | Medium | No camera or microphone. Events are recorded only during the exam, and students are told first | Being timed and monitored is still stressful |
| 8 | Code is sent to an outside AI service for a hint | Students in practice and homework | High when hints are used | Medium | No name or email is sent. The panel says so first. Hints are optional | We don't control how the provider handles the text |
| 9 | Students rely on hints instead of learning | Students | Medium | Medium | Hints never give the solution, are limited in number and are blocked in exams | Students can use other AI tools |
| 10 | jsDelivr sees users' IP addresses | Students using the editor | High | Low | Used only on editor pages, and listed in the privacy notice | Hosting the files ourselves would remove this |
| 11 | Submitted work is lost | Students | Low | High | Answers are saved before we reply. The server submits at the deadline. System faults never score 0 | Backups depend on whoever runs the site |
| 12 | A temporary password is seen by someone else | New users | Low | Medium | It must be changed at first sign-in, and is never stored in plain text or logged | Email isn't a private channel |

## What we decided not to build

**Webcam monitoring.** It would record students and their homes, and it still can't see a phone under the desk.
The harm is certain and the benefit is small.

**Automatic penalties.** No code can lower a mark or lock out a student because of a similarity score or an event.

## Review

Review this once a year, and whenever a feature starts using personal data in a new way.
