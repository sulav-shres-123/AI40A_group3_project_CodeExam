-- US-20 (8 Dec): the submission queue and one row per graded test.
-- Run once on your local codeexam database, e.g.:
--   mysql -u codeexam -p codeexam < database/patches/2026-12-08_submissions.sql

CREATE TABLE submissions (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    session_id     INT NOT NULL,
    question_id    INT NOT NULL,
    code           MEDIUMTEXT NOT NULL,
    submitted_at   DATETIME NOT NULL,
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
        REFERENCES questions (id) ON DELETE RESTRICT,
    CONSTRAINT ck_submissions_status
        CHECK (status IN ('queued', 'running', 'graded', 'error'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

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
