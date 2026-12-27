-- US-18: persist a student's answers when they submit a question or the whole exam.
-- Apply this to an existing database; schema.sql already contains the table for new ones.

CREATE TABLE submissions (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    session_id   INT NOT NULL,
    question_id  INT NOT NULL,
    code         TEXT NOT NULL,
    submitted_at DATETIME NOT NULL,
    is_final     TINYINT(1) NOT NULL DEFAULT 1,
    status       VARCHAR(20) NOT NULL DEFAULT 'queued',
    auto_score   DECIMAL(8, 2) NULL,
    tests_passed INT NOT NULL DEFAULT 0,
    tests_total  INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_submissions_session FOREIGN KEY (session_id)
        REFERENCES exam_sessions (id) ON DELETE CASCADE,
    CONSTRAINT fk_submissions_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT ck_submissions_status CHECK (status IN ('queued', 'running', 'graded')),
    INDEX idx_submissions_session_question (session_id, question_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
