-- US-20: extend the US-18 submissions table for the grading queue, and add one row per test.
-- Apply this to an existing database that already has the US-18 submissions table; schema.sql
-- already contains the final shape for new ones.

ALTER TABLE submissions
    MODIFY code MEDIUMTEXT NOT NULL,
    MODIFY tests_passed INT NULL DEFAULT NULL,
    MODIFY tests_total INT NULL DEFAULT NULL,
    ADD COLUMN auto_submitted TINYINT(1) NOT NULL DEFAULT 0 AFTER is_final,
    ADD COLUMN attempts INT NOT NULL DEFAULT 0,
    ADD COLUMN claimed_at DATETIME NULL,
    ADD COLUMN graded_at DATETIME NULL,
    ADD COLUMN error_message VARCHAR(255) NULL,
    DROP CHECK ck_submissions_status,
    ADD CONSTRAINT ck_submissions_status
        CHECK (status IN ('queued', 'running', 'graded', 'error')),
    ADD INDEX idx_submissions_queue (status, id);

-- One row per test a submission was graded against. Student-facing code may only read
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
