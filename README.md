# CodeExam

A coding exam platform that runs in the browser. Students write and run real code during an exam, and
the system grades it against hidden tests, so teachers no longer read handwritten code on paper. The
same editor and grading are used for practice and homework.

**Languages:** we built it with Python first. Other languages, such as Java, C, C++ and JavaScript, can be
added: Judge0 already supports them, and grading only compares a program's output with the expected output
(see [what adding one needs](docs/architecture.md#9-known-limits)).

**Stack:** Python · Flask · Jinja · MySQL 8 (PyMySQL) · Monaco editor · Pyodide · Judge0 · Waitress · Caddy

## What it does

| Student | Teacher | Admin |
|---|---|---|
| Takes a timed exam with auto-save and automatic submission at the deadline | Writes exams with visible and hidden tests | Creates accounts, or uploads a class list |
| Runs code in a real console, including `input()` | Watches an exam live and gives extra time | Manages classes and moves students |
| Sees results with partial credit | Reviews code, overrides marks and exports CSV | Reads the audit log |
| Does practice and homework, with AI hints | Sets homework and practice, and checks similar submissions | |

**The editor, in practice mode**

![A question on the left, the code editor with Run and Submit in the middle, and the hint assistant on the right](docs/images/practice-editor.png)

**A teacher's exams** (demo data)

![A teacher's exam list with a live exam, its countdown, and how many students have started](docs/images/teacher-exams.png)

## How it works

```mermaid
flowchart LR
    B[Browser] -- HTTPS --> C[Caddy] --> W["Flask in Waitress"]
    W --> DB[("MySQL: data and<br/>grading queue")]
    K["Grading worker"] --> DB
    K --> J["Judge0 sandbox"]
```

Submitting an answer only adds it to a queue, so a whole class can submit together. A separate worker
runs each answer in a sandbox with no network and strict limits, then saves the score.

**[Read the full design →](docs/architecture.md)**

## Run it on your computer

You need Python 3.11 or newer and MySQL 8.

1. **Install the packages** (PowerShell, in the project folder):

   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt -r requirements-dev.txt
   ```

2. **Create the databases** in MySQL as an administrator, with your own password:

   ```sql
   CREATE DATABASE codeexam_dev  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE DATABASE codeexam_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'codeexam'@'localhost' IDENTIFIED BY 'choose-a-password';
   GRANT ALL ON codeexam_dev.*  TO 'codeexam'@'localhost';
   GRANT ALL ON codeexam_test.* TO 'codeexam'@'localhost';
   ```

3. **Add your settings:** copy `.env.example` to `.env`, then fill in `SECRET_KEY` and `MYSQL_PASSWORD`.

4. **Start the website:**

   ```powershell
   python run.py
   ```

   Open http://127.0.0.1:5000. The first start creates the tables and adds demo classes, exams and
   students. For one simple account of each role, run `python -m database.seed_users`, which prints the
   sign-in details.

5. **To grade submissions**, set up [Judge0](judge0/README.md) and start the worker in a second terminal:

   ```powershell
   python -m worker.run
   ```

   Everything except grading and **Run sample tests** works without this step.

To run it as a real HTTPS site, see [docs/deployment.md](docs/deployment.md).

## Tests

```powershell
pytest                                   # everything
pytest tests/test_auth.py                # one file
python -m scripts.load_test              # 30 students submitting together (needs Judge0)
python -m scripts.page_test              # page speed, with and without the connection pool
```

Tests use only the `codeexam_test` database, which is emptied each time. The sandbox tests are skipped
when Judge0 is off. The load test's results are in [docs/results](docs/results/README.md).

## Where things are

| Folder | Contents |
|---|---|
| `app/routes`, `app/controllers` | URLs and what answers them |
| `app/services` | Exam rules: deadlines, scoring, similarity, sandbox |
| `app/models` | One class per table, with its SQL |
| `app/templates`, `app/static` | Pages, styles and JavaScript |
| `worker` | The grading worker |
| `database` | `schema.sql`, later changes in `patches/`, and demo data |
| `judge0`, `deploy` | Sandbox and HTTPS settings |
| `docs` | Design, guides, measurements and legal documents |

## Documentation

| I want to | Read |
|---|---|
| Use the site | [User guide](docs/user-guide.md) |
| Understand the design | [System design](docs/architecture.md) and [computer architecture](docs/computer-architecture.md) |
| Look up an endpoint or a table | [API](docs/api.md) and [database](docs/database.md) |
| Change the code | [Contributing](CONTRIBUTING.md) and [testing](docs/testing.md) |
| Run it for other people | [Deployment](docs/deployment.md) and [security policy](SECURITY.md) |
| See what changed | [Changelog](CHANGELOG.md) |

## What the exam checks can and can't do

CodeExam records when a student leaves full screen, switches tab or tries to paste. **These are signals
for a teacher, not proof of cheating.** A second device or a phone defeats them all. No signal, and no
similarity score, ever changes a mark or locks a student out: a person always decides.

We chose not to use webcam monitoring. It would collect images of students and their homes, and it still
can't see a phone under the desk.

AI hints are available only in practice and homework. The exam page doesn't contain the assistant, and
the server refuses hint requests from a student who has an exam in progress.

## Privacy, law and ethics

The site has its own [privacy notice](app/templates/privacy.html) at `/privacy` and accessibility statement
at `/accessibility`.

| Document | What it covers |
|---|---|
| [Data inventory](docs/legal/data-inventory.md) | What data we keep, why, and for how long |
| [Data requests](docs/legal/data-requests.md) | How someone sees, corrects or deletes their data |
| [Impact assessment](docs/legal/impact-assessment.md) | Who could be harmed, how likely it is, and what we do about it |
| [Accessibility](docs/legal/accessibility.md) | Our WCAG 2.2 AA target, how we test, and known gaps |
| [Professional conduct](docs/legal/professional-conduct.md) | How the ACM and BCS codes apply to our work |
| [References](docs/legal/references.md) | Our sources |
| [Licence](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) | Our licence, and those of the software we use |
