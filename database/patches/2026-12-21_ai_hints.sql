-- US-35: every AI hint a student received, in practice or homework (never in an exam).
-- Apply once: mysql -u codeexam_app -p codeexam < database/patches/2026-12-21_ai_hints.sql
CREATE TABLE IF NOT EXISTS ai_hints (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    student_id  INT NOT NULL,
    question_id INT NOT NULL,
    homework_id INT NULL,
    code_hash   CHAR(64) NOT NULL,
    code_lines  INT NOT NULL,
    hint        TEXT NOT NULL,
    created_at  DATETIME NOT NULL,
    KEY idx_ah_student_created (student_id, created_at),
    CONSTRAINT fk_ah_student FOREIGN KEY (student_id)
        REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT fk_ah_question FOREIGN KEY (question_id)
        REFERENCES questions (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
