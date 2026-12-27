"""Shared test setup: an empty codeexam_test database for every test."""
from pathlib import Path

import pymysql
import pytest

import config
from app import create_app
from app.database import close_pool
from app.models.user import User

TEST_DB = "codeexam_test"
SCHEMA_FILE = Path(__file__).resolve().parent.parent / "database" / "schema.sql"

TEACHER = {"name": "Test Teacher", "email": "teacher@test.local", "password": "teacher-pass-1"}
STUDENT = {"name": "Test Student", "email": "student@test.local", "password": "student-pass-1"}
ADMIN = {"name": "Test Admin", "email": "admin@test.local", "password": "admin-pass-1"}

_schema_is_ready = False    # True once this run has built the tables from schema.sql


def _sql_statements(text):
    """Split schema.sql into single statements (drops -- comment lines)."""
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def _reset_test_database():
    """Build the tables once, then only empty the ones a test used, which is much faster."""
    global _schema_is_ready
    assert TEST_DB.endswith("_test"), "Refusing to wipe a database that isn't a test database"
    connection = pymysql.connect(host=config.MYSQL_HOST, port=config.MYSQL_PORT,
                                 user=config.MYSQL_USER, password=config.MYSQL_PASSWORD,
                                 charset="utf8mb4", autocommit=True)
    try:
        with connection.cursor() as cur:
            # TEST_DB is a constant, never user input, so formatting it in is safe here
            if _schema_is_ready:
                cur.execute(f"USE `{TEST_DB}`")
                cur.execute("SET FOREIGN_KEY_CHECKS = 0")       # for this connection only
                cur.execute("SHOW TABLES")
                for (table,) in cur.fetchall():
                    if cur.execute(f"SELECT 1 FROM `{table}` LIMIT 1"):
                        cur.execute(f"TRUNCATE TABLE `{table}`")
                return
            cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
            cur.execute(f"CREATE DATABASE `{TEST_DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            cur.execute(f"USE `{TEST_DB}`")
            for statement in _sql_statements(SCHEMA_FILE.read_text(encoding="utf-8")):
                cur.execute(statement)
            _schema_is_ready = True
    finally:
        connection.close()


@pytest.fixture
def app(tmp_path, request):
    global _schema_is_ready
    _reset_test_database()
    app = create_app({
        "TESTING": True,
        "MYSQL_DATABASE": TEST_DB,
        "WTF_CSRF_ENABLED": False,      # tests don't send CSRF tokens
        "PRIVACY_ACKNOWLEDGEMENT_REQUIRED": False,   # privacy tests turn the gate back on
        "SESSION_COOKIE_SECURE": False,
        "MAIL_BACKEND": "memory",       # emails land in app.extensions["mail_outbox"]
        "APP_BASE_URL": "http://codeexam.test",
        "AVATAR_UPLOAD_DIR": str(tmp_path / "avatars"),
        "OPENROUTER_API_KEY": "",       # tests never call the real AI service
    })
    with app.app_context():
        User.create(TEACHER["name"], TEACHER["email"], TEACHER["password"], "teacher")
        User.create(STUDENT["name"], STUDENT["email"], STUDENT["password"], "student")
        User.create(ADMIN["name"], ADMIN["email"], ADMIN["password"], "admin")
    yield app
    close_pool(app)                     # no connection may hold a table while it is emptied
    if request.node.get_closest_marker("changes_schema"):
        _schema_is_ready = False        # this test altered the tables, so build them again


@pytest.fixture
def make_user(app):
    """Usage in a test:  user_id = make_user("teacher")  -> a new user's id"""
    count = {"n": 0}

    def do_make(role, active=True):
        count["n"] += 1
        email = f"extra{count['n']}-{role}@test.local"
        with app.app_context():
            return User.create(f"Extra {role} {count['n']}", email, "extra-pass-1", role,
                               active=active).id
    return do_make


@pytest.fixture
def user_id(app):
    """Usage in a test:  user_id(TEACHER)  -> that test user's id"""
    def find(person):
        with app.app_context():
            return User.find_by_email(person["email"]).id
    return find


@pytest.fixture
def audit_rows(app):
    """Usage in a test:  audit_rows()  -> every audit_log row, oldest first"""
    from app.models.audit_log import AuditLog

    def read():
        with app.app_context():
            return [row.to_dict() for row in reversed(AuditLog.list_recent(1000))]
    return read


@pytest.fixture
def outbox(app):
    """Usage in a test:  outbox()  -> every email sent so far, oldest first"""
    return lambda: list(app.extensions.get("mail_outbox", []))


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def login(client):
    """Usage in a test:  login(TEACHER)"""
    def do_login(person):
        return client.post("/login", data={"email": person["email"], "password": person["password"]})
    return do_login
