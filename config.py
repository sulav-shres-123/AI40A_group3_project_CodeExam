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
# Free connections kept open for reuse. One per web thread is enough (WEB_THREADS in serve.py).
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "8"))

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

# Local token-based code similarity (advisory teacher review only). No external network
# calls. Simpler defaults keep short classes fast and the candidate list short.
SIMILARITY_SHINGLE_SIZE = int(os.getenv("SIMILARITY_SHINGLE_SIZE", "5"))
SIMILARITY_MIN_SCORE = float(os.getenv("SIMILARITY_MIN_SCORE", "0.25"))
SIMILARITY_FLAG_THRESHOLD = float(os.getenv("SIMILARITY_FLAG_THRESHOLD", "0.75"))
SIMILARITY_MAX_CANDIDATES = int(os.getenv("SIMILARITY_MAX_CANDIDATES", "20"))

# Environment
APP_ENV = os.getenv("APP_ENV", "development")
DEBUG = APP_ENV != "production"

# Local development bootstrap: on python run.py, add missing schema patches and seed the
# demo classes/users/exams/questions if they are not already in the local database.
# Ignored in production and in tests. Set AUTO_SEED_DEMO=false to switch it off.
AUTO_SEED_DEMO = os.getenv(
    "AUTO_SEED_DEMO",
    "true" if APP_ENV != "production" else "false").strip().lower() in ("1", "true", "yes", "on")

# Account emails (US-07 / US-29, added 17 Dec): new accounts get their sign-in details by
# email, and students/teachers get a notice when an admin adds them to a class.
# See app/services/mailer.py. With no MAIL_SERVER, development writes each email to
# MAIL_OUTBOX_DIR as a .eml file instead; production sends nothing ("off").
APP_BASE_URL = os.getenv("APP_BASE_URL", "")           # e.g. https://codeexam.example.com
MAIL_SERVER = os.getenv("MAIL_SERVER", "")              # e.g. smtp.gmail.com
MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
MAIL_USE_TLS = os.getenv("MAIL_USE_TLS", "true").lower() == "true"      # STARTTLS (port 587)
MAIL_USE_SSL = os.getenv("MAIL_USE_SSL", "false").lower() == "true"     # SSL from the start (port 465)
MAIL_USERNAME = os.getenv("MAIL_USERNAME", "")
MAIL_PASSWORD = os.getenv("MAIL_PASSWORD", "")          # for Gmail: an app password, not your own
MAIL_FROM = os.getenv("MAIL_FROM", "CodeExam <no-reply@codeexam.local>")
MAIL_TIMEOUT = float(os.getenv("MAIL_TIMEOUT", "10"))   # seconds
MAIL_BACKEND = os.getenv("MAIL_BACKEND",
                         "smtp" if MAIL_SERVER else ("off" if APP_ENV == "production" else "file"))
MAIL_OUTBOX_DIR = os.getenv("MAIL_OUTBOX_DIR",
                            os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                         "instance", "mail_outbox"))

# AI hint assistant (US-35): practice and homework only, never during an exam.
# Hints come from OpenRouter (https://openrouter.ai) through app/services/ai_hint.py.
# With no key or no model the assistant is off and students are told it isn't set up.
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL = os.getenv("OPENROUTER_URL", "https://openrouter.ai/api/v1/chat/completions")
AI_HINT_MODEL = os.getenv("AI_HINT_MODEL", "")            # an OpenRouter model id, vendor/model
AI_HINT_LIMIT = int(os.getenv("AI_HINT_LIMIT", "5"))      # hints each student may ask for ...
AI_HINT_WINDOW_MINUTES = int(os.getenv("AI_HINT_WINDOW_MINUTES", "10"))  # ... in this window
AI_HINT_TIMEOUT = float(os.getenv("AI_HINT_TIMEOUT", "30"))       # seconds to wait for a reply
AI_HINT_MAX_TOKENS = int(os.getenv("AI_HINT_MAX_TOKENS", "600"))  # longest reply allowed

# Uploads: profile photos can be large before the server compresses them, so the request
# limit is 32 MB. The roster API still enforces its own 1 MB cap (ROSTER_MAX_BYTES).
MAX_CONTENT_LENGTH = 32 * 1024 * 1024
ROSTER_MAX_BYTES = 1024 * 1024
# Every saved profile photo is resized and compressed to at most 1 MB.
MAX_PROFILE_PHOTO_BYTES = 1024 * 1024
# Uploaded profile photos (instance/ is ignored by git). Generated initials avatars
# are served instead when a user has not uploaded a photo.
AVATAR_UPLOAD_DIR = os.getenv("AVATAR_UPLOAD_DIR",
                              os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           "instance", "avatars"))

# Session cookie safety (US-11: HttpOnly, Secure, SameSite=Lax)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = APP_ENV == "production"   # HTTPS only on the real server

# Password guessing: failed logins allowed in the window before the login page says to wait.
# The first limit is for one email from one address, so nobody can lock a student out of an
# exam from another computer. The second covers one address trying many emails; it is higher
# because a whole class can share one address.
LOGIN_FAIL_LIMIT = int(os.getenv("LOGIN_FAIL_LIMIT", "5"))
LOGIN_FAIL_LIMIT_PER_ADDRESS = int(os.getenv("LOGIN_FAIL_LIMIT_PER_ADDRESS", "50"))
LOGIN_FAIL_WINDOW_SECONDS = float(os.getenv("LOGIN_FAIL_WINDOW_SECONDS", "300"))

# Access gates. Signed-in users must acknowledge the current privacy notice before using
# the app; tests that are not about this gate switch it off in the test config.
PRIVACY_ACKNOWLEDGEMENT_REQUIRED = True

# CSRF protection (Flask-WTF). Tests switch it off.
WTF_CSRF_ENABLED = True
# The token lasts as long as the login session instead of Flask-WTF's default of one hour,
# so a student on the exam page for over an hour can still save and submit. The token is
# still tied to this login session, and logging out ends it.
WTF_CSRF_TIME_LIMIT = None
