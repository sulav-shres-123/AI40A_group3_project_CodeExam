-- CodeExam schema. Every table is created here.
-- Load into an EMPTY database. Later changes also go in database/patches/, for databases that
-- already exist. What each table is for: docs/database.md

CREATE TABLE users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(120) NOT NULL,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('student', 'teacher', 'admin') NOT NULL,
    active        TINYINT(1) NOT NULL DEFAULT 1,
    -- 1 = signed in with a temporary password and must set their own first (US-11, added 2 Dec)
    must_change_password TINYINT(1) NOT NULL DEFAULT 0,
    -- Uploaded profile photo filename inside AVATAR_UPLOAD_DIR; NULL = generated initials avatar
    profile_photo VARCHAR(255) NULL,
    -- Set when the account holder acknowledges the current privacy notice.
    privacy_acknowledged_at DATETIME NULL,
    privacy_notice_version VARCHAR(20) NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE exams (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    title            VARCHAR(255) NOT NULL,
    teacher_id       INT NOT NULL,
    duration_minutes INT NOT NULL,
    opens_at         DATETIME NULL,
    closes_at        DATETIME NULL,
    language         VARCHAR(50) NOT NULL,
    status           VARCHAR(20) NOT NULL,
    -- Shown to students on the instructions page; optional.
    instructions     TEXT NULL,
    -- The exam screen warns the student after this many tab switches (0 = never warn).
    -- The warning is advisory only: it never blocks, locks or changes a grade.
    tab_warning_after INT NOT NULL DEFAULT 3,
    similarity_enabled TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_exams_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_exams_status CHECK (status IN ('draft', 'published', 'closed', 'archived'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE questions (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    exam_id       INT NULL,
    position      INT NOT NULL,
    title         VARCHAR(255) NOT NULL,
    topic         VARCHAR(120) NOT NULL DEFAULT 'General',
    difficulty    VARCHAR(10) NOT NULL DEFAULT 'Medium',
    statement     TEXT NOT NULL,
    starter_code  TEXT NOT NULL,
    points        DECIMAL(8, 2) NOT NULL,
    cpu_limit     DECIMAL(8, 2) NOT NULL,
    memory_limit  INT NOT NULL,
    author_id     INT NULL,
    source        VARCHAR(20) NOT NULL,
    approved_at   DATETIME NULL,
    -- US-60/61: student-authored practice questions stay pending until a teacher approves them
    moderation_status VARCHAR(20) NOT NULL DEFAULT 'approved',
    rejection_reason VARCHAR(500) NULL,
    similarity_enabled TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_questions_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_questions_author FOREIGN KEY (author_id) REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT ck_questions_source CHECK (source IN ('teacher', 'student')),
    CONSTRAINT ck_questions_difficulty CHECK (difficulty IN ('Easy', 'Medium', 'Hard')),
    CONSTRAINT ck_questions_moderation
        CHECK (moderation_status IN ('pending', 'approved', 'rejected'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE test_cases (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    question_id     INT NOT NULL,
    stdin           TEXT NOT NULL,
    expected_stdout TEXT NOT NULL,
    is_hidden       TINYINT(1) NOT NULL,
    weight          DECIMAL(8, 2) NOT NULL,
    position        INT NOT NULL,
    CONSTRAINT fk_test_cases_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-29: classes, class membership and the audit log (also in database/patches/2026-11-30_classes.sql)
CREATE TABLE classes (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(120) NOT NULL,
    section    VARCHAR(40) NOT NULL,
    teacher_id INT NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_classes_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT uq_classes_name_section UNIQUE (name, section)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE class_students (
    class_id   INT NOT NULL,
    student_id INT NOT NULL,
    PRIMARY KEY (class_id, student_id),
    CONSTRAINT fk_cs_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE CASCADE,
    CONSTRAINT fk_cs_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Append-only: the app only ever INSERTs and SELECTs here.
CREATE TABLE audit_log (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    actor_id    INT NULL,
    action      VARCHAR(60) NOT NULL,
    target_type VARCHAR(40) NOT NULL,
    target_id   INT NULL,
    details     JSON NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_actor FOREIGN KEY (actor_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Foundation (US-03/08/12/13): exam classes and exam sessions (also in database/patches/2026-12-01_exam_classes_sessions.sql)
CREATE TABLE exam_classes (
    exam_id  INT NOT NULL,
    class_id INT NOT NULL,
    PRIMARY KEY (exam_id, class_id),
    CONSTRAINT fk_ec_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_ec_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- started_at and deadline_at are always set by the server (app/services/clock.py), never the browser.
-- RESTRICT on exam_id is intended: an exam that students have started can't be deleted (US-03).
CREATE TABLE exam_sessions (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    student_id      INT NOT NULL,
    started_at      DATETIME NOT NULL,
    deadline_at     DATETIME NOT NULL,
    time_multiplier DECIMAL(4, 2) NOT NULL DEFAULT 1.00,
    extra_minutes   INT NOT NULL DEFAULT 0,
    status          VARCHAR(20) NOT NULL DEFAULT 'active',
    submitted_at    DATETIME NULL,
    -- The worker looks for active sessions past their deadline every few seconds.
    KEY idx_es_sweep (status, deadline_at),
    CONSTRAINT uq_session_per_student UNIQUE (exam_id, student_id),
    CONSTRAINT fk_es_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE RESTRICT,
    CONSTRAINT fk_es_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_es_status CHECK (status IN ('active', 'submitted', 'expired'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-09 (25 Dec): extra time a teacher sets for a student BEFORE they start, e.g. a known
-- accommodation. start_session() copies it onto the new session's multiplier/extra minutes.
CREATE TABLE exam_accommodations (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    student_id      INT NOT NULL,
    time_multiplier DECIMAL(4, 2) NOT NULL DEFAULT 1.00,
    extra_minutes   INT NOT NULL DEFAULT 0,
    updated_at      DATETIME NOT NULL,
    CONSTRAINT uq_accommodation UNIQUE (exam_id, student_id),
    CONSTRAINT fk_acc_exam FOREIGN KEY (exam_id) REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_acc_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-18/US-20: every submission keeps its code. The latest row per session/question is the
-- final answer (is_final = 1); earlier rows stay for the audit trail (is_final = 0).
-- US-20 adds the grading queue: the API only inserts a 'queued' row; a worker claims, grades
-- and updates it. A system fault ends as 'error' with no score (never 0).
CREATE TABLE submissions (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    session_id     INT NOT NULL,
    question_id    INT NOT NULL,
    code           MEDIUMTEXT NOT NULL,
    submitted_at   DATETIME NOT NULL,
    is_final       TINYINT(1) NOT NULL DEFAULT 1,
    auto_submitted TINYINT(1) NOT NULL DEFAULT 0,
    status         VARCHAR(20) NOT NULL DEFAULT 'queued',
    auto_score     DECIMAL(8, 2) NULL,
    tests_passed   INT NULL,
    tests_total    INT NULL,
    attempts       INT NOT NULL DEFAULT 0,
    claimed_at     DATETIME NULL,
    graded_at      DATETIME NULL,
    error_message  VARCHAR(255) NULL,
    KEY idx_submissions_queue (status, id),
    KEY idx_submissions_session_question (session_id, question_id, id),
    CONSTRAINT fk_submissions_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT fk_submissions_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT ck_submissions_status
        CHECK (status IN ('queued', 'running', 'graded', 'error'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- One row per test a submission was graded against (US-20). Student-facing code may only read
-- position, is_hidden and status from here.
CREATE TABLE submission_results (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    submission_id INT NOT NULL,
    test_case_id  INT NULL,
    position      INT NOT NULL,
    is_hidden     TINYINT(1) NOT NULL,
    status        VARCHAR(20) NOT NULL,
    stdout        MEDIUMTEXT NULL,
    stderr        MEDIUMTEXT NULL,
    time_ms       INT NULL,
    memory_kb     INT NULL,
    judge0_token  VARCHAR(80) NULL,
    CONSTRAINT uq_submission_results_position UNIQUE (submission_id, position),
    CONSTRAINT fk_results_submission FOREIGN KEY (submission_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_results_test_case FOREIGN KEY (test_case_id)
        REFERENCES test_cases (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-31/US-32: teacher-assigned homework. A soft due date never locks submission.
CREATE TABLE homework_assignments (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id   INT NOT NULL,
    title      VARCHAR(255) NOT NULL,
    due_at     DATETIME NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_hw_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_hw_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT,
    KEY idx_hw_class (class_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE homework_questions (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    question_id INT NOT NULL,
    position    INT NOT NULL,
    CONSTRAINT uq_hw_question UNIQUE (homework_id, question_id),
    CONSTRAINT fk_hq_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_hq_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Draft code for homework, append-only like exam code_snapshots so leaving and returning
-- restores the student's latest work.
CREATE TABLE homework_snapshots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    homework_id INT NOT NULL,
    student_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    KEY idx_hs_lookup (homework_id, student_id, question_id, id),
    CONSTRAINT fk_hs_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT fk_hs_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_hs_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Teacher-authored practice sets: ordered bundles of practice questions. A NULL class_id
-- means every student can open the set; otherwise only students in that class can.
CREATE TABLE practice_sets (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    teacher_id INT NOT NULL,
    class_id   INT NULL,
    title      VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ps_teacher FOREIGN KEY (teacher_id) REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT fk_ps_class FOREIGN KEY (class_id) REFERENCES classes (id) ON DELETE RESTRICT,
    KEY idx_ps_teacher (teacher_id),
    KEY idx_ps_class (class_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE practice_set_questions (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    set_id      INT NOT NULL,
    question_id INT NOT NULL,
    position    INT NOT NULL,
    CONSTRAINT uq_psq_question UNIQUE (set_id, question_id),
    CONSTRAINT fk_psq_set FOREIGN KEY (set_id)
        REFERENCES practice_sets (id) ON DELETE CASCADE,
    CONSTRAINT fk_psq_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Ungraded practice and homework history (US-30/US-32), kept separate from exam submissions.
CREATE TABLE practice_attempts (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    student_id   INT NOT NULL,
    question_id  INT NOT NULL,
    code         MEDIUMTEXT NOT NULL,
    status       VARCHAR(20) NOT NULL,
    tests_passed INT NULL,
    tests_total  INT NULL,
    attempted_at DATETIME NOT NULL,
    homework_id  INT NULL,
    is_late      TINYINT(1) NOT NULL DEFAULT 0,
    KEY idx_practice_attempts_student (student_id, attempted_at, id),
    KEY idx_practice_attempts_question (question_id),
    KEY idx_practice_attempts_homework (homework_id, student_id, question_id),
    CONSTRAINT fk_practice_attempts_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_practice_attempts_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT fk_practice_attempts_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE CASCADE,
    CONSTRAINT ck_practice_attempts_status CHECK (status IN ('completed', 'error'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-27: integrity signals logged during an exam. Append-only; occurred_at comes from the
-- server clock. These are signals for teacher attention, never evidence of cheating.
CREATE TABLE integrity_events (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    event_type  VARCHAR(30) NOT NULL,
    occurred_at DATETIME NOT NULL,
    detail      VARCHAR(255) NULL,
    KEY idx_ie_session_type (session_id, event_type),
    CONSTRAINT fk_ie_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT ck_ie_event_type
        CHECK (event_type IN ('tab_blur', 'fullscreen_exit', 'paste_attempt', 'reconnect'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Manual teacher overrides are separate from auto_score and never replace it. One effective
-- override per submission (also in database/patches/2026-12-17_grade_overrides.sql).
CREATE TABLE grade_overrides (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    submission_id INT NOT NULL,
    teacher_id    INT NOT NULL,
    manual_score  DECIMAL(8, 2) NOT NULL,
    comment       TEXT NULL,
    created_at    DATETIME NOT NULL,
    CONSTRAINT uq_go_submission UNIQUE (submission_id),
    CONSTRAINT fk_go_submission FOREIGN KEY (submission_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_go_teacher FOREIGN KEY (teacher_id)
        REFERENCES users (id) ON DELETE RESTRICT,
    CONSTRAINT ck_go_manual_score CHECK (manual_score >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Append-only auto-save history (US-16). Every save is a new row, never an update, so a
-- student's earlier work can be recovered. saved_at comes from the server clock.
CREATE TABLE code_snapshots (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  INT NOT NULL,
    question_id INT NOT NULL,
    code        MEDIUMTEXT NOT NULL,
    saved_at    DATETIME NOT NULL,
    CONSTRAINT fk_cs_session FOREIGN KEY (session_id) REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT fk_cs_question FOREIGN KEY (question_id) REFERENCES questions (id) ON DELETE CASCADE,
    INDEX idx_cs_lookup (session_id, question_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-34: class discussion board posts. created_at comes from the server clock.
CREATE TABLE discussion_posts (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    class_id    INT NOT NULL,
    author_id   INT NOT NULL,
    question_id INT NULL,
    parent_id   INT NULL,
    body        TEXT NOT NULL,
    created_at  DATETIME NOT NULL,
    edited_at   DATETIME NULL,
    KEY idx_dp_class_created (class_id, created_at, id),
    KEY idx_dp_parent (parent_id),
    CONSTRAINT fk_dp_class FOREIGN KEY (class_id)
        REFERENCES classes (id) ON DELETE CASCADE,
    CONSTRAINT fk_dp_author FOREIGN KEY (author_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_dp_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE SET NULL,
    -- Deleting a post deletes its replies.
    CONSTRAINT fk_dp_parent FOREIGN KEY (parent_id)
        REFERENCES discussion_posts (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- US-35: every AI hint a student received, in practice or homework (never in an exam).
-- code_hash and code_lines say which version of the code a hint was about; the rows also
-- count towards the per-student hint limit. created_at comes from the server clock.
CREATE TABLE ai_hints (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    student_id  INT NOT NULL,
    question_id INT NOT NULL,
    homework_id INT NULL,
    code_hash   CHAR(64) NOT NULL,
    code_lines  INT NOT NULL,
    hint        TEXT NOT NULL,
    created_at  DATETIME NOT NULL,
    KEY idx_ah_student_created (student_id, created_at),
    KEY idx_ah_homework (homework_id),
    CONSTRAINT fk_ah_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_ah_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    -- The hint record (and the hint limit) outlives a deleted homework.
    CONSTRAINT fk_ah_homework FOREIGN KEY (homework_id)
        REFERENCES homework_assignments (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Local token-based code similarity (advisory teacher review only). A fresh snapshot
-- replaces a question's rows atomically, and review decisions never change grades.
CREATE TABLE similarity_pairs (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    exam_id         INT NOT NULL,
    question_id     INT NOT NULL,
    submission_a_id INT NOT NULL,
    submission_b_id INT NOT NULL,
    local_score     DECIMAL(5, 4) NOT NULL,
    shared_features JSON NOT NULL,
    flagged         TINYINT(1) NOT NULL DEFAULT 0,
    snapshot_hash   CHAR(64) NOT NULL,
    review_decision VARCHAR(20) NULL,
    reviewed_by     INT NULL,
    reviewed_at     DATETIME NULL,
    review_note     TEXT NULL,
    created_at      DATETIME NOT NULL,
    UNIQUE KEY uq_similarity_pair (question_id, submission_a_id, submission_b_id),
    KEY idx_similarity_pairs_exam_question (exam_id, question_id),
    KEY idx_similarity_pairs_flagged (exam_id, question_id, flagged),
    KEY idx_similarity_pairs_question_snapshot (question_id, snapshot_hash),
    CONSTRAINT fk_similarity_pairs_exam FOREIGN KEY (exam_id)
        REFERENCES exams (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_a FOREIGN KEY (submission_a_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_b FOREIGN KEY (submission_b_id)
        REFERENCES submissions (id) ON DELETE CASCADE,
    CONSTRAINT fk_similarity_pairs_reviewer FOREIGN KEY (reviewed_by)
        REFERENCES users (id) ON DELETE SET NULL,
    CONSTRAINT ck_similarity_pairs_order CHECK (submission_a_id < submission_b_id),
    CONSTRAINT ck_similarity_pairs_local_score CHECK (local_score >= 0 AND local_score <= 1),
    CONSTRAINT ck_similarity_pairs_flagged CHECK (flagged IN (0, 1)),
    CONSTRAINT ck_similarity_pairs_review
        CHECK (review_decision IS NULL OR review_decision IN ('dismissed', 'follow_up'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
