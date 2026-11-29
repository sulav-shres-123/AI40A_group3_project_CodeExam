# Judge0: the code sandbox (US-21)

Judge0 runs student code in an isolated box: **no network**, and strict **CPU time, wall time,
memory and process** limits per test. We run our own copy ("self-hosted") in Docker, so student code
never leaves our machine and there's no API bill.

> Judge0 keeps its own small Postgres + Redis inside Docker for its queue. **Our app still uses MySQL.**

## Files

| File | What it is | Committed? |
|---|---|---|
| `docker-compose.yml` | Official Judge0 v1.13.1 setup; the port is published on **127.0.0.1 only** | Yes |
| `judge0.conf.example` | Official config with our safe values: network off (and locked), limits, batch size, auth token | Yes |
| `judge0.conf` | **Your** copy with real passwords | **No** (git-ignored) |
| `setup_linux.sh` | One-command setup, start and test on Linux | Yes |
| `linux_test_report.txt` | Output of the script's checks and tests | **No** (git-ignored) |

Our limits (per test): 2 s CPU · 5 s wall time · 128 MB memory · 30 processes (stops fork bombs) ·
1 MB files · network off with `ALLOW_ENABLE_NETWORK=false`, so no request can switch it back on.

## Quick start on Linux (recommended)

From the project folder:

```bash
bash judge0/setup_linux.sh
```

It checks for cgroup v1 (and offers to switch, with a backup), checks Docker, creates the venv, generates
`judge0.conf` and the `.env` token, starts Judge0, then runs `scripts.check_judge0` and `pytest -m judge0`.
The results go to `judge0/linux_test_report.txt` (git-ignored). Run it again any time: existing secrets are
kept. Other options: `--check`, `--stop`, `--remove`, `--undo-grub`, `--config`, `--help`.

## Manual setup

1. Install **Docker** (Docker Engine on Linux, Docker Desktop elsewhere) and start it.
2. Create your config and secrets (PowerShell, from this `judge0/` folder):
   ```powershell
   copy judge0.conf.example judge0.conf
   python -c "import secrets; print(secrets.token_hex(24))"   # run 3 times: token, Redis, Postgres
   ```
   In `judge0.conf`, replace `AUTHN_TOKEN`, `REDIS_PASSWORD` and `POSTGRES_PASSWORD` with those values.
3. In the project's `.env`, set `JUDGE0_AUTH_TOKEN` to the **same** value as `AUTHN_TOKEN`
   (see `.env.example` for all `JUDGE0_*` settings).
4. Start it:
   ```powershell
   docker compose up -d          # first time downloads about 2 GB of images
   ```
5. Check it from the project root (venv on):
   ```powershell
   python -m scripts.check_judge0
   pytest -m judge0              # the real sandbox tests (skipped automatically when Judge0 is off)
   ```

Stop: `docker compose down` · Logs: `docker compose logs -f workers`

## ⚠ Every run is "Internal Error"? (Windows / new Linux)

If `check_judge0` shows `Internal Error` with
`No such file or directory @ rb_sysopen - /box/script.py`, Judge0 can't build its sandbox.
**Cause:** Judge0 1.13.1 (still the newest release) needs **cgroup v1**. Docker Desktop on Windows (WSL 2),
and Ubuntu 22.04+, use **cgroup v2**. Our code handles this safely: those runs become *Internal Error*,
which is never scored as 0.

Check yours: `docker info --format "cgroup v{{.CgroupVersion}}"`

Ways to fix, best first:
1. **Run Judge0 on a Linux machine with cgroup v1** (a lab PC, a teammate's Linux laptop, or a small
   Ubuntu VM/cloud server). On Ubuntu 22.04+, add `systemd.unified_cgroup_hierarchy=0` to
   `GRUB_CMDLINE_LINUX` in `/etc/default/grub`, run `sudo update-grub`, reboot, then follow the setup above.
   Point our app at it with `JUDGE0_URL=http://<that-machine>:2358` in `.env` and publish the port to
   your network only (never the internet). **No code changes are needed.**
2. **Windows only, may not work on new WSL kernels:** add this to `%UserProfile%\.wslconfig`, then run
   `wsl --shutdown` and restart Docker Desktop. ⚠ It restarts every WSL distro.
   ```
   [wsl2]
   kernelCommandLine = cgroup_no_v1=none systemd.unified_cgroup_hierarchy=0
   ```
   On the team laptop tested on 29 Nov 2026 (WSL 3.0.5, kernel 6.18), cgroup v1 mounts were blocked
   even in a privileged container, so this option was not tried. Judge0 was then removed from that laptop
   and testing moved to Linux (`setup_linux.sh`).
3. Don't use the public/hosted Judge0 API for real exams: student code would leave our servers.

Until Judge0 works on your machine, everything else still works: the unit tests fake Judge0, and the
real sandbox tests skip themselves.
