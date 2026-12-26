# Security policy

## Reporting a problem

Please **don't open a public issue** for a security problem. On GitHub, use **Security → Report a
vulnerability** if it is available, or contact a member of the project team directly.

Include what you did, what happened, and what you expected. Don't test on accounts or exams that aren't
yours, and don't include other people's data in the report.

CodeExam is a student project, so we can't promise a response time. We fix problems on `dev` first and
then release them to `main`. Only the latest version is supported.

## How the system is protected

| Area | Protection |
|---|---|
| Student code | Runs only in Judge0, with no network and with limits on time, memory and processes |
| Passwords | Stored as salted hashes. Temporary ones must be changed at first sign-in |
| Sign-in | Repeated failures are blocked for 5 minutes. The message never says which part was wrong |
| Sessions | The cookie can't be read by scripts and is sent only over HTTPS in production |
| Requests | CSRF tokens, role checks on the server and `%s` placeholders in every query |
| Pages | Escaped output and a Content-Security-Policy |
| Hidden tests | Never included in a reply to a student |
| Accountability | Account, class, grade and extra-time changes go to an audit log that the site can't edit |

The threats we considered, with the test that proves each defence, are in
[docs/computer-architecture.md](docs/computer-architecture.md#7-threats-and-defences).

## Known limits

- A student with a second device can still look up answers. The full-screen, tab and paste checks are
  signals, not barriers.
- The sign-in and run limits are kept in memory, so they reset when the website restarts.
- There has been no independent security test.

## Running it safely

Follow [Before opening the site to others](docs/deployment.md#before-opening-the-site-to-others). Most
importantly, change every demo password: they are written in this repository.
