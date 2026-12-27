-- US-30: ungraded practice attempts, kept separate from exam submissions.
-- Apply once:  mysql -u codeexam_app -p codeexam < database/patches/2026-12-15_practice_attempts.sql
CREATE TABLE IF NOT EXISTS practice_attempts (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    student_id   INT NOT NULL,
    question_id  INT NOT NULL,
    code         MEDIUMTEXT NOT NULL,
    status       VARCHAR(20) NOT NULL,
    tests_passed INT NULL,
    tests_total  INT NULL,
    attempted_at DATETIME NOT NULL,
    KEY idx_practice_attempts_student (student_id, attempted_at, id),
    KEY idx_practice_attempts_question (question_id),
    CONSTRAINT fk_practice_attempts_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_practice_attempts_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE,
    CONSTRAINT ck_practice_attempts_status CHECK (status IN ('completed', 'error'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
