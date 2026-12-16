"""All settings in one place (as in the module lesson), read from .env so no secret is in the code."""
import os

from dotenv import load_dotenv

load_dotenv()  # reads .env in the project root, if it exists

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing. Copy .env.example to .env and fill it in.")

# MySQL
MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "codeexam")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "codeexam_dev")

# Judge0 sandbox (US-21). Limits are per test case; the safe defaults match judge0/judge0.conf.example.
JUDGE0_URL = os.getenv("JUDGE0_URL", "http://localhost:2358")
JUDGE0_AUTH_TOKEN = os.getenv("JUDGE0_AUTH_TOKEN", "")              # = AUTHN_TOKEN in judge0.conf
JUDGE0_PYTHON_LANGUAGE_ID = int(os.getenv("JUDGE0_PYTHON_LANGUAGE_ID", "71"))  # 71 = Python 3.8.1 in Judge0 CE 1.13.1
JUDGE0_CPU_TIME_LIMIT = float(os.getenv("JUDGE0_CPU_TIME_LIMIT", "2"))          # seconds of CPU
JUDGE0_WALL_TIME_LIMIT = float(os.getenv("JUDGE0_WALL_TIME_LIMIT", "5"))        # seconds on the clock
JUDGE0_MEMORY_LIMIT_KB = int(os.getenv("JUDGE0_MEMORY_LIMIT_KB", "128000"))     # about 128 MB
JUDGE0_MAX_PROCESSES = int(os.getenv("JUDGE0_MAX_PROCESSES", "30"))             # stops fork bombs
JUDGE0_MAX_FILE_SIZE_KB = int(os.getenv("JUDGE0_MAX_FILE_SIZE_KB", "1024"))
JUDGE0_HTTP_TIMEOUT = float(os.getenv("JUDGE0_HTTP_TIMEOUT", "10"))             # seconds per HTTP call
JUDGE0_MAX_WAIT_SECONDS = float(os.getenv("JUDGE0_MAX_WAIT_SECONDS", "60"))     # give up waiting for results

# "Run" button in the exam editor (US-15): each student may press Run (or Run tests) this
# many times per rolling minute; more gets 429 so one student can't flood the sandbox.
RUN_LIMIT_PER_MINUTE = int(os.getenv("RUN_LIMIT_PER_MINUTE", "10"))

# Live console (US-15): "Run code" runs Python in the student's browser with Pyodide, so
# input() can wait for the student to type, like a terminal in VS Code. Grading still runs
# on the server in Judge0. 0.27.7 = Python 3.12.7. Point this at a local copy to self-host.
PYODIDE_INDEX_URL = os.getenv("PYODIDE_INDEX_URL", "https://cdn.jsdelivr.net/pyodide/v0.27.7/full/")

# Grading worker (US-20). A separate process, started with:  python -m worker.run
WORKER_POLL_SECONDS = float(os.getenv("WORKER_POLL_SECONDS", "2"))     # idle wait between claims
WORKER_MAX_ATTEMPTS = int(os.getenv("WORKER_MAX_ATTEMPTS", "5"))       # give up after this many tries

# Environment
APP_ENV = os.getenv("APP_ENV", "development")
DEBUG = APP_ENV != "production"

# Uploads (US-07): a class roster is a small CSV, so anything over 1 MB is refused.
MAX_CONTENT_LENGTH = 1024 * 1024

# Session cookie safety (US-11: HttpOnly, Secure, SameSite=Lax)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = APP_ENV == "production"   # HTTPS only on the real server

# CSRF protection (Flask-WTF). Tests switch it off.
WTF_CSRF_ENABLED = True
