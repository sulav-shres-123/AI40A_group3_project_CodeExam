# CodeExam US-21: Testing the Judge0 Sandbox on Your Linux Laptop

Hi! Thanks for helping. This explains what US-21 is, why it can't be tested on my Windows laptop, and how to test it on yours. There's **one script that does almost everything**. It takes about **30–45 minutes**, mostly downloads and possibly one reboot.

You don't need MySQL running for this. You need: Linux, your copy of our repo, internet, and `sudo`.

*Last updated: 29 Nov 2026. Judge0 has been removed from my Windows laptop; all Judge0 testing now happens on Linux with `judge0/setup_linux.sh`.*

> **Quick version** (details below):
> ```bash
> cd <your AI40A_group3_project_CodeExam folder>
> git fetch origin && git switch US-21-frontend && git pull
> bash judge0/setup_linux.sh        # if it asks you to reboot or re-login, do it, then run it again
> ```
> Then send me `judge0/linux_test_report.txt`. Stop Judge0 afterwards with `bash judge0/setup_linux.sh --stop`.

---

## 1. What this is about (2-minute read)

**US-21 "Isolated Execution":** CodeExam grades students by **running their Python code**. Running unknown code on our server is dangerous (it could delete files, freeze the server, use the internet, or launch a "fork bomb" that copies itself until the machine crashes). So the code is sent to **Judge0**, an open-source sandbox that runs it in a locked box with:
- **no internet** (switched off and locked),
- limits per test: **2 s CPU, 5 s real time, 128 MB memory, 30 processes, 1 MB files**.

Judge0 runs in **Docker** (4 containers: API server, workers, Postgres, Redis; that Postgres is Judge0's own, and our app still uses MySQL). Our Flask app talks to it over HTTP on `127.0.0.1:2358` with a secret token.

**Already done, on the US-21 branches:**
- `judge0/`: Docker setup, safe config, **`setup_linux.sh`** (the script you'll run)
- `app/services/`: the code that sends programs to Judge0 and turns the answers into our 7 statuses (Accepted, Wrong Answer, Time Limit, Memory Limit, Compile Error, Runtime Error, Internal Error)
- `scripts/check_judge0.py` and 98 tests: 88 pass everywhere, **10 need a real working Judge0**
- An admin "Sandbox check" page at `/admin/sandbox`

---

## 2. What went wrong on Windows (why I need your laptop)

On my Windows laptop Judge0 started and our app connected to it, **but every program came back as "Internal Error"**:

```
No such file or directory @ rb_sysopen - /box/script.py
```

**Reason:** Judge0 1.13.1 (still the newest version) builds its sandbox with a Linux kernel feature called **cgroups version 1**. Docker Desktop on Windows only has **version 2**, and I confirmed it blocks v1 completely. So I've removed Judge0 from my laptop.

**On Linux you can switch to cgroup v1 with one boot setting.** The script does it for you (it asks first).

> Our code handled the failure safely: broken runs became **Internal Error**, never "Wrong Answer" or 0 marks. We just need a machine where the sandbox really works, to prove the safety limits.

---

## 3. Will your Linux work?

| Your system | Works? |
|---|---|
| Ubuntu 22.04 / 24.04, Debian 12, Linux Mint 21/22 (systemd 255 or lower) | ✅ Yes |
| Ubuntu 24.10 / 25.04, Fedora 40/41 (systemd 256–257) | ⚠ Yes; the script adds an extra "force" setting |
| systemd **258 or higher** | ❌ cgroup v1 was removed. Run everything inside an **Ubuntu 22.04/24.04 VM** (VirtualBox, GNOME Boxes or `multipass`) |

Check with `systemctl --version | head -1`. The script also checks and tells you.

---

## 4. Get the US-21 branch

In your existing project folder (commit or stash your own work first, so `git status` is clean):

```bash
cd <your AI40A_group3_project_CodeExam folder>
git fetch origin
git switch US-21-frontend      # has the US-21 backend AND frontend (if I say it's merged: git switch US-21)
git pull
ls judge0                      # docker-compose.yml  judge0.conf.example  README.md  setup_linux.sh
```

---

## 5. Run the script

```bash
bash judge0/setup_linux.sh
```

It works through these steps and stops with a clear message if something needs your action:

| Step | What it does | What you might need to do |
|---|---|---|
| 1. This machine | Checks it's Linux and that `python3` exists | Install python3 if asked |
| 2. cgroups | Checks for cgroup v1. If you're on v2, it **asks** to add the boot setting to GRUB (backup saved first) | Say **y**, then `sudo reboot` and **run the script again** |
| 3. Docker | Checks Docker, `docker compose`, permissions, and that Docker uses cgroup v1. If Docker is missing on Ubuntu/Debian, it **asks** to install it | Say **y**, then log out and in (or `newgrp docker`) and **run the script again** |
| 4. Python | Creates `venv/` if needed and installs our requirements | Nothing |
| 5. Configuration | Creates `judge0/judge0.conf` with **random** token and passwords, adds the missing `JUDGE0_*` lines to your `.env` (your existing values are kept), and makes the token match | Nothing |
| 6. Start Judge0 | `docker compose up -d` (first time downloads about 2 GB) and waits for the API | Wait |
| 7. Checks and tests | Runs `python -m scripts.check_judge0` and the 10 real sandbox tests (`pytest -m judge0`), and saves everything to a report | Nothing |

So the usual flow is: **run it → reboot (once) → run it again → done.** Running it again is always safe: existing secrets and settings are kept.

### What success looks like
```
OK   Reachable: Judge0 1.13.1
OK   Token accepted. Python languages:
    71: Python (3.8.1)   <- JUDGE0_PYTHON_LANGUAGE_ID
OK   hello: Accepted (expected Accepted)
OK   infinite loop: Time Limit (expected Time Limit)
OK   network: Runtime Error (expected Runtime Error)
...
10 passed
== Result ==
  OK    Everything passed. Judge0 sandboxes code correctly on this machine.
  Report saved to: judge0/linux_test_report.txt  ← send this file back
```

### The 10 real tests (what they prove)

| Test | Program | Must be |
|---|---|---|
| correct program | adds two numbers | Accepted |
| wrong output | prints 6, expected 5 | Wrong Answer |
| one result per test | 3 tests | 3 results, in order |
| infinite loop | `while True: pass` | Time Limit |
| sleeping | `time.sleep(60)` | Time Limit |
| **fork bomb** | `os.fork()` forever | stopped, **and the next program still runs** |
| **network** | opens example.com | fails (no internet) |
| memory | 512 MB array | Memory Limit |
| syntax error | `print(` | Compile Error |
| crash | `1 / 0` | Runtime Error |

---

## 6. Send me the results

Send me **`judge0/linux_test_report.txt`** (chat is fine). It already contains your OS, kernel, systemd and Docker versions, the check output and the test results, plus Judge0's worker logs if anything failed. It contains **no** passwords or tokens.

---

## 7. Optional: try it yourself

**In the browser (needs our MySQL set up as usual):**
```bash
source venv/bin/activate
python -m database.seed_users      # if you haven't already
python run.py
```
Log in as `admin@codeexam.local` / `admin-pass-123` → **Sandbox check**. Pick an example (fork bomb, network, memory…) or type your own program and click **Run in sandbox**.

**Without the browser:**
```bash
source venv/bin/activate
python - <<'EOF'
from app import create_app
from app.services.sandbox import run_tests, TestCase
app = create_app()
code = "import os\nprint(os.listdir('/'))\nprint(open('/etc/hostname').read())"
with app.app_context():
    r = run_tests(code, [TestCase(1, "")])[0]
    print(r.status, "\n--- stdout ---\n", r.stdout, "\n--- stderr ---\n", r.stderr)
EOF
```
It should only see the sandbox's own files, never your laptop's.

---

## 8. Other script commands

| Command | Does |
|---|---|
| `bash judge0/setup_linux.sh --check` | Run the checks and tests again (Judge0 already set up) |
| `bash judge0/setup_linux.sh --stop` | Stop Judge0 (images stay, so the next start is quick) |
| `bash judge0/setup_linux.sh --remove` | Stop Judge0 and delete its images and data (about 2 GB back) |
| `bash judge0/setup_linux.sh --undo-grub` | Put the boot setting back (cgroup v2); reboot afterwards |
| `bash judge0/setup_linux.sh --config` | Only create `judge0.conf` and the `.env` lines |
| `bash judge0/setup_linux.sh --help` | Show these options |

**When you're finished:** `--stop` (or `--remove`), then `--undo-grub` and reboot if you want your system back to normal, then `git switch <your branch>`.

---

## 9. Please don't

- **Don't commit or push** anything from this test. I'll handle the US-21 branches. (`judge0/judge0.conf`, `.env` and the report are git-ignored anyway.)
- **Don't open port 2358** to your network or the internet. Judge0 runs with elevated rights, so it must stay on `127.0.0.1`.
- **Don't share** `judge0/judge0.conf` or `.env`. They hold your secrets. The report file is safe to send.

---

## 10. If something goes wrong

| Problem | Fix |
|---|---|
| "systemd 258 has removed cgroup v1" | Use an Ubuntu 22.04/24.04 VM and run the script inside it |
| After the reboot it still says cgroup v2 | `cat /proc/cmdline` must contain `systemd.unified_cgroup_hierarchy=0`. If not, check `GRUB_CMDLINE_LINUX` in `/etc/default/grub` and run `sudo update-grub` again |
| "Can't talk to Docker" | `sudo systemctl start docker`, and make sure you're in the `docker` group (log out and in) |
| "Docker reports cgroup v2" | `sudo systemctl restart docker` after the reboot |
| "Judge0 didn't answer" | `cd judge0 && docker compose ps` and `docker compose logs server` |
| Every run is `Internal Error` / `/box/script.py` | cgroup v1 isn't really active. See the rows above |
| Port 2358 already in use | `sudo lsof -i :2358` to find what's using it |
| `$'\r': command not found` or `bad interpreter` when running the script | Windows line endings slipped in. Fix with `sed -i 's/\r$//' judge0/setup_linux.sh judge0/judge0.conf.example` and run again (and tell me, so I can fix the branch) |
| `git switch` says your changes would be overwritten | Commit or stash your own work first (`git stash`), then switch; `git stash pop` on your branch afterwards |
| Linux won't boot normally after the GRUB change (rare) | At the GRUB menu press `e`, remove the added words from the `linux` line, boot with Ctrl+X, then run `--undo-grub` |
| Anything else | Send me the report file and the last lines of the script's output |

Thank you! 🙏
