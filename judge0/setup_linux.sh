#!/usr/bin/env bash
# CodeExam US-21: set up, start and test the Judge0 sandbox on Linux in one command.
#
# Run from anywhere inside the project:
#   bash judge0/setup_linux.sh            check the machine, configure, start Judge0, run the checks and tests
#   bash judge0/setup_linux.sh --check    run the checks and tests again (Judge0 already set up)
#   bash judge0/setup_linux.sh --config   only create judge0/judge0.conf and the JUDGE0 lines in .env
#   bash judge0/setup_linux.sh --stop     stop Judge0 (images stay, so the next start is quick)
#   bash judge0/setup_linux.sh --remove   stop Judge0 and delete its images and data (about 2 GB)
#
# It never commits anything. Anything that needs sudo (GRUB, installing Docker) asks first.
# The results are saved to judge0/linux_test_report.txt (git-ignored): send that file back.

set -uo pipefail

JUDGE0_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$JUDGE0_DIR/.." && pwd)"
CONF="$JUDGE0_DIR/judge0.conf"
CONF_EXAMPLE="$JUDGE0_DIR/judge0.conf.example"
ENV_FILE="$ROOT/.env"
ENV_EXAMPLE="$ROOT/.env.example"
REPORT="$JUDGE0_DIR/linux_test_report.txt"
VENV="$ROOT/venv"
IMAGES=(judge0/judge0:1.13.1 postgres:16.2 redis:7.2.4)

# ---------- output helpers ------------------------------------------------------------------------
if [ -t 1 ]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'; else B= G= Y= R= N=; fi
step() { printf '\n%s== %s ==%s\n' "$B" "$1" "$N"; }
ok()   { printf '%s  OK%s    %s\n' "$G" "$N" "$1"; }
warn() { printf '%s  WARN%s  %s\n' "$Y" "$N" "$1"; }
fail() { printf '%s  FAIL%s  %s\n' "$R" "$N" "$1"; }
die()  { fail "$1"; exit 1; }
ask()  { local reply; read -r -p "  $1 [y/N] " reply; [[ "$reply" =~ ^[Yy]$ ]]; }
random_hex() { python3 -c "import secrets; print(secrets.token_hex($1))"; }

# Set KEY=VALUE in a KEY=VALUE file: replace the line if it exists, otherwise append it.
set_key() {
  local file="$1" key="$2" value="$3"
  if grep -q "^${key}=" "$file"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "$file"
  else
    printf '%s=%s\n' "$key" "$value" >> "$file"
  fi
}
get_key() { grep -E "^$2=" "$1" 2>/dev/null | tail -1 | cut -d= -f2-; }

compose() { (cd "$JUDGE0_DIR" && docker compose "$@"); }

# ---------- 1. the machine --------------------------------------------------------------------------
check_linux() {
  step "1. This machine"
  [ "$(uname -s)" = "Linux" ] || die "This script is for Linux. On Windows/Mac Judge0 1.13.1 can't sandbox (see judge0/README.md)."
  ok "$( (lsb_release -ds 2>/dev/null || grep -m1 PRETTY_NAME /etc/os-release | cut -d'"' -f2) ), kernel $(uname -r)"
  command -v python3 >/dev/null || die "python3 is missing: sudo apt install -y python3 python3-venv python3-pip"
  # requirements.txt needs Python 3.11+ (WTForms 3.3.2). Ubuntu 22.04's python3 is 3.10, so look for a newer one.
  PY="$(pick_python)" || die "Python 3.11 or newer is needed (requirements.txt). On Ubuntu 22.04: sudo apt install -y python3.11 python3.11-venv"
  ok "$("$PY" --version) (used for the venv)"
}

# Print the first Python that is 3.11 or newer.
pick_python() {
  local p
  for p in python3 python3.13 python3.12 python3.11; do
    command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null && { echo "$p"; return 0; }
  done
  return 1
}

# ---------- 2. cgroup v1 (what Judge0 1.13.1 needs) -------------------------------------------------
systemd_version() { systemctl --version 2>/dev/null | head -1 | grep -oE '[0-9]+' | head -1; }

check_cgroups() {
  step "2. cgroups (Judge0 1.13.1 needs version 1)"
  local fs; fs="$(stat -fc %T /sys/fs/cgroup/ 2>/dev/null)"
  if [ "$fs" = "tmpfs" ]; then ok "cgroup v1 is active"; return 0; fi

  warn "This machine uses cgroup v2 ($fs). Judge0's sandbox will fail until it boots with cgroup v1."
  local sd; sd="$(systemd_version)"; sd="${sd:-0}"
  if [ "$sd" -ge 258 ]; then
    die "systemd $sd has removed cgroup v1. Use an Ubuntu 22.04/24.04 virtual machine and run this script inside it."
  fi
  local params="systemd.unified_cgroup_hierarchy=0"
  [ "$sd" -ge 256 ] && params="$params SYSTEMD_CGROUP_ENABLE_LEGACY_FORCE=1"

  echo "  The fix: add '$params' to GRUB_CMDLINE_LINUX in /etc/default/grub, update GRUB, reboot."
  echo "  A backup is saved as /etc/default/grub.backup-codeexam. Undo any time with: bash judge0/setup_linux.sh --undo-grub"
  if ask "Do this now (needs sudo)?"; then
    [ -f /etc/default/grub ] || die "/etc/default/grub not found. Add the setting to your boot loader by hand."
    sudo cp -n /etc/default/grub /etc/default/grub.backup-codeexam
    if grep -q 'systemd.unified_cgroup_hierarchy=0' /etc/default/grub; then
      ok "The setting is already in /etc/default/grub"
    else
      sudo sed -i -E "s|^(GRUB_CMDLINE_LINUX=\")(.*)\"|\1\2 ${params}\"|; s|^(GRUB_CMDLINE_LINUX=\") |\1|" /etc/default/grub
      ok "Added: $(grep '^GRUB_CMDLINE_LINUX=' /etc/default/grub)"
    fi
    if command -v update-grub >/dev/null; then sudo update-grub
    elif command -v grub2-mkconfig >/dev/null; then sudo grub2-mkconfig -o /boot/grub2/grub.cfg
    else die "Couldn't find update-grub or grub2-mkconfig. Update GRUB by hand, then reboot."; fi
    printf '\n%sReboot now (sudo reboot), then run this script again.%s\n' "$B" "$N"
    exit 0
  fi
  die "Stopped: cgroup v1 is required. Run the script again when you're ready."
}

undo_grub() {
  step "Undo the GRUB change"
  [ -f /etc/default/grub.backup-codeexam ] || die "No backup found (/etc/default/grub.backup-codeexam)."
  sudo cp /etc/default/grub.backup-codeexam /etc/default/grub
  if command -v update-grub >/dev/null; then sudo update-grub; else sudo grub2-mkconfig -o /boot/grub2/grub.cfg; fi
  ok "Restored. Reboot to go back to cgroup v2."
}

# ---------- 3. Docker --------------------------------------------------------------------------------
check_docker() {
  step "3. Docker"
  if ! command -v docker >/dev/null; then
    warn "Docker is not installed."
    if command -v apt >/dev/null && ask "Install Docker with apt (needs sudo)?"; then
      sudo apt update && sudo apt install -y docker.io docker-compose-v2 || sudo apt install -y docker.io docker-compose-plugin
      sudo usermod -aG docker "$USER"
      printf '\n%sDocker installed. Log out and back in (or run: newgrp docker), then run this script again.%s\n' "$B" "$N"
      exit 0
    fi
    die "Install Docker Engine + the compose plugin, then run this script again."
  fi
  docker compose version >/dev/null 2>&1 || die "'docker compose' is missing: sudo apt install -y docker-compose-v2"
  if ! docker info >/dev/null 2>&1; then
    die "Can't talk to Docker. Is it running (sudo systemctl start docker)? Is your user in the docker group (sudo usermod -aG docker \$USER, then log out and in)?"
  fi
  local cg; cg="$(docker info --format '{{.CgroupVersion}}' 2>/dev/null)"
  [ "$cg" = "1" ] || die "Docker reports cgroup v$cg. Judge0 needs v1 (see step 2)."
  ok "$(docker --version), cgroup v1"
}

# ---------- 4. Python environment ----------------------------------------------------------------
setup_python() {
  step "4. Python environment"
  if [ ! -x "$VENV/bin/python" ]; then
    "$PY" -m venv "$VENV" || die "Couldn't create the venv: sudo apt install -y ${PY}-venv"
    ok "Created venv/"
  fi
  "$VENV/bin/python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' \
    || die "venv/ uses $("$VENV/bin/python" --version 2>&1), but 3.11+ is needed. Delete it (rm -rf venv) and run this script again."
  "$VENV/bin/pip" install -q -r "$ROOT/requirements.txt" -r "$ROOT/requirements-dev.txt" || die "pip install failed"
  ok "Packages installed ($("$VENV/bin/python" --version))"
}

# ---------- 5. Configuration (judge0.conf + .env) ------------------------------------------------
configure() {
  step "5. Configuration"
  [ -f "$CONF_EXAMPLE" ] || die "judge0/judge0.conf.example is missing. Are you on the US-21 branch?"

  if [ ! -f "$CONF" ]; then
    cp "$CONF_EXAMPLE" "$CONF"
    ok "Created judge0/judge0.conf from the example"
  fi
  local key
  for key in AUTHN_TOKEN REDIS_PASSWORD POSTGRES_PASSWORD; do
    local current; current="$(get_key "$CONF" "$key")"
    if [ -z "$current" ] || [[ "$current" == change-me* ]]; then
      set_key "$CONF" "$key" "$(random_hex 24)"
      ok "Generated a random $key"
    fi
  done
  chmod 600 "$CONF"
  local token; token="$(get_key "$CONF" AUTHN_TOKEN)"

  if [ ! -f "$ENV_FILE" ]; then
    cp "$ENV_EXAMPLE" "$ENV_FILE"
    ok "Created .env from .env.example"
  fi
  # Add any setting from .env.example that this .env doesn't have yet (e.g. the new JUDGE0_* lines)
  local line
  while IFS= read -r line; do
    [[ "$line" =~ ^[A-Z0-9_]+= ]] || continue
    key="${line%%=*}"
    grep -q "^${key}=" "$ENV_FILE" || { printf '%s\n' "$line" >> "$ENV_FILE"; ok "Added $key to .env"; }
  done < "$ENV_EXAMPLE"
  local secret; secret="$(get_key "$ENV_FILE" SECRET_KEY)"
  if [ -z "$secret" ] || [ "$secret" = "replace-me" ]; then
    set_key "$ENV_FILE" SECRET_KEY "$(random_hex 32)"
    ok "Generated SECRET_KEY in .env"
  fi
  set_key "$ENV_FILE" JUDGE0_AUTH_TOKEN "$token"
  set_key "$ENV_FILE" JUDGE0_URL "http://localhost:2358"
  chmod 600 "$ENV_FILE"
  ok ".env JUDGE0_AUTH_TOKEN matches judge0.conf (both files are git-ignored)"
}

# ---------- 6. Start Judge0 -----------------------------------------------------------------------
start_judge0() {
  step "6. Start Judge0"
  echo "  The first start downloads about 2 GB of images. Please wait…"
  compose up -d || die "docker compose up failed (see the messages above)"
  local code="000" i
  for i in $(seq 1 60); do
    code="$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:2358/about 2>/dev/null || echo 000)"
    [ "$code" = "401" ] || [ "$code" = "200" ] && break
    sleep 3
  done
  [ "$code" = "401" ] || [ "$code" = "200" ] || die "Judge0 didn't answer on 127.0.0.1:2358. Look at: cd judge0 && docker compose logs server"
  ok "Judge0 API is up on 127.0.0.1:2358 (only this computer can reach it)"
  sleep 5   # give the workers a moment to connect to Redis
}

# ---------- 7. Checks and tests -------------------------------------------------------------------
run_checks() {
  step "7. Checks and the real sandbox tests"
  [ -x "$VENV/bin/python" ] || die "No venv yet. Run: bash judge0/setup_linux.sh"
  local check_rc test_rc
  {
    echo "CodeExam US-21 Judge0 test report: $(date -u '+%Y-%m-%d %H:%M UTC')"
    echo "Branch: $(git -C "$ROOT" branch --show-current 2>/dev/null)  Commit: $(git -C "$ROOT" rev-parse --short HEAD 2>/dev/null)"
    echo "OS: $( (lsb_release -ds 2>/dev/null || grep -m1 PRETTY_NAME /etc/os-release | cut -d'"' -f2) )  Kernel: $(uname -r)"
    echo "systemd: $(systemd_version)  cgroup fs: $(stat -fc %T /sys/fs/cgroup/)  Docker: $(docker --version 2>/dev/null)  Docker cgroup: v$(docker info --format '{{.CgroupVersion}}' 2>/dev/null)"
    echo
    echo "---- python -m scripts.check_judge0 ----"
  } > "$REPORT"

  (cd "$ROOT" && "$VENV/bin/python" -m scripts.check_judge0) 2>&1 | tee -a "$REPORT"
  check_rc=${PIPESTATUS[0]}

  { echo; echo "---- pytest -m judge0 -v ----"; } >> "$REPORT"
  (cd "$ROOT" && "$VENV/bin/python" -m pytest -m judge0 -v -p no:cacheprovider) 2>&1 | tee -a "$REPORT"
  test_rc=${PIPESTATUS[0]}

  if [ "$check_rc" -ne 0 ] || [ "$test_rc" -ne 0 ]; then
    { echo; echo "---- docker compose logs workers (last 60 lines) ----"; compose logs --tail 60 workers 2>&1; } >> "$REPORT"
  fi

  step "Result"
  if [ "$check_rc" -eq 0 ] && [ "$test_rc" -eq 0 ]; then
    ok "Everything passed. Judge0 sandboxes code correctly on this machine."
  else
    fail "Something failed. The report includes the worker logs."
  fi
  echo "  Report saved to: judge0/linux_test_report.txt  ← send this file back"
  echo "  Stop Judge0 when done:  bash judge0/setup_linux.sh --stop"
  [ "$check_rc" -eq 0 ] && [ "$test_rc" -eq 0 ]
}

# ---------- stop / remove -------------------------------------------------------------------------
stop_judge0() {
  step "Stop Judge0"
  compose down && ok "Stopped (images kept)"
}

remove_judge0() {
  step "Remove Judge0"
  compose down -v --remove-orphans
  docker image rm "${IMAGES[@]}" 2>/dev/null
  ok "Containers, data and images removed. judge0.conf and .env were left in place (delete them by hand if you want)."
}

# ---------- main ------------------------------------------------------------------------------------
case "${1:-}" in
  "")           check_linux; check_cgroups; check_docker; setup_python; configure; start_judge0; run_checks ;;
  --check)      check_linux; check_docker; run_checks ;;
  --config)     configure ;;
  --stop)       stop_judge0 ;;
  --remove)     remove_judge0 ;;
  --undo-grub)  undo_grub ;;
  -h|--help)    sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' ;;
  *)            die "Unknown option: $1 (use --help)" ;;
esac
