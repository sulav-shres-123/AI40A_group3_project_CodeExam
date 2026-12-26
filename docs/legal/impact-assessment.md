# Ethical and social impact assessment

Who CodeExam could harm, how, and what we do about it. Security threats are covered separately in
[computer-architecture.md](../computer-architecture.md#7-threats-and-defences).

**Date:** 26 December 2026. Likelihood and severity are the project team's judgement. Full details of the
sources are in [references.md](references.md).

## Why we wrote this

The GDPR asks for an impact assessment before personal data is used in a way that is likely to put people at high
risk (Regulation (EU) 2016/679, Art. 35). CodeExam records how students behave during an exam and compares their code,
and students can't easily refuse, so we treated it as high risk. The ACM Code of Ethics (2018) also asks computing
professionals to avoid harm (1.2), to be fair (1.4) and to respect privacy (1.6).

## Possible harms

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

## Bias and fairness

A rule can treat everyone the same and still be harder on some students. We looked for that in each part that times,
watches or compares students.

| Part | Who it may be unfair to | Why | What we do | What remains |
|---|---|---|---|---|
| Similarity score | Students answering short or standard questions | There are few ways to write a short answer, so honest answers look alike | Starter code is removed. The check is off by default, and the teacher chooses the questions | Answers under 30 tokens are marked as low confidence inside the calculation, but the teacher's page doesn't show it yet |
| Reconnect events | Students with poor internet or an old laptop | Each lost connection is recorded, although they did nothing wrong | Events never change a mark. Opening the exam for the first time isn't counted | The teacher sees a count, not the reason |
| Time limit | Students with a disability, and those reading in a second language | A time limit partly measures speed | Extra time can be set before or during the exam | The student has to ask, and the teacher has to agree |
| English only | Students who are more fluent in Nepali or another language | They must understand the question as well as solve it | Short, plain wording | No translation, and we haven't measured the effect |
| AI hints | Students who write in weaker English | The reply depends on how the question is asked | Hints are optional and never affect a mark | We haven't compared the quality of hints between groups |

**Time.** Gernsbacher et al. (2020) argue that time-limited tests are less valid, less inclusive and less fair than
untimed ones. We kept a limit because the teachers' exams have one, and made extra time a normal feature instead of an
exception. WCAG 2.2 (success criterion 2.2.1) also expects time limits to be adjustable where possible.

**Similarity.** Students can hide copying in many ways, and detection tools differ in how well they find it (Novak et
al., 2019). A high score therefore doesn't prove copying, and a low score doesn't prove honesty.

**Trusting the computer.** People can rely too much on automated advice. Goddard et al. (2012) reviewed 74
papers, with a focus on health care, and list training and making users accountable among the ways to reduce this. In CodeExam the
teacher sees both answers beside the score, must record a decision, and has that decision saved in the audit log.
Under the GDPR (Art. 22), people also have a right not to be subject to important decisions made only by a computer.

**What we haven't done.** We have no data about students' language, disability or connection, and we didn't collect any
for this project. So we can't say whether flags fall more often on one group. A school using CodeExam should check this
after its first few exams.

## What we decided not to build

**Webcam monitoring.** It would record students and their homes, and it still can't see a phone under the desk.
Coghlan et al. (2021) discuss how exam supervision technology affects fairness, privacy and trust. For us the harm was
certain and the benefit small.

**Automatic penalties.** No code can lower a mark or lock out a student because of a similarity score or an event.

## What we would do next

1. Show teachers when an answer is too short for its similarity score to mean much.
2. Show how long a student was disconnected, so poor internet doesn't look like cheating.
3. Ask students with access needs to try an exam before a school uses it.

## Review

Review this once a year, and whenever a feature starts using personal data in a new way.
