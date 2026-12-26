"""Keep a LOCAL development database in sync and filled with the demo dataset.

run.py calls prepare_local_database() before starting the development server. It creates
the local database when it is missing, adds any missing tables/columns/indexes from
schema.sql and the patches, then seeds the demo dataset if it is not already there.
Production and tests are never touched.
"""
import re
from pathlib import Path

import pymysql
from flask import current_app

from app.database import get_db

SCHEMA_FILE = Path(__file__).resolve().parent / "schema.sql"
TABLE_RE = re.compile(r"CREATE\s+TABLE\s+`?(\w+)`?", re.IGNORECASE)
DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def _ensure_database_exists():
    """Create the configured local database if a fresh laptop does not have it yet."""
    cfg = current_app.config
    name = cfg["MYSQL_DATABASE"]
    if not DB_NAME_RE.match(name):
        return          # unusual name: assume it was created by hand
    connection = pymysql.connect(
        host=cfg["MYSQL_HOST"], port=cfg["MYSQL_PORT"],
        user=cfg["MYSQL_USER"], password=cfg["MYSQL_PASSWORD"],
        charset="utf8mb4", autocommit=True,
    )
    try:
        with connection.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s", (name,))
            if cur.fetchone():
                return
            cur.execute(f"CREATE DATABASE `{name}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    finally:
        connection.close()


def _schema_statements():
    """Split schema.sql into single statements (drops full-line -- comments)."""
    text = SCHEMA_FILE.read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def _table_exists(db, table):
    return db.fetch_one(
        "SELECT 1 AS found FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_name = %s",
        (table,)) is not None


def _column_info(db, table, column):
    return db.fetch_one(
        "SELECT DATA_TYPE AS data_type, IS_NULLABLE AS is_nullable "
        "FROM information_schema.columns WHERE table_schema = DATABASE() "
        "AND table_name = %s AND column_name = %s",
        (table, column))


def _index_exists(db, table, name):
    return db.fetch_one(
        "SELECT 1 AS found FROM information_schema.statistics "
        "WHERE table_schema = DATABASE() AND table_name = %s AND index_name = %s",
        (table, name)) is not None


def _constraint_clause(db, table, name):
    row = db.fetch_one(
        "SELECT cc.CHECK_CLAUSE AS clause "
        "FROM information_schema.TABLE_CONSTRAINTS tc "
        "JOIN information_schema.CHECK_CONSTRAINTS cc "
        "ON cc.CONSTRAINT_SCHEMA = tc.CONSTRAINT_SCHEMA "
        "AND cc.CONSTRAINT_NAME = tc.CONSTRAINT_NAME "
        "WHERE tc.CONSTRAINT_SCHEMA = DATABASE() "
        "AND tc.TABLE_NAME = %s AND tc.CONSTRAINT_NAME = %s",
        (table, name))
    return row["clause"] if row else None


def _ensure_tables(db, changes):
    for statement in _schema_statements():
        match = TABLE_RE.match(statement)
        if match is None:
            continue
        table = match.group(1)
        if not _table_exists(db, table):
            db.execute(statement)
            changes.append(f"table {table}")


def _ensure_column(db, table, column, definition, changes):
    if _column_info(db, table, column) is None:
        db.execute(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}")
        changes.append(f"{table}.{column}")


def _ensure_columns(db, changes):
    columns = [
        ("exams", "instructions", "TEXT NULL AFTER status"),
        ("exams", "tab_warning_after", "INT NOT NULL DEFAULT 3 AFTER instructions"),
        ("users", "must_change_password", "TINYINT(1) NOT NULL DEFAULT 0 AFTER active"),
        ("users", "profile_photo", "VARCHAR(255) NULL AFTER must_change_password"),
        ("users", "privacy_acknowledged_at", "DATETIME NULL AFTER profile_photo"),
        ("users", "privacy_notice_version", "VARCHAR(20) NULL AFTER privacy_acknowledged_at"),
        ("exams", "similarity_enabled", "TINYINT(1) NOT NULL DEFAULT 0 AFTER status"),
        ("questions", "topic", "VARCHAR(120) NOT NULL DEFAULT 'General' AFTER title"),
        ("questions", "difficulty", "VARCHAR(10) NOT NULL DEFAULT 'Medium' AFTER topic"),
        ("questions", "moderation_status",
         "VARCHAR(20) NOT NULL DEFAULT 'approved' AFTER approved_at"),
        ("questions", "rejection_reason", "VARCHAR(500) NULL AFTER moderation_status"),
        ("questions", "similarity_enabled", "TINYINT(1) NOT NULL DEFAULT 0 AFTER approved_at"),
        ("submissions", "auto_submitted", "TINYINT(1) NOT NULL DEFAULT 0 AFTER is_final"),
        ("submissions", "attempts", "INT NOT NULL DEFAULT 0"),
        ("submissions", "claimed_at", "DATETIME NULL"),
        ("submissions", "graded_at", "DATETIME NULL"),
        ("submissions", "error_message", "VARCHAR(255) NULL"),
        ("submission_results", "judge0_token", "VARCHAR(80) NULL"),
        ("practice_attempts", "homework_id", "INT NULL AFTER attempted_at"),
        ("practice_attempts", "is_late", "TINYINT(1) NOT NULL DEFAULT 0 AFTER homework_id"),
        ("discussion_posts", "parent_id", "INT NULL AFTER question_id"),
        ("discussion_posts", "edited_at", "DATETIME NULL AFTER created_at"),
    ]
    for table, column, definition in columns:
        _ensure_column(db, table, column, definition, changes)


def _column_default(db, table, column):
    row = db.fetch_one(
        "SELECT COLUMN_DEFAULT AS default_value "
        "FROM information_schema.columns WHERE table_schema = DATABASE() "
        "AND table_name = %s AND column_name = %s",
        (table, column))
    return row["default_value"] if row else None


def _ensure_submission_defaults(db, changes):
    defaults = [
        ("is_final", "TINYINT(1) NOT NULL DEFAULT 1"),
        ("status", "VARCHAR(20) NOT NULL DEFAULT 'queued'"),
    ]
    for column, definition in defaults:
        if _column_default(db, "submissions", column) is None:
            db.execute(f"ALTER TABLE submissions MODIFY `{column}` {definition}")
            changes.append(f"submissions.{column} default")


def _ensure_submission_types(db, changes):
    code = _column_info(db, "submissions", "code")
    if code is not None and str(code["data_type"]).lower() != "mediumtext":
        db.execute("ALTER TABLE submissions MODIFY code MEDIUMTEXT NOT NULL")
        changes.append("submissions.code type")
    for column in ("tests_passed", "tests_total"):
        info = _column_info(db, "submissions", column)
        if info is not None and info["is_nullable"] != "YES":
            db.execute(f"ALTER TABLE submissions MODIFY `{column}` INT NULL DEFAULT NULL")
            changes.append(f"submissions.{column} nullable")


def _ensure_submissions_status_check(db, changes):
    clause = _constraint_clause(db, "submissions", "ck_submissions_status") or ""
    if "error" in clause.lower():
        return
    if clause:
        db.execute("ALTER TABLE submissions DROP CHECK ck_submissions_status")
    db.execute(
        "ALTER TABLE submissions ADD CONSTRAINT ck_submissions_status "
        "CHECK (status IN ('queued', 'running', 'graded', 'error'))")
    changes.append("submissions.ck_submissions_status")


def _ensure_question_difficulty_check(db, changes):
    if _constraint_clause(db, "questions", "ck_questions_difficulty") is not None:
        return
    db.execute(
        "ALTER TABLE questions ADD CONSTRAINT ck_questions_difficulty "
        "CHECK (difficulty IN ('Easy', 'Medium', 'Hard'))")
    changes.append("questions.ck_questions_difficulty")


def _ensure_question_moderation_check(db, changes):
    if _constraint_clause(db, "questions", "ck_questions_moderation") is not None:
        return
    db.execute(
        "ALTER TABLE questions ADD CONSTRAINT ck_questions_moderation "
        "CHECK (moderation_status IN ('pending', 'approved', 'rejected'))")
    changes.append("questions.ck_questions_moderation")


def _ensure_indexes(db, changes):
    indexes = [
        ("submissions", "idx_submissions_queue", "`status`, `id`"),
        ("submissions", "idx_submissions_session_question",
         "`session_id`, `question_id`, `id`"),
        ("practice_attempts", "idx_practice_attempts_homework",
         "`homework_id`, `student_id`, `question_id`"),
        ("discussion_posts", "idx_dp_parent", "`parent_id`"),
        ("exam_sessions", "idx_es_sweep", "`status`, `deadline_at`"),
        ("ai_hints", "idx_ah_homework", "`homework_id`"),
    ]
    for table, name, columns in indexes:
        if not _index_exists(db, table, name):
            db.execute(f"ALTER TABLE `{table}` ADD INDEX `{name}` ({columns})")
            changes.append(f"index {name}")


def _foreign_key_exists(db, table, name):
    return db.fetch_one(
        "SELECT 1 AS found FROM information_schema.TABLE_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = %s "
        "AND CONSTRAINT_NAME = %s AND CONSTRAINT_TYPE = 'FOREIGN KEY'",
        (table, name)) is not None


def _ensure_foreign_keys(db, changes):
    """Add foreign keys an older database lacks.

    MySQL refuses the key while a row points at something that no longer exists, so each
    entry first clears those rows the same way the key itself would have (CASCADE / SET NULL).
    """
    keys = [
        ("discussion_posts", "fk_dp_parent",
         "DELETE reply FROM discussion_posts reply "
         "LEFT JOIN discussion_posts post ON post.id = reply.parent_id "
         "WHERE reply.parent_id IS NOT NULL AND post.id IS NULL",
         "FOREIGN KEY (parent_id) REFERENCES discussion_posts (id) ON DELETE CASCADE"),
        ("ai_hints", "fk_ah_homework",
         "UPDATE ai_hints hint LEFT JOIN homework_assignments hw ON hw.id = hint.homework_id "
         "SET hint.homework_id = NULL "
         "WHERE hint.homework_id IS NOT NULL AND hw.id IS NULL",
         "FOREIGN KEY (homework_id) REFERENCES homework_assignments (id) ON DELETE SET NULL"),
    ]
    for table, name, clean_up, definition in keys:
        if not _foreign_key_exists(db, table, name):
            db.execute(clean_up)
            db.execute(f"ALTER TABLE `{table}` ADD CONSTRAINT `{name}` {definition}")
            changes.append(f"foreign key {name}")


def ensure_local_schema():
    """Create the local database if needed, then add missing tables/columns/checks/indexes."""
    _ensure_database_exists()
    db = get_db()
    changes = []
    _ensure_tables(db, changes)
    _ensure_columns(db, changes)
    _ensure_submission_defaults(db, changes)
    _ensure_submission_types(db, changes)
    _ensure_submissions_status_check(db, changes)
    _ensure_question_difficulty_check(db, changes)
    _ensure_question_moderation_check(db, changes)
    _ensure_indexes(db, changes)
    _ensure_foreign_keys(db, changes)
    return changes


def prepare_local_database(app):
    """Schema + demo seed for a teammate's local development database."""
    if app.config.get("TESTING") or app.config.get("APP_ENV") == "production":
        return False
    if not app.config.get("AUTO_SEED_DEMO", True):
        return False

    with app.app_context():
        changes = ensure_local_schema()

    from database.seed_demo import seed_demo_if_needed

    seeded = seed_demo_if_needed(app, verbose=False)
    if changes:
        print("Local database schema updated: " + ", ".join(changes))
    if seeded:
        print("Local demo data ready: 8 classes, 215 users, 8 exams, 15 questions.")
        print("Teacher login: teacher@codeexam.local / teacher-pass-123")
        print("Admin login: admin@codeexam.local / admin-pass-123")
    return bool(changes or seeded)
